<script lang="ts">
  // The board: your jobs, best fit first, and the one you picked beside them.
  import { onMount } from "svelte";
  import { api, changed, connected, demo, fileHref, log, task } from "../lib/engine";
  import Badge from "../components/ui/Badge.svelte";
  import Button from "../components/ui/Button.svelte";
  import Card from "../components/ui/Card.svelte";
  import Chip from "../components/ui/Chip.svelte";
  import Notice from "../components/ui/Notice.svelte";
  import Working from "../components/ui/Working.svelte";
  import CvCheck, { type Checks } from "./CvCheck.svelte";

  type Row = {
    id: string; title: string; company: string; location: string; posted: string; url: string;
    fit: number | null; reason: string; stack: number | null; matched: number; wanted: number;
    gaps: string[]; years: number; applied: boolean; tailored: boolean; new: boolean;
  };
  type Detail = Row & {
    text: string; files: { name: string; url: string }[]; email: boolean;
    verdict: string | null; verdict_reason: string;
    // NOTE: method "platsbanken" and url come from Platsbanken's own apply fields (tailor.apply_details)
    how_to_apply: { method: string; to: string; reference: string; asks: string[]; deadline: string; url?: string } | null;
    missing: string[]; letter_kind: "letter" | "note" | "none" | null;
    // NOTE: only for a short note: the example Claude built it around, and others it could use
    note_plan?: { example: string; why: string; alternatives: string[]; strongest_match: string } | null;
    checks: Checks | null; // NOTE: null until the PDFs are made, or made again since the check exists
  };

  let jobs = $state<Row[]>([]);
  let loaded = $state(false);
  let selected = $state<string | null>(null);
  let detail = $state<Detail | null>(null);
  let problem = $state("");

  // NOTE: new jobs you've clicked lose their "New!" label; remembered in this browser only
  const OPENED = "jh-opened";
  let opened = $state<Set<string>>(new Set());
  try { opened = new Set(JSON.parse(localStorage.getItem(OPENED) ?? "[]")); } catch {}
  function markOpened(id: string) {
    if (opened.has(id)) return;
    opened = new Set(opened).add(id);
    try { localStorage.setItem(OPENED, JSON.stringify([...opened].slice(-500))); } catch {}
  }
  const isNew = (j: Row) => j.new && !opened.has(j.id);

  // "5 Dec", or "5 Dec 2025" outside this year
  function shortDate(iso: string) {
    const d = new Date(`${iso}T00:00`);
    if (!iso || isNaN(d.getTime())) return "";
    const year = d.getFullYear() !== new Date().getFullYear() ? "numeric" : undefined;
    return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year });
  }

  async function load() {
    try {
      jobs = (await api<{ jobs: Row[] }>("/api/jobs?n=100")).jobs;
      problem = "";
      const keep = selected && jobs.some((j) => j.id === selected) ? selected : jobs[0]?.id;
      if (keep) await select(keep);
    } catch (e) {
      problem = (e as Error).message;
    }
    loaded = true;
  }

  async function select(id: string) {
    selected = id;
    try {
      detail = await api<Detail>(`/api/jobs/${encodeURIComponent(id)}`);
    } catch (e) {
      problem = (e as Error).message;
    }
  }

  // NOTE: task events don't name the job, so remember which one you asked to tailor here
  let tailoring = $state<string | null>(null);
  const busy = (kind: string) => $task?.kind === kind;
  const writingFor = (id: string) => busy("tailor") && tailoring === id;

  async function tailor(id: string, body: object = {}) {
    tailoring = id;
    await act(jobPath(id, "tailor"), body);
    if (problem) tailoring = null;
  }

  async function act(path: string, body: object = {}) {
    try {
      await api(path, { method: "POST", body: JSON.stringify(body) });
      problem = "";
    } catch (e) {
      problem = (e as Error).message;
    }
  }

  const jobPath = (id: string, what: string) => `/api/jobs/${encodeURIComponent(id)}/${what}`;

  // How to send it, in one line: "By email to x@y.se · ref. 123 · deadline 3 January"
  function howLine(h: NonNullable<Detail["how_to_apply"]>) {
    const how = h.method === "email" ? `By email${h.to ? ` to ${h.to}` : ""}`
      : h.method === "form" ? "Through their form"
      : h.method === "platsbanken" ? "Apply on Platsbanken"
      : "The ad doesn't say where to send it, so apply through the ad's page"; // NOTE: may still say what to send
    const deadline = h.deadline && (shortDate(h.deadline) || h.deadline);
    return [how, h.reference && `ref. ${h.reference}`, deadline && `deadline ${deadline}`].filter(Boolean).join(" · ");
  }
  // Where to go to apply: their form, or the ad itself
  function howLink(h: NonNullable<Detail["how_to_apply"]>, d: Detail) {
    if (h.method === "form" && h.url) return { href: h.url, label: "Open their form" };
    if (h.method !== "email" && d.url) return { href: d.url, label: "Open the ad" };
    return null;
  }
  const hasHow = (h: Detail["how_to_apply"]) => !!h && (h.method !== "unknown" || !!h.asks?.length || !!h.deadline);
  // NOTE: what the main button makes follows the ad: a note, or the CV alone
  const makeLabel = (d: Detail) =>
    d.letter_kind === "note" ? "my CV and note" : d.letter_kind === "none" ? "my CV" : "my CV and letter";
  const sub = (j: Row) => [j.company, j.location].filter(Boolean).join(" · ");
  // NOTE: Puffie's line for a row: short, the bubble is narrow
  const rowLine = (j: Row) =>
    (j.fit !== null ? `Fit ${j.fit} of 10. ` : "") +
    (j.gaps.length ? `Missing: ${j.gaps.slice(0, 2).join(", ")}.` : j.wanted ? "Nothing missing." : "");

  onMount(() => {
    load();
    // NOTE: first run goes to Getting started; it shows once, then lives in Settings
    api<{ welcomed: boolean }>("/api/setup")
      .then((s) => { if (!s.welcomed && !demo) location.replace(`${import.meta.env.BASE_URL.replace(/\/?$/, "/")}welcome/`); })
      .catch(() => {});
    // NOTE: forget the tailored job once a tailor task ends, not on the gap between queued tasks
    let prev: string | undefined;
    const stopTask = task.subscribe((t) => {
      if (prev === "tailor" && t?.kind !== "tailor") tailoring = null;
      prev = t?.kind;
    });
    const stopChanged = changed.listen(() => load()); // NOTE: any task end reloads the whole board
    return () => { stopTask(); stopChanged(); };
  });
