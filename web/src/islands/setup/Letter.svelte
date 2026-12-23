<script lang="ts">
  // Getting started: sentences from a letter you sent. The ones you tick become a voice sample
  // (data/voice/), so new letters copy their tone; the sentences themselves are never reused.
  import { importPdf, type LetterImport } from "../../lib/setup";
  import Notice from "../../components/ui/Notice.svelte";
  import Working from "../../components/ui/Working.svelte";

  let { value = $bindable(), files = [] }: { value: Record<string, any>; files?: string[] } = $props();
  value.sentences ??= [];
  value.liked ??= [];
  let reading = $state(false);
  let problem = $state("");
  const chars = $derived(value.liked.reduce((n: number, i: number) => n + (value.sentences[i]?.length ?? 0), 0));

  function flip(i: number) {
    value.liked = value.liked.includes(i) ? value.liked.filter((x: number) => x !== i) : [...value.liked, i];
  }

  async function add(e: Event) {
    const f = (e.target as HTMLInputElement).files?.[0];
    if (!f) return;
    reading = true;
    problem = "";
    try {
      const r = await importPdf<LetterImport>("letter", f);
      value.sentences = r.sentences;
      value.liked = [];
    } catch (err) {
      problem = (err as Error).message;
    }
    reading = false;
  }
</script>

{#if reading}
  <Working label="Reading your letter…" />
{:else if value.sentences.length}
  <div class="list">
    {#each value.sentences as s, i (i)}
      <button type="button" class="sentence" class:on={value.liked.includes(i)} aria-pressed={value.liked.includes(i)} onclick={() => flip(i)}>
        <span class="tick" aria-hidden="true">{value.liked.includes(i) ? "✓" : ""}</span>{s}
      </button>
    {/each}
  </div>
  {#if value.liked.length && chars < 200}
    <p class="small" role="status">Tick a few more, so there's enough to go on ({chars} of 200 characters).</p>
  {/if}
{:else}
  <label class="drop">
    <b>Add a letter you've sent</b>
    <span class="small">A PDF. You can also skip this and add one later in Settings.</span>
    <span class="pick">Choose a file</span>
    <input type="file" accept="application/pdf,.pdf" class="sr-only" onchange={add} />
  </label>
{/if}
{#if files.length}<p class="small">Already saved: {files.join(", ")}</p>{/if}
{#if problem}<Notice tone="needs" role="alert"><p>{problem}</p></Notice>{/if}

<style>
  .list { display: flex; flex-direction: column; gap: 8px; }
  .sentence {
    display: flex; gap: 10px; text-align: left; min-height: 44px; padding: 10px 14px; border-radius: 12px; font-size: var(--text);
    color: var(--ink); background: var(--field); border: 2px solid var(--mist-strong); cursor: pointer;
  }
  .sentence.on { background: var(--good); color: var(--good-ink); border-color: var(--grass); }
  .tick { flex: 0 0 14px; font-weight: 800; }
  .drop {
    position: relative; display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 18px; text-align: center;
    border: 2px dashed var(--blue); border-radius: 14px; cursor: pointer;
  }
  .drop:hover, .drop:focus-within { border-color: var(--blue-strong); background: var(--field); }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  .pick { font-weight: 700; font-size: var(--text-sm); padding: 4px 12px; border-radius: var(--r-btn); background: var(--mist); }
</style>
