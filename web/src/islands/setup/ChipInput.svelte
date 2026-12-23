<script lang="ts">
  // A list of short texts: type, then Enter or comma to add; click a chip to remove it.
  import Chip from "../../components/ui/Chip.svelte";

  let { value = $bindable([]), placeholder = "", label = "" }: { value: string[]; placeholder?: string; label?: string } = $props();
  let text = $state("");

  function add() {
    for (const part of text.split(",").map((s) => s.trim()).filter(Boolean)) {
      if (!value.some((v) => v.toLowerCase() === part.toLowerCase())) value = [...value, part];
    }
    text = "";
  }

  function key(e: KeyboardEvent) {
    if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); }
    else if (e.key === "Backspace" && !text && value.length) value = value.slice(0, -1);
  }
</script>

<div class="chips-in">
  {#each value as v (v)}
    <Chip tone="white" removable title="Remove {v}" onclick={() => (value = value.filter((x) => x !== v))}>{v}</Chip>
  {/each}
  <input bind:value={text} onkeydown={key} onblur={add} {placeholder} aria-label={label || placeholder} />
</div>

<style>
  .chips-in {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    min-height: 44px;
    padding: 5px;
    background: var(--field);
    border: 1.5px solid var(--mist-strong);
    border-radius: var(--r-field);
  }
  .chips-in:focus-within { background: var(--panel); border-color: var(--blue-strong); }
  input { flex: 1; min-width: 140px; min-height: 32px; background: transparent; border: 0; padding: 4px 8px; }
  input:focus { background: transparent; }
</style>
