<script lang="ts">
  // A checkbox with its text beside it.
  // NOTE: no fallback for checked: Svelte refuses bind:checked={undefined} on a prop that has one
  import type { Snippet } from "svelte";

  let { checked = $bindable(), puffie = "", children }:
    { checked?: boolean; puffie?: string; children: Snippet } = $props();
</script>

<label class="check" data-puffie={puffie || undefined}>
  <input type="checkbox" bind:checked />
  <span>{@render children()}</span>
</label>

<style>
  .check { display: flex; align-items: center; gap: 10px; min-height: 44px; font-size: var(--text); cursor: pointer; }
</style>
