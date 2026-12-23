<script lang="ts">
  // Getting started: your CV, and a letter you've sent, as PDFs. The engine reads them on this computer;
  // Claude only splits the CV into entries, and any line not found word for word in the PDF is dropped.
  import { importPdf, type CvImport, type LetterImport } from "../../lib/setup";
  import Button from "../../components/ui/Button.svelte";
  import Notice from "../../components/ui/Notice.svelte";
  import Working from "../../components/ui/Working.svelte";
  import CV from "./CV.svelte";

  let { cv = $bindable(), background = $bindable(), letter = $bindable(), claude = false }:
    { cv: Record<string, any>; background: Record<string, any>; letter: Record<string, any>; claude?: boolean } = $props();

  let cvFile = $state<File | null>(null);
  let letterFile = $state<File | null>(null);
  let reading = $state(false);
  let problem = $state("");
  let dropped = $state(0);
  let typing = $state(false);
  const found = $derived((cv.jobs ?? []).length + (cv.education ?? []).length > 0);

  function pickFile(e: Event | DragEvent, set: (f: File) => void) {
    const f = ("dataTransfer" in e && e.dataTransfer ? e.dataTransfer.files : (e.target as HTMLInputElement).files)?.[0];
    if (!f) return;
    if (f.type && f.type !== "application/pdf") { problem = `${f.name} isn't a PDF`; return; }
    problem = "";
    set(f);
  }

  async function read() {
    reading = true;
    problem = "";
    try {
      if (cvFile) {
        const r = await importPdf<CvImport>("cv", cvFile);
        cv = { ...cv, ...r.cv };
        background = { ...background, ...r.background }; // NOTE: name and contact go on top of the CV
        dropped = r.dropped;
      }
      if (letterFile) {
        const r = await importPdf<LetterImport>("letter", letterFile);
        letter = { sentences: r.sentences, liked: [] };
      }
    } catch (e) {
      problem = (e as Error).message;
    }
    reading = false;
  }

  const head = (...xs: unknown[]) => xs.filter((x) => String(x ?? "").trim()).join(" · ");
</script>

<div class="drops">
  {#each [{ label: "Your CV", hint: "Drop a PDF here, or", file: cvFile, set: (f: File) => (cvFile = f), opt: false },
          { label: "A cover letter", hint: "So letters sound like you", file: letterFile, set: (f: File) => (letterFile = f), opt: true }] as d (d.label)}
    <label class="drop" class:has={d.file} ondragover={(e) => e.preventDefault()} ondrop={(e) => (e.preventDefault(), pickFile(e, d.set))}>
      <b>{d.label}{#if d.opt}<span class="soft">&nbsp;(optional)</span>{/if}</b>
      <span class="small">{d.file ? d.file.name : d.hint}</span>
      <span class="pick">{d.file ? "Choose another" : "Choose a file"}</span>
      <input type="file" accept="application/pdf,.pdf" class="sr-only" onchange={(e) => pickFile(e, d.set)} />
    </label>
  {/each}
</div>

{#if !claude && cvFile}
  <Notice tone="needs"><p>Reading a CV needs Claude. Go back one step to connect it, or type your CV below.</p></Notice>
{/if}

{#if reading}
  <Working label="Reading your files…" hint="This takes about a minute. Every line stays as you wrote it." />
{:else if cvFile || letterFile}
  <div><Button variant="primary" onclick={read} disabled={!!cvFile && !claude}>Read my files</Button></div>
{/if}
{#if problem}<Notice tone="needs" role="alert"><p>{problem}</p></Notice>{/if}

{#if found}
  <div class="found">
    <p class="label">Found in your CV · untick what jobhunt should never use</p>
    {#each cv.jobs ?? [] as j (j.id)}
      <label class="entry">
        <input type="checkbox" checked={!j.hidden} onchange={() => (j.hidden = !j.hidden)} />
        <span>
          <span class="kind">Experience</span>
          <b>{head(j.title, j.company, [j.start, j.end].filter(Boolean).join("–"))}</b>
          {#each (j.bullets ?? []).slice(0, 2) as b (b.id)}<span class="small line">{b.text}</span>{/each}
          {#if (j.bullets ?? []).length > 2}<span class="small">and {j.bullets.length - 2} more</span>{/if}
        </span>
      </label>
    {/each}
    {#each cv.education ?? [] as e, n (n)}
      <label class="entry">
        <input type="checkbox" checked={!e.hidden} onchange={() => (e.hidden = !e.hidden)} />
        <span><span class="kind">Education</span><b>{head(e.degree, e.school, [e.start, e.end].filter(Boolean).join("–"))}</b></span>
      </label>
    {/each}
    {#if dropped}
      <p class="small">I left out {dropped} {dropped === 1 ? "line" : "lines"} I couldn't find word for word in your PDF. Add them yourself below if you need them.</p>
    {/if}
  </div>
{/if}

<details bind:open={typing}>
  <summary data-puffie="Every line here goes on your CVs exactly as written.">{found ? "Check or edit every line" : "No PDF? Type your CV instead"}</summary>
  {#if typing}<div class="form"><CV bind:value={cv} /></div>{/if}
</details>

<style>
  .drops { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
  .drop {
    position: relative; display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 18px; text-align: center;
    border: 2px dashed var(--blue); border-radius: 14px; cursor: pointer;
  }
  .drop:hover, .drop:focus-within { border-color: var(--blue-strong); background: var(--field); }
  .drop.has { border-style: solid; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  .soft { font-weight: 600; color: var(--ink-soft); }
  .pick { font-weight: 700; font-size: var(--text-sm); padding: 4px 12px; border-radius: var(--r-btn); background: var(--mist); }
  .found { display: flex; flex-direction: column; gap: 8px; }
  .label { font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); }
  .entry { display: flex; gap: 12px; align-items: flex-start; background: var(--field); border-radius: 12px; padding: 12px 14px; cursor: pointer; }
  .entry input { margin-top: 4px; }
  .entry > span { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .kind { font-size: 12px; font-weight: 800; color: var(--ink-soft); text-transform: uppercase; letter-spacing: 0.04em; }
  .line { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  summary { cursor: pointer; font-weight: 700; color: var(--ink-soft); }
  .form { display: flex; flex-direction: column; gap: 16px; margin-top: 12px; }
</style>
