<script lang="ts">
  // A row or column of tabs. Arrow keys move between them; the parent shows the matching panel.
  // NOTE: give the panel id="panel-<prefix>" and aria-labelledby="tab-<prefix>-<value>"
  type Item = { id: string; label: string; dot?: boolean; puffie?: string };
  let { items, value, onchange, label, prefix, vertical = false }:
    { items: Item[]; value: string; onchange: (id: string) => void; label: string; prefix: string; vertical?: boolean } = $props();

  let list: HTMLElement;

  function key(e: KeyboardEvent, i: number) {
    const back = vertical ? "ArrowUp" : "ArrowLeft";
    const next = vertical ? "ArrowDown" : "ArrowRight";
    const to = e.key === next ? (i + 1) % items.length : e.key === back ? (i - 1 + items.length) % items.length
      : e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : -1;
    if (to < 0) return;
    e.preventDefault();
    onchange(items[to].id);
    (list.querySelectorAll("[role=tab]")[to] as HTMLElement)?.focus();
  }
</script>

<div class="tabs" class:vertical role="tablist" aria-label={label} aria-orientation={vertical ? "vertical" : "horizontal"} bind:this={list}>
  {#each items as t, i (t.id)}
    <button type="button" role="tab" id="tab-{prefix}-{t.id}" aria-controls="panel-{prefix}"
            aria-selected={t.id === value} tabindex={t.id === value ? 0 : -1} class:on={t.id === value}
            data-puffie={t.puffie} onclick={() => onchange(t.id)} onkeydown={(e) => key(e, i)}>
      <span>{t.label}</span>
      {#if t.dot}<span class="dot" title="Not filled in yet"></span>{/if}
    </button>
  {/each}
</div>

<style>
  .tabs { display: flex; gap: 4px; flex-wrap: wrap; }
  .vertical { flex-direction: column; }
  button {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    min-height: 36px;
    padding: 0 14px;
    border: 0;
    border-radius: var(--r-tab);
    background: transparent;
    color: var(--ink-soft);
    font: inherit;
    font-size: var(--text);
    font-weight: 700;
    text-align: left;
    cursor: pointer;
    transition: background-color 0.15s;
  }
  button:hover { background: var(--mist); }
  button.on { background: var(--ink); color: #fff; }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--needs-mark); flex: none; }
</style>
