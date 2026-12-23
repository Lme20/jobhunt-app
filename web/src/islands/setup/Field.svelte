<script lang="ts">
  // Getting started, first: your field of work. It decides which job boards jobhunt reads
  // (data/fields.toml), then the titles to look for and where.
  import { untrack } from "svelte";
  import type { FieldOption } from "../../lib/setup";
  import Check from "../../components/ui/Check.svelte";
  import Chip from "../../components/ui/Chip.svelte";
  import FormField from "../../components/ui/Field.svelte";
  import ChipInput from "./ChipInput.svelte";
  import Where from "./Where.svelte";

  let { value = $bindable(), where = $bindable(), fields, titles = [] }:
    { value: Record<string, any>; where: Record<string, any>; fields: FieldOption[]; titles?: string[] } = $props();
  value.remote ??= true;
  value.titles ??= [...titles]; // NOTE: resume with what you saved under Your career

  const cur = $derived(fields.find((f) => f.id === value.id));
  // NOTE: saving swaps in fresh answers before the next step shows, briefly without titles
  const picked = $derived<string[]>(value?.titles ?? []);
  // NOTE: titles you typed, apart from the field's own ticks
  let typed = $state<string[]>(value.titles.filter((t: string) => !fields.find((f) => f.id === value.id)?.titles.includes(t)));
  $effect(() => {
    const t = typed; // NOTE: runs when you type a title; untrack so writing titles doesn't rerun it
    untrack(() => {
      const ticks = picked.filter((x: string) => cur?.titles.includes(x));
      value.titles = [...ticks, ...t.filter((x) => !ticks.includes(x))];
    });
  });

  function pick(f: FieldOption) {
    if (f.id === value.id) return;
    value.id = f.id;
    value.titles = [f.titles[0], ...typed];
  }

  function flip(t: string) {
    value.titles = picked.includes(t) ? picked.filter((x: string) => x !== t) : [...picked, t];
  }

  const BOARD: Record<string, string> = { remotive: "Remotive", jobicy: "Jobicy", weworkremotely: "We Work Remotely",
                                         arbeitnow: "Arbeitnow", himalayas: "Himalayas" };
  const boards = $derived(cur ? [`Platsbanken · ${cur.platsbanken}`, ...(value.remote ? cur.remote.map((b) => BOARD[b] ?? b) : [])] : []);
</script>

<div class="fields" role="group" aria-label="Field of work">
  {#each fields as f (f.id)}
    <button type="button" class="tile" class:on={f.id === value.id} aria-pressed={f.id === value.id} onclick={() => pick(f)}
            data-puffie="I'll read the job boards for {f.name.toLowerCase()}.">{f.name}</button>
  {/each}
</div>

{#if cur}
  <div class="pair">
    <div class="box">
      <p class="label">Jobs to look for</p>
      <div class="chips">
        {#each cur.titles as t (t)}
          <Chip tone="white" pressed={picked.includes(t)} onclick={() => flip(t)}>{t}</Chip>
        {/each}
      </div>
      <FormField label="Something else?" group puffie="Type a job title and press Enter. I look for it as you wrote it.">
        <ChipInput bind:value={typed} placeholder="Type a job title" label="Other job titles" />
      </FormField>
    </div>
    <div class="box">
      <p class="label">Where</p>
      <Where bind:value={where} />
      <Check bind:checked={value.remote} puffie="I'll also read remote boards that suit your field, if there are any.">Remote jobs too</Check>
      <p class="label">Boards jobhunt will read for {cur.name.toLowerCase()}</p>
      <ul>{#each boards as b (b)}<li>{b}</li>{/each}</ul>
    </div>
  </div>
{/if}

<style>
  .fields { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 8px; }
  .tile {
    min-height: 64px; padding: 10px; border-radius: 14px; font-weight: 700; font-size: var(--text-sm); line-height: 1.25;
    text-align: center; color: var(--ink); background: var(--field); border: 2px solid var(--mist-strong); cursor: pointer;
    transition: border-color 0.15s, background 0.15s;
  }
  .tile:hover { border-color: var(--blue-strong); }
  .tile.on { border-color: var(--ink); background: var(--panel); }
  .pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }
  .box { display: flex; flex-direction: column; gap: 12px; background: var(--field); border-radius: 12px; padding: 14px 16px; min-width: 0; }
  .label { font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  ul { margin: 0; padding-left: 18px; font-size: var(--text-sm); }
</style>
