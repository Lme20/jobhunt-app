<script lang="ts" module>
  type Item = { ask: string; status: "found" | "words" | "missing"; quotes: string[]; absent: string[]; present: string[] };
  type Problem = { what: string; fix: string };
  /** checks.json, written by tailor.report each time the PDFs are made. */
  export type Checks = {
    pdfs: { cv?: Problem[]; letter?: Problem[] };
    // NOTE: by "claude" = the ad's requirements; "terms" = only the skills ats.py knows (older answers)
    ad: { by: "claude" | "terms"; items: Item[] } | null;
  };
</script>

<script lang="ts">
  // Beside the finished PDFs: does the CV answer the ad, and can an ATS read the files?
  let { checks, note = false }: { checks: Checks; note?: boolean } = $props();

  let open = $state(true);
  const settings = `${import.meta.env.BASE_URL.replace(/\/?$/, "/")}settings/#cv`;

  const items = $derived(checks.ad?.items ?? []);
  const found = $derived(items.filter((i) => i.status === "found"));
  const words = $derived(items.filter((i) => i.status === "words"));
  const missing = $derived(items.filter((i) => i.status === "missing"));
  const look = $derived([...missing, ...words]);

  const quoted = (xs: string[], join = ", ") => xs.map((x) => `“${x}”`).join(join);
  const are = (n: number) => `${n} ${n === 1 ? "is" : "are"}`;
  const summary = $derived.by(() => {
    const n = items.length;
    const what = checks.ad?.by === "terms" ? "skills it names" : "things it asks for";
    if (found.length === n) return n === 1 ? "The one thing it asks for is there." : `All ${n} ${what} are clearly there.`;
    const rest = [words.length && `${are(words.length)} in other words`, missing.length && `${are(missing.length)} missing`];
    return `${found.length} of ${n} ${what} ${found.length === 1 ? "is" : "are"} clearly there. ${rest.filter(Boolean).join(", ")}.`;
  });
  function why(i: Item) {
    if (i.status === "words") return `Your CV says ${quoted(i.quotes)}, but not ${quoted(i.absent, " or ")}.`;
    // NOTE: "5 years of Java": the word can be there without the CV showing it
    return i.present.length ? `Your CV mentions ${quoted(i.present)}, but doesn't clearly show this.` : "Your CV doesn't mention it.";
  }

  const files = $derived([
    { name: "CV", problems: checks.pdfs.cv },
    { name: note ? "Note" : "Cover letter", problems: checks.pdfs.letter },
  ].filter((f): f is { name: string; problems: Problem[] } => !!f.problems));
  const bad = $derived(files.filter((f) => f.problems.length));
  const clean = $derived(files.filter((f) => !f.problems.length));
</script>

<div class="check">
  {#if checks.ad}
    <section>
      <h3>Does your CV answer the ad?</h3>
      {#if items.length}
        <p class="summary">{summary}</p>
        <div class="bar" aria-hidden="true">
          {#each [...found, ...words, ...missing] as i}<span class={i.status}></span>{/each}
        </div>

        {#if look.length}
          <p class="sub">Worth a look</p>
          <ul class="look">
            {#each look as i}
              <li>
                <span class="tag {i.status}">{i.status === "missing" ? "Missing" : "Other words"}</span>
                <div><strong>{i.ask}</strong><p class="soft">{why(i)}</p></div>
              </li>
            {/each}
          </ul>
          <p class="small">Only add what's true. <a href={settings}>Edit my CV</a></p>
        {/if}

        {#if found.length}
          <button type="button" class="toggle" aria-expanded={open} onclick={() => (open = !open)}>
            {open ? "Hide" : "Show"} the {found.length === 1 ? "point" : `${found.length} points`} your CV already covers
          </button>
          {#if open}
            <ul class="covered">
              {#each found as i}<li><strong>{i.ask}</strong><span class="soft">{quoted(i.quotes)}</span></li>{/each}
            </ul>
          {/if}
        {/if}
      {:else}
        <p>The ad names no skills jobhunt recognises.</p>
      {/if}
      {#if checks.ad.by === "terms"}
        <p class="small">This only looks for well-known tech skills. Press Make them again to check everything the ad asks for.</p>
      {/if}
    </section>
  {/if}

  {#if files.length}
    <section class:line={!!checks.ad}>
      <h3>Can an ATS read your PDFs?</h3>
      {#each bad as f}
        {#each f.problems as p}
          <p class="problem">{files.length > 1 ? `${f.name}: ` : ""}<strong>{p.what}</strong> {p.fix}</p>
        {/each}
      {/each}
      {#if !bad.length}
        <p><strong class="yes">{files.length > 1 ? "Yes, both." : "Yes."}</strong> Text, contact details, headings and page length all look right.</p>
      {:else if clean.length}
        <p class="soft">Your {clean[0].name === "CV" ? "CV" : clean[0].name.toLowerCase()} looks right.</p>
      {/if}
    </section>
  {/if}
</div>

<p class="info">
  <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
       stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" /><path d="M12 11.5v4.5M12 8h.01" /></svg>
  Every employer's software ranks differently, so this can't predict a score.
</p>

<style>
  .check { padding: 18px; border-radius: var(--r-card); background: var(--field); display: flex; flex-direction: column; gap: 16px; }
  section { display: flex; flex-direction: column; gap: 8px; }
  .line { border-top: 1.5px solid var(--mist-strong); padding-top: 14px; }
  h3 { font-size: 17px; }
  .summary { font-size: var(--text-md); font-weight: 700; }
  .soft { color: var(--ink-soft); }
  .sub { margin-top: 6px; font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); }
  .small { font-size: var(--text-sm); color: var(--ink-soft); }
  .small a { color: var(--ink); font-weight: 700; }

  .bar { display: flex; gap: 4px; }
  .bar span { flex: 1; height: 8px; border-radius: var(--r-pill); background: #3f9d6b; }
  .bar .words { background: var(--needs-mark); }
  .bar .missing { background: #c9dbe6; }

  ul { list-style: none; margin: 0; padding: 0; }
  .look { display: flex; flex-direction: column; gap: 8px; }
  /* NOTE: in a narrow column the tag goes above the text */
  .look li { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 6px 12px; padding: 12px 14px; border-radius: var(--r-field); background: var(--panel); }
  .look div { flex: 1 1 200px; min-width: 0; }
  .tag { flex: 0 0 92px; padding: 3px 0; border-radius: var(--r-pill); text-align: center; font-size: 12px; font-weight: 700; }
  .tag.missing { background: var(--mist-strong); color: var(--ink); }
  .tag.words { background: var(--needs); color: var(--needs-ink); }

  .toggle { align-self: flex-start; min-height: 32px; margin-top: 4px; padding: 0; border: 0; background: none; font: inherit; font-weight: 700; text-align: left; color: var(--ink); cursor: pointer; }
  .toggle:hover { color: var(--ink-hover); text-decoration: underline; }
  .covered { padding: 4px 14px; border-radius: var(--r-field); background: var(--panel); }
  .covered li { display: flex; flex-wrap: wrap; gap: 2px 16px; padding: 9px 0; }
  .covered li + li { border-top: 1px solid var(--mist); }
  .covered li > * { flex: 1 1 180px; min-width: 0; overflow-wrap: anywhere; }

  .yes { color: var(--good-ink); }
  .problem { padding: 12px 14px; border-radius: var(--r-field); background: var(--needs); color: var(--needs-ink); }
  .info { display: flex; align-items: center; gap: 8px; font-size: var(--text-sm); color: var(--ink-soft); }
  .info svg { flex: none; }
</style>
