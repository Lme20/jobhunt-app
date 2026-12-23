<script lang="ts">
  // About you: contact details for [me], facts and skills for profile.md. Claude may use only these.
  import Chip from "../../components/ui/Chip.svelte";
  import Field from "../../components/ui/Field.svelte";

  let { value = $bindable(), hints = [] }: { value: Record<string, any>; hints?: string[] } = $props();

  value.location ??= value.city; // NOTE: older answers called it city
  // NOTE: skills are comma-separated text, the format rank.stack_levels reads
  const listed = (t: string) =>
    ["comfortable", "used", "basics"].some((k) => (value[k] ?? "").toLowerCase().split(/,\s*/).includes(t.toLowerCase()));
  const add = (t: string) => (value.used = value.used ? `${value.used}, ${t}` : t);
  const open = $derived(hints.filter((h) => !listed(h)));
</script>

<p>Claude uses only what you write here and in your CV. The more honest it is, the better the fit ratings.</p>

<h3>On top of your CV and letter</h3>
<div class="two">
  <Field label="Your name"><input bind:value={value.name} autocomplete="name" /></Field>
  <Field label="Where you live" puffie="Your town. It goes at the top of your CV and letters."><input bind:value={value.location} placeholder="e.g. Malmö, Sweden" /></Field>
  <Field label="Email"><input type="email" bind:value={value.email} autocomplete="email" /></Field>
  <Field label="Phone"><input type="tel" bind:value={value.phone} autocomplete="tel" /></Field>
  <Field label="Website (optional)"><input type="url" bind:value={value.website} placeholder="https://" /></Field>
  <Field label="LinkedIn (optional)"><input type="url" bind:value={value.linkedin} placeholder="https://www.linkedin.com/in/…" /></Field>
</div>
<!-- NOTE: GitHub stays a config.toml field; few people outside tech list one -->
<Field label="Languages you work in"><input bind:value={value.languages} placeholder="e.g. Swedish and English" /></Field>

<Field label="Facts about you, one per line" puffie="Things I may say about you in a letter. Only true ones, please.">
  <textarea bind:value={value.facts} rows="5"
    placeholder={"Nurse at Skåne University Hospital since 2019\nDiploma in nursing, Lund University, 2018\nCan start in March"}></textarea>
</Field>

<h3>Skills, comma-separated</h3>
{#if open.length}
  <p class="small">From your occupation. Tap one to add it to "used":</p>
  <div class="chips">{#each open as h (h)}<Chip onclick={() => add(h)}>{h}</Chip>{/each}</div>
{/if}
<Field label="Comfortable: you'd do it on day one" puffie="Skills you'd use on your first day without help."><input bind:value={value.comfortable} /></Field>
<Field label="Used: you've done it, not daily"><input bind:value={value.used} /></Field>
<Field label="Basics: you know a little"><input bind:value={value.basics} /></Field>

<Field label="What you don't have or don't want, one per line" puffie="I'll warn you about jobs that need these, and never claim them.">
  <textarea bind:value={value.gaps} rows="3" placeholder={"No ICU experience\nNo night shifts"}></textarea>
</Field>
<!-- TODO: rank's skill matching knows tech terms only (ats.keyword_gaps); other fields get no skills score yet -->

<style>
  h3 { font-size: var(--text-md); margin-top: 8px; }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  @media (max-width: 560px) { .two { grid-template-columns: 1fr; } }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
</style>
