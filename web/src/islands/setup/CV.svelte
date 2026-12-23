<script lang="ts">
  // Your CV, as entries in your own words. Claude only picks and orders them (bank.toml).
  import { newId } from "../../lib/setup";
  import Button from "../../components/ui/Button.svelte";
  import Card from "../../components/ui/Card.svelte";
  import Check from "../../components/ui/Check.svelte";
  import Field from "../../components/ui/Field.svelte";

  type Bullet = { id: string; title: string; text: string; title_sv?: string; text_sv?: string };
  type Job = { id: string; company: string; place: string; title: string; start: string; end: string; bullets: Bullet[] };
  type Edu = { school: string; place: string; degree: string; start: string; end: string };

  let { value = $bindable() }: { value: Record<string, any> } = $props();
  value.jobs ??= [];
  value.education ??= [];
  // NOTE: start a new user with one empty job, so the form isn't blank
  if (!value.jobs.length) value.jobs = [emptyJob()];

  function emptyJob(): Job {
    const id = newId("job");
    return { id, company: "", place: "", title: "", start: "", end: "", bullets: [{ id: `${id}-1`, title: "", text: "" }] };
  }
  const addJob = () => (value.jobs = [...value.jobs, emptyJob()]);
  const dropJob = (j: Job) => (value.jobs = value.jobs.filter((x: Job) => x !== j));
  const addBullet = (j: Job) => (j.bullets = [...j.bullets, { id: newId(j.company || "item"), title: "", text: "" }]);
  const dropBullet = (j: Job, b: Bullet) => (j.bullets = j.bullets.filter((x) => x !== b));
  const addEdu = () => (value.education = [...value.education, { school: "", place: "", degree: "", start: "", end: "" }]);
  const dropEdu = (e: Edu) => (value.education = value.education.filter((x: Edu) => x !== e));
</script>

<Field label="A few lines about you, for the top of your CV" puffie="Two lines about you. I'll use it at the top of your CV.">
  <textarea bind:value={value.summary} rows="3" placeholder="e.g. Electrician with six years in homes and offices, known for tidy work and clear planning."></textarea>
</Field>

<Check bind:checked={value.bilingual} puffie="Tick this and I can send your CV in Swedish when an ad is in Swedish.">I also apply in Swedish</Check>
{#if value.bilingual}
  <Field label="The same lines in Swedish"
         hint="A CV goes out in Swedish only when everything chosen for it has Swedish text; otherwise it stays English.">
    <textarea bind:value={value.summary_sv} rows="3"></textarea>
  </Field>
{/if}

<div class="part">
  <h3>Jobs</h3>
  <p class="small">Newest first. Under each, short points about what you did. Each application shows the ones that fit it best.</p>
</div>
{#each value.jobs as j, ji (j.id)}
  <Card tone="mist">
    <div class="two">
      <Field label="Employer" puffie="The company you worked for."><input bind:value={j.company} /></Field>
      <Field label="Where"><input bind:value={j.place} placeholder="e.g. Malmö" /></Field>
      <Field label="Your role" puffie="Your job title there, as it was."><input bind:value={j.title} /></Field>
      <div class="dates">
        <Field label="From"><input bind:value={j.start} placeholder="e.g. 2019" /></Field>
        <Field label="To"><input bind:value={j.end} placeholder="e.g. now" /></Field>
      </div>
    </div>
    {#each j.bullets as b, bi (b.id)}
      <div class="bullet">
        <Field label="Point {bi + 1}: a short name (optional)"><input bind:value={b.title} placeholder="e.g. New flats" /></Field>
        <Field label="What you did, and the result" puffie="One thing you did, with a number if you have one.">
          <textarea bind:value={b.text} rows="2" placeholder="e.g. Wired 40 new flats, from drawings to final inspection."></textarea>
        </Field>
        {#if value.bilingual}
          <Field label="In Swedish"><textarea bind:value={b.text_sv} rows="2"></textarea></Field>
        {/if}
        {#if j.bullets.length > 1}<div><Button variant="link" onclick={() => dropBullet(j, b)}>Remove this point</Button></div>{/if}
      </div>
    {/each}
    <div class="row">
      <Button variant="plain" size="sm" onclick={() => addBullet(j)}
              puffie="Add as many as you like. More points give me more to choose from.">Add a point</Button>
      {#if value.jobs.length > 1}<Button variant="link" onclick={() => dropJob(j)}>Remove job {ji + 1}</Button>{/if}
    </div>
  </Card>
{/each}
<div><Button onclick={addJob}>Add a job</Button></div>

<div class="part"><h3>Education</h3></div>
{#each value.education as e, ei (ei)}
  <Card tone="mist">
    <div class="two">
      <Field label="School"><input bind:value={e.school} /></Field>
      <Field label="Where"><input bind:value={e.place} /></Field>
      <Field label="What you studied"><input bind:value={e.degree} /></Field>
      <div class="dates">
        <Field label="From"><input bind:value={e.start} /></Field>
        <Field label="To"><input bind:value={e.end} /></Field>
      </div>
    </div>
    <div><Button variant="link" onclick={() => dropEdu(e)}>Remove</Button></div>
  </Card>
{/each}
<div><Button onclick={addEdu}>Add education</Button></div>

<div class="part"><h3>Languages and interests</h3></div>
<Field label="Languages" puffie="Say how well, too: native, fluent, good, basic.">
  <input bind:value={value.languages} placeholder="e.g. Swedish (native), English (fluent)" />
</Field>
<Field label="Interests (optional)"><input bind:value={value.interests} /></Field>
<!-- TODO: skills and projects sections; for now the CV leaves them out when the bank has none -->

<style>
  .part { margin-top: 12px; display: flex; flex-direction: column; gap: 4px; }
  h3 { font-size: var(--text-md); }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .dates { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  @media (max-width: 560px) { .two { grid-template-columns: 1fr; } }
  /* NOTE: white fields on the tinted job box */
  .two :global(input), .bullet :global(input), .bullet :global(textarea) { background: var(--panel); }
  .bullet { border-left: 3px solid var(--blue); padding-left: 12px; display: flex; flex-direction: column; gap: 10px; }
  .row { display: flex; align-items: center; gap: 12px; }
</style>
