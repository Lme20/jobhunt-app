<script lang="ts">
  // Where to look: job boards jobhunt can read. Company boards and crawled sites stay in config.toml.
  import Check from "../../components/ui/Check.svelte";
  import Chip from "../../components/ui/Chip.svelte";
  import Field from "../../components/ui/Field.svelte";

  let { value = $bindable(), keys = {}, sweden = false }:
    { value: Record<string, any>; keys?: Record<string, boolean>; sweden?: boolean } = $props();

  // NOTE: first visit: turn on the boards with every kind of job
  if (Object.keys(value).length === 0) Object.assign(value, { jobtech: sweden, arbeitnow: true, himalayas: true, jooble: true });

  // NOTE: slugs from remotive.com/api/remote-jobs/categories (checked 2026-12-06)
  const REMOTIVE = [
    ["", "Off"], ["customer-service", "Customer service"], ["design", "Design"], ["education", "Teaching"],
    ["engineering", "Engineering"], ["finance", "Finance"], ["human-resources", "HR"], ["legal", "Legal"],
    ["marketing", "Marketing"], ["medical", "Medical"], ["operations", "Operations"], ["project-management", "Project management"],
    ["sales", "Sales"], ["software-development", "Software"], ["travel-and-hospitality", "Travel and hospitality"],
    ["writing", "Writing"], ["all-others", "Other"],
  ];
  const NORDIC = ["SE", "DK", "NO", "FI"];
  const ADZUNA = [["gb", "UK"], ["de", "Germany"], ["fr", "France"], ["nl", "Netherlands"], ["es", "Spain"], ["it", "Italy"], ["pl", "Poland"], ["at", "Austria"]];

  const flip = (k: string, item: string) =>
    (value[k] = (value[k] ?? []).includes(item) ? value[k].filter((x: string) => x !== item) : [...(value[k] ?? []), item]);
</script>

<p>Every board here has jobs in all fields. Your job titles decide what's kept.</p>

<ul class="boards">
  <li>
    <Check bind:checked={value.jobtech} puffie="Every ad from Sweden's public employment service."><b>Platsbanken</b></Check>
    <p class="small">Every ad from Sweden's public employment service.</p>
  </li>
  <li>
    <Check bind:checked={value.jooble}><b>Jooble</b></Check>
    <p class="small">Ads from many job sites, by place.
      {#if !keys.JOOBLE_KEY}<span class="need">Needs a free key: set <code>JOOBLE_KEY</code> (jooble.org/api/about). Skipped without it.</span>{/if}</p>
  </li>
  <li>
    <Check bind:checked={value.adzuna}><b>Adzuna</b></Check>
    <p class="small">Large boards across Europe (no Sweden).
      {#if !keys.ADZUNA_APP_ID || !keys.ADZUNA_APP_KEY}<span class="need">Needs free keys: <code>ADZUNA_APP_ID</code> and <code>ADZUNA_APP_KEY</code> (developer.adzuna.com).</span>{/if}</p>
    {#if value.adzuna}
      <div class="chips">{#each ADZUNA as [c, n] (c)}<Chip tone="white" pressed={!!value.adzuna_countries?.includes(c)} onclick={() => flip("adzuna_countries", c)}>{n}</Chip>{/each}</div>
    {/if}
  </li>
  <li>
    <Check bind:checked={value.arbeitnow}><b>Arbeitnow</b></Check>
    <p class="small">Europe, mostly Germany. Many ads in English.</p>
  </li>
  <li>
    <Check bind:checked={value.himalayas}><b>Himalayas</b></Check>
    <p class="small">Remote jobs, searched with your titles.</p>
  </li>
  <li>
    <Field label="Remotive: remote jobs in one field">
      <select bind:value={value.remotive}>{#each REMOTIVE as [v, n] (v)}<option value={v}>{n}</option>{/each}</select>
    </Field>
  </li>
  <li>
    <Field label="Jobicy: remote jobs">
      <select bind:value={value.jobicy}>
        <option value="">Off</option><option value="europe">Europe</option><option value="uk">UK</option><option value="usa">USA</option>
      </select>
    </Field>
  </li>
  <li>
    <p><b>The Hub</b>: Nordic startups</p>
    <div class="chips">{#each NORDIC as c (c)}<Chip tone="white" pressed={!!value.thehub?.includes(c)} onclick={() => flip("thehub", c)}>{c}</Chip>{/each}</div>
  </li>
  <li>
    <Check bind:checked={value.workingnomads}><b>Working Nomads</b></Check>
    <Check bind:checked={value.weworkremotely}><b>We Work Remotely</b></Check>
    <p class="small">Remote jobs, mostly in tech, marketing and support.</p>
  </li>
</ul>
<p class="small">To follow one company's own careers page, run <code>./jh detect &lt;careers page&gt;</code> and paste what it prints into config.toml.</p>
<!-- TODO: a "follow a company" field here that runs detect and writes the [[board]] stanza -->

<style>
  .boards { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
  .boards li { background: var(--field); border-radius: var(--r-row); padding: 6px 16px 12px; display: flex; flex-direction: column; gap: 4px; }
  .boards li > p.small { margin-left: 28px; }
  .boards li > p:not(.small) { padding-top: 8px; font-size: var(--text); }
  .boards select { background: var(--panel); }
  .boards li :global(.field) { padding-top: 8px; }
  .need { display: block; color: var(--needs-ink); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 0 28px; }
</style>
