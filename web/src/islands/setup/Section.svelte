<script lang="ts">
  // One section's form. Getting started and Settings show the same ones.
  import type { Answers, SetupState, StepId } from "../../lib/setup";
  import Check from "../../components/ui/Check.svelte";
  import Field from "../../components/ui/Field.svelte";
  import CV from "./CV.svelte";
  import Background from "./Background.svelte";
  import Want from "./Want.svelte";
  import Where from "./Where.svelte";
  import Voice from "./Voice.svelte";
  import Sources from "./Sources.svelte";

  let { id, draft = $bindable(), s, onvoice }:
    { id: StepId; draft: Answers; s: SetupState; onvoice: (next: SetupState) => void } = $props();
  const step = $derived(s.steps.find((x) => x.id === id));
</script>

{#if id === "cv"}
  <CV bind:value={draft.cv!} />
{:else if id === "background"}
  <Background bind:value={draft.background!} hints={draft.want?.skills_hint ?? []} />
{:else if id === "want"}
  <Want bind:value={draft.want!} sweden={!!draft.where?.municipality_codes?.length} />
{:else if id === "where"}
  <Where bind:value={draft.where!} />
{:else if id === "voice"}
  <Voice files={(step?.files ?? []) as string[]} onsaved={onvoice} />
{:else if id === "sources"}
  <Sources bind:value={draft.sources!} keys={(step?.keys ?? {}) as Record<string, boolean>} sweden={!!draft.where?.municipality_codes?.length} />
{:else if id === "schedule"}
  {@const w = draft.schedule!}
  <Check bind:checked={w.fetch_on_start} puffie="Each time jobhunt starts, I'll check the boards first.">Look for new jobs when jobhunt starts</Check>
  <Field label="Look by itself" puffie="I look by myself in the background, even when jobhunt is closed.">
    <select bind:value={w.every_hours}>
      <option value={0}>only when I ask</option>
      <option value={6}>every 6 hours</option>
      <option value={12}>every 12 hours</option>
      <option value={24}>once a day</option>
      <option value={48}>every 2 days</option>
    </select>
  </Field>
  <p class="small">This works while your Mac is on and you're logged in, even when jobhunt is closed. After sleep, it catches up.</p>
{/if}
