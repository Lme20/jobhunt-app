<script lang="ts">
  // Pick one of a few options.
  let { value = $bindable(), options, legend, puffie = "" }:
    { value: string; options: { value: string; label: string }[]; legend: string; puffie?: string } = $props();
</script>

<fieldset class="radios" data-puffie={puffie || undefined}>
  <legend>{legend}</legend>
  {#each options as o (o.value)}
    <label><input type="radio" bind:group={value} value={o.value} /> <span>{o.label}</span></label>
  {/each}
</fieldset>

<style>
  .radios { border: 0; margin: 0; padding: 0; display: flex; flex-direction: column; }
  legend { padding: 0; margin-bottom: 4px; font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); }
  label { display: flex; align-items: center; gap: 10px; min-height: 40px; font-size: var(--text); cursor: pointer; }
</style>
