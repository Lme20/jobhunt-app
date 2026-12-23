<script lang="ts" module>
  export type PickerOption = { id: string; label: string; hint?: string; chosen?: boolean };
</script>

<script lang="ts">
  // A search list for long lists: the list opens when you click in, narrows as you type, and you pick with a
  // click or the arrow keys and Enter. It stays open, so you can pick several. Escape closes it.
  // NOTE: matching ignores case and accents ("goteborg" finds Göteborg); labels that start with the text come
  // first, then labels or hints that contain it
  let { options, onpick, placeholder = "", label, empty = "Nothing matches", onopen }: {
    options: PickerOption[];
    onpick: (o: PickerOption) => void;
    placeholder?: string;
    label: string;
    empty?: string;
    onopen?: () => void;
  } = $props();

  const id = $props.id();
  let text = $state("");
  let open = $state(false);
  let active = $state(0);

  const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const shown = $derived.by(() => {
    const q = fold(text.trim());
    if (!q) return options;
    const starts: PickerOption[] = [];
    const inside: PickerOption[] = [];
    for (const o of options) {
      const l = fold(o.label);
      if (l.startsWith(q)) starts.push(o);
      else if (l.includes(q) || (o.hint && fold(o.hint).includes(q))) inside.push(o);
    }
    return [...starts, ...inside];
  });

  function show() {
    if (!open) onopen?.();
    open = true;
  }

  function pick(o: PickerOption | undefined) {
    if (!o || o.chosen) return;
    onpick(o);
    text = "";
    active = 0;
  }

  function key(e: KeyboardEvent) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      show();
      const n = shown.length;
      if (n) active = (active + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (open) pick(shown[active]);
    } else if (e.key === "Escape") {
      open = false;
    }
  }

  // NOTE: keep the highlighted row in view while the arrow keys move through a long list
  $effect(() => {
    if (open) document.getElementById(`${id}-${active}`)?.scrollIntoView({ block: "nearest" });
  });
</script>

<div class="picker">
  <input bind:value={text} {placeholder} aria-label={label} role="combobox" autocomplete="off"
         aria-expanded={open} aria-controls="{id}-list" aria-autocomplete="list"
         aria-activedescendant={open && shown.length ? `${id}-${active}` : undefined}
         onfocus={show} onclick={show} onblur={() => (open = false)} onkeydown={key}
         oninput={() => { active = 0; show(); }} />
  {#if open}
    <!-- NOTE: mousedown, not click: a click would blur the field first and close the list -->
    <ul class="list" id="{id}-list" role="listbox" aria-label={label}>
      {#each shown as o, i (o.id)}
        <li id="{id}-{i}" role="option" aria-selected={i === active} aria-disabled={o.chosen || undefined}
            class:active={i === active} class:chosen={o.chosen}
            onmousedown={(e) => { e.preventDefault(); pick(o); }} onmousemove={() => (active = i)}>
          <span class="name">{o.label}</span>
          {#if o.chosen}<span class="hint">Picked</span>{:else if o.hint}<span class="hint">{o.hint}</span>{/if}
        </li>
      {:else}
        <li class="none" role="presentation">{empty}</li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .picker { position: relative; }
  input { width: 100%; }
  .list {
    position: absolute;
    z-index: 5;
    top: calc(100% + 4px);
    left: 0;
    right: 0;
    max-height: 260px;
    overflow-y: auto;
    margin: 0;
    padding: 4px;
    list-style: none;
    background: var(--panel);
    border: 1.5px solid var(--mist-strong);
    border-radius: var(--r-field);
    box-shadow: 0 10px 30px rgba(31, 74, 99, 0.14);
  }
  li {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
    padding: 7px 10px;
    border-radius: 8px;
    font-size: var(--text);
    cursor: pointer;
  }
  li.active { background: var(--mist); }
  li.chosen { cursor: default; color: var(--ink-soft); }
  .name { font-weight: 600; }
  .hint { font-size: var(--text-sm); color: var(--ink-soft); white-space: nowrap; }
  .none { color: var(--ink-soft); cursor: default; }
</style>