</script>

<div class="board">
  <div class="toolbar">
    <Button variant="primary" onclick={() => act("/api/fetch")} data-intro busy={busy("fetch")}
            puffie="I'll look through your job boards for new ads.">Look for new jobs</Button>
    <Button onclick={() => act("/api/rate")} busy={busy("rate")}
            puffie="I'll ask Claude how well each new job fits your CV.">Rate fit</Button>
    <Button onclick={() => act("/api/clean")} busy={busy("clean")} puffie="I'll hide ads that have closed.">Hide closed ads</Button>
  </div>

  <!-- NOTE: only fetching gets the top bar; other tasks show on their own button or in the detail -->
  {#if $task?.kind === "fetch"}<Working label={$task.say} hint="You can keep browsing; the board updates when it's done." />{/if}

  {#if problem && !$connected}
    <Notice tone="needs" title="Can't reach jobhunt" role="alert">
      <p>{problem}. jobhunt tries again by itself once it's back.</p>
    </Notice>
  {:else if !loaded}
    <p class="small">Loading your jobs…</p>
  {:else if !jobs.length}
    <Notice title="Find your first jobs">
      <p>Look for new jobs, and they show up here, best fit first.</p>
    </Notice>
  {:else}
    <div class="cols">
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <ul class="list scroll" aria-label="Jobs" tabindex="0">
        {#each jobs as j, n (j.id)}
          <li>
            <button class="row" class:on={j.id === selected} class:applied={j.applied}
                    aria-current={j.id === selected ? "true" : undefined}
                    data-puffie={rowLine(j) || undefined} data-spot={n === 0 ? "done" : undefined}
                    onclick={() => { markOpened(j.id); select(j.id); }}>
              <span class="what">
                <span class="title">
                  {j.title}
                  {#if isNew(j)}
                    <span class="new" aria-label="New">
                      {#each "New!" as ch, i}<span aria-hidden="true" style="--i: {i}">{ch}</span>{/each}
                    </span>
                  {/if}
                </span>
                <span class="sub">{sub(j)}</span>
                {#if shortDate(j.posted) || j.wanted}
                  <span class="date">{[shortDate(j.posted), j.wanted && `${j.matched}/${j.wanted} skills`].filter(Boolean).join(" · ")}</span>
                {/if}
                {#if j.applied}<span class="sr-only">Applied</span>{/if}
              </span>
              <!-- NOTE: the badge is the fit only; the skills match is on the line above -->
              {#if j.fit !== null}<Badge value={j.fit} />{/if}
            </button>
          </li>
        {/each}
      </ul>

      <div class="detail scroll">
        {#if detail}
          {@const d = detail}
          <Card>
            <div>
              <h2>{d.title}{#if d.applied}<span class="applied-tag">Applied</span>{/if}</h2>
              <p class="small">{[d.company, d.location, shortDate(d.posted) && `posted ${shortDate(d.posted)}`].filter(Boolean).join(" · ")}</p>
            </div>

            <div class="scores">
              <div class="score">
                <p class="label">Fit</p>
                {#if d.fit !== null}
                  <p class="num">{d.fit}<span>/10</span></p>
                  <p class="what-it-is">Claude's read of the whole ad against your CV.</p>
                {:else}
                  <p class="num">–</p>
                  <p class="what-it-is">Not rated yet. Press Rate fit to have Claude judge it.</p>
                {/if}
              </div>
              <div class="score">
                <p class="label">Skills match</p>
                {#if d.wanted}
                  <!-- NOTE: no %: `stack` is a smoothed sort score, (matched+1)/(wanted+2), not a share -->
                  <p class="num">{d.matched}<span>/{d.wanted}</span></p>
                  <p class="what-it-is">Skills named in the ad that your CV mentions. A word match, no AI.</p>
                {:else}
                  <p class="num">–</p>
                  <p class="what-it-is">The ad names no skills jobhunt recognises.</p>
                {/if}
              </div>
            </div>

            {#if d.reason}
              <div>
                <p class="label">Why it fits</p>
                <p>{d.reason}</p>
              </div>
            {/if}
            {#if d.verdict}
              <!-- BUG: verdicts call the candidate "he"; the prompts assume one user -->
              <Notice tone={d.verdict === "skip" ? "needs" : "info"}><p>Verdict: {d.verdict}. {d.verdict_reason}</p></Notice>
            {/if}

            <!-- NOTE: once there are PDFs, CvCheck below says what's missing, from the CV actually sent -->
            {#if d.wanted && !(d.files.length && d.checks?.ad)}
              <div>
                <p class="label">{d.gaps.length ? "The ad asks for things your CV doesn't mention" : `The ad names ${d.wanted} skills, and you have them all`}</p>
                <div class="chips">
                  {#each d.gaps as g}<Chip tone="gap">{g}</Chip>{/each}
                  {#if !d.gaps.length}<Chip tone="good">Nothing missing</Chip>{/if}
                </div>
              </div>
            {/if}
            {#if d.years >= 3}<p class="warn">Asks for {d.years} years of experience</p>{/if}

            {#if hasHow(d.how_to_apply)}
              {@const h = d.how_to_apply!}
              <div class="apply">
                <p class="label">How to apply</p>
                <p>{howLine(h)}</p>
                {#if howLink(h, d)}
                  {@const link = howLink(h, d)!}
                  <a class="howlink" href={link.href} target="_blank" rel="noopener noreferrer">{link.label} ↗</a>
                {/if}
                {#if h.asks?.length}
                  <p class="sublabel">They ask for</p>
                  <ul class="asks">{#each h.asks as a}<li>{a}</li>{/each}</ul>
                {/if}
                {#if d.letter_kind === "note"}
                  <p class="kind">They want a short note instead of a cover letter, so that's what jobhunt writes.</p>
                  {#if d.note_plan?.example}
                    <p class="sublabel">Wrote about</p>
                    <p><strong>{d.note_plan.example}</strong>{#if d.note_plan.why}. {d.note_plan.why}{/if}</p>
                    {#if d.note_plan.alternatives?.length}
                      <p class="sublabel">Write it about this instead</p>
                      <div class="chips">
                        {#each d.note_plan.alternatives as alt}
                          <!-- NOTE: a click makes the CV and note again around this example: one Claude run -->
                          <Chip tone="white" onclick={() => { if (!busy("tailor")) tailor(d.id, { about: alt, force: d.verdict === "skip" }); }}
                                puffie={`I'll write the note again about ${alt}. It takes a minute or two.`}>{alt}</Chip>
                        {/each}
                      </div>
                    {/if}
                  {/if}
                {:else if d.letter_kind === "none"}
                  <p class="kind">They don't want a cover letter, so jobhunt only makes your CV.</p>
                {/if}
                {#if d.missing.length}
                  <p class="sublabel">Not in your profile, add it yourself</p>
                  <div class="chips">{#each d.missing as m}<Chip tone="gap">{m}</Chip>{/each}</div>
                {/if}
              </div>
            {/if}

            <div class="actions">
              <Button variant="primary" onclick={() => tailor(d.id)} busy={writingFor(d.id)}
                      puffie="I'll pick your best points for this job and write a letter.">
                {writingFor(d.id) ? "Writing…" : d.tailored ? "Make them again" : `Make ${makeLabel(d)}`}
              </Button>
              {#if d.verdict === "skip"}
                <Button onclick={() => tailor(d.id, { force: true })} disabled={writingFor(d.id)}>Make them anyway</Button>
              {/if}
              {#if d.url}<Button href={d.url} target="_blank" rel="noreferrer" puffie="That opens the ad on the company's site.">Open the ad</Button>{/if}
              <Button onclick={() => act(jobPath(d.id, "applied"))}>{d.applied ? "Not applied" : "Mark as applied"}</Button>
            </div>

            {#if writingFor(d.id)}
              <Working label="Writing your CV and letter…" hint="This usually takes a minute or two. Your files show up here." />
            {:else if d.files.length}
              <div data-spot="needs-you">
                <Notice tone="good" title="Ready for you to read">
                  <div class="chips">
                    {#each d.files as f}
                      <Chip tone="white" href={fileHref(f.url)} target="_blank" rel="noreferrer">{f.name}</Chip>
                    {/each}
                  </div>
                  <div class="actions">
                    <Button size="sm" variant="plain" onclick={() => act(jobPath(d.id, "build"))} busy={busy("build")}
                            puffie="Makes the PDFs again from the .tex files, with your edits.">Rebuild PDFs</Button>
                    {#if d.email}<Button size="sm" variant="plain" onclick={() => act(jobPath(d.id, "mail"))} busy={busy("mail")}>Open email draft</Button>{/if}
                    <Button size="sm" variant="plain" onclick={() => act(jobPath(d.id, "learn"))} busy={busy("learn")}
                            puffie="I'll remember how you changed the letter, for next time.">Save my edits</Button>
                  </div>
                </Notice>
              </div>
              {#if d.checks}<CvCheck checks={d.checks} note={d.letter_kind === "note"} />{/if}
            {/if}

            <details>
              <summary>The ad</summary>
              <div class="ad">{d.text}</div>
            </details>
          </Card>
        {/if}

        {#if problem && $connected}<Notice tone="needs" role="alert"><p>{problem}</p></Notice>{/if}

        {#if $log.length}
          <details class="log">
            <summary>Activity</summary>
            <pre>{$log.join("\n")}</pre>
          </details>
        {/if}
      </div>
    </div>
  {/if}
</div>

<style>
  /* NOTE: the board fills the panel; the list and the details scroll on their own */
  .board { flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 20px; }
  .toolbar, .actions { display: flex; flex-wrap: wrap; gap: 8px; }

  .cols {
    flex: 1;
    min-height: 0;
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr);
    grid-template-rows: minmax(0, 1fr);
    gap: 24px;
  }
  .list, .detail { min-height: 0; }
  .list { list-style: none; margin: 0; padding: 0 10px 0 0; display: flex; flex-direction: column; gap: 4px; }
  .detail { display: flex; flex-direction: column; gap: 16px; padding-right: 4px; }
  /* NOTE: narrow: one column, and the whole panel scrolls instead */
  @media (max-width: 820px) {
    .board { flex: none; }
    .cols { display: flex; flex-direction: column; }
    .list, .detail { overflow: visible; }
  }

  .row {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px 14px;
    border: 0;
    border-radius: var(--r-row);
    background: transparent;
    text-align: left;
    cursor: pointer;
    transition: background-color 0.15s;
  }
  .row:hover { background: var(--field); }
  .row.on { background: var(--mist); box-shadow: inset 0 0 0 2px var(--blue); }
  .what { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .title { font-weight: 700; font-size: var(--text-md); }
  .sub { font-size: var(--text-sm); color: var(--ink-soft); }
  /* NOTE: some ads list every country they hire in */
  .row .sub { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .date { font-size: 12px; color: var(--ink-soft); opacity: 0.8; font-variant-numeric: tabular-nums; }

  /* NOTE: applied jobs step back, but come forward when you point at or pick them */
  .row.applied { opacity: 0.55; transition: background-color 0.15s, opacity 0.15s; }
  .row.applied:hover, .row.applied.on, .row.applied:focus-visible { opacity: 1; }

  .applied-tag {
    margin-left: 10px;
    padding: 2px 8px;
    border-radius: var(--r-pill);
    background: var(--good);
    color: var(--good-ink);
    font-size: 12px;
    font-weight: 700;
    vertical-align: middle;
  }

  /* "New!": each letter hops in turn */
  .new {
    display: inline-flex;
    margin-left: 6px;
    padding: 1px 7px;
    border-radius: var(--r-pill);
    background: var(--needs);
    color: var(--needs-ink);
    font-size: 11px;
    font-weight: 800;
    vertical-align: 2px;
  }
  .new span { display: inline-block; animation: hop 1.6s var(--spring) infinite; animation-delay: calc(var(--i) * 80ms); }
  @keyframes hop {
    0%, 30%, 100% { transform: translateY(0); }
    15% { transform: translateY(-3px); }
  }
  @media (prefers-reduced-motion: reduce) { .new span { animation: none; } }

  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }

  h2 { font-size: 24px; }

  .scores { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .score { padding: 12px 14px; border-radius: var(--r-field); background: var(--field); }
  .score .label { margin-bottom: 2px; }
  .num { font-size: 22px; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1.2; }
  .num span { font-size: var(--text); color: var(--ink-soft); font-weight: 700; }
  .what-it-is { font-size: var(--text-sm); color: var(--ink-soft); margin-top: 2px; }

  .apply { padding: 12px 14px; border-radius: var(--r-field); background: var(--field); display: flex; flex-direction: column; gap: 6px; }
  .apply .label { margin-bottom: 0; }
  .howlink { align-self: flex-start; color: var(--ink); font-weight: 700; font-size: var(--text-sm); }
  .howlink:hover { color: var(--ink-hover); }
  .sublabel { font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); margin-top: 4px; }
  .asks { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 2px; }
  .kind { font-size: var(--text-sm); color: var(--good-ink); font-weight: 600; }
  .label { font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); margin-bottom: 6px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .warn { color: var(--needs-ink); font-size: var(--text); font-weight: 600; }

  summary { cursor: pointer; color: var(--ink-soft); font-size: var(--text); font-weight: 700; }
  .ad { white-space: pre-wrap; font-size: var(--text); margin-top: 8px; }
  .log pre {
    background: var(--field);
    border-radius: var(--r-field);
    padding: 12px;
    font-size: 12px;
    max-height: 240px;
    overflow: auto;
    white-space: pre-wrap;
  }
</style>
