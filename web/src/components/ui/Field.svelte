<script lang="ts">
  // A labelled control with an optional hint under it. `puffie` is what Puffie says while you're in it.
  // NOTE: use group for controls made of several parts (chips + input); a <label> would click the first chip
  import type { Snippet } from "svelte";

  let { label, hint = "", puffie = "", group = false, class: cls = "", children }:
    { label: string; hint?: string; puffie?: string; group?: boolean; class?: string; children: Snippet } = $props();
</script>

{#if group}
  <div class="field {cls}" data-puffie={puffie || undefined} role="group" aria-label={label}>
    <span class="label">{label}</span>
    {@render children()}
    {#if hint}<span class="hint">{hint}</span>{/if}
  </div>
{:else}
  <label class="field {cls}" data-puffie={puffie || undefined}>
    <span class="label">{label}</span>
    {@render children()}
    {#if hint}<span class="hint">{hint}</span>{/if}
  </label>
{/if}

<style>
  .field { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  .label { font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); }
  .hint { font-size: var(--text-sm); color: var(--ink-soft); }
</style>
