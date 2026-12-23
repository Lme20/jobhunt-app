<script lang="ts">
  // Your career: job titles (with help from ESCO, the EU's list of occupations), titles to skip, level.
  import { api } from "../../lib/engine";
  import Button from "../../components/ui/Button.svelte";
  import Chip from "../../components/ui/Chip.svelte";
  import Field from "../../components/ui/Field.svelte";
  import Notice from "../../components/ui/Notice.svelte";
  import Radios from "../../components/ui/Radios.svelte";
  import ChipInput from "./ChipInput.svelte";

  let { value = $bindable(), sweden = false }: { value: Record<string, any>; sweden?: boolean } = $props();
  value.titles ??= [];
  value.avoid ??= [];
  value.level ??= "any";

  type Hit = { title: string; uri: string };
  type Occ = { title: string; local: string | null; other_names: string[]; skills: string[] };
  let q = $state("");
  let lang = $state("en");
  let hits = $state<Hit[]>([]);
  let picked = $state<Occ | null>(null);
  let looking = $state(false);
  let problem = $state("");

  async function search(e: Event) {
    e.preventDefault();
    if (!q.trim()) return;
    looking = true;
    problem = "";
    picked = null;
    try {
      hits = (await api<{ results: Hit[] }>(`/api/setup/occupations?q=${encodeURIComponent(q)}&lang=${lang}`)).results;
      if (!hits.length) problem = "No match. Try another word, or type your titles below.";
    } catch (err) {
      problem = (err as Error).message;
    }
    looking = false;
  }

  async function pick(h: Hit) {
    looking = true;
    try {
      picked = (await api<{ results: Occ }>(`/api/setup/occupation?uri=${encodeURIComponent(h.uri)}&lang=${lang}`)).results;
      addTitle(h.title);
      // NOTE: offer the Swedish name too, for Platsbanken; ESCO writes some as "name, qualifier"
      if (lang === "en" && picked.local) picked.other_names = [picked.local.split(",")[0], ...picked.other_names];
      value.skills_hint = [...new Set([...(value.skills_hint ?? []), ...picked.skills])];
    } catch (err) {
      problem = (err as Error).message;
    }
    looking = false;
  }

  const has = (t: string) => value.titles.some((x: string) => x.toLowerCase() === t.toLowerCase());
  const addTitle = (t: string) => { if (!has(t)) value.titles = [...value.titles, t]; };
  const toggle = (t: string) => (value.titles = has(t) ? value.titles.filter((x: string) => x.toLowerCase() !== t.toLowerCase()) : [...value.titles, t]);
</script>

<p>Tell jobhunt what jobs to look for. It keeps only ads whose title matches one of yours.</p>

<form class="find" onsubmit={search}>
  <Field label="What do you do, or want to do?" puffie="Type your job, and I'll find the names ads use for it.">
    <span class="line">
      <input bind:value={q} placeholder="e.g. nurse, electrician, accountant" />
      <select bind:value={lang} aria-label="Language of the job titles">
        <option value="en">English</option>
        <option value="sv">Svenska</option>
        <option value="de">Deutsch</option>
        <option value="fr">Français</option>
        <option value="es">Español</option>
      </select>
      <Button type="submit" disabled={looking}>Find</Button>
    </span>
  </Field>
</form>

{#if hits.length && !picked}
  <p class="small">Pick the closest one; you can add more after.</p>
  <div class="chips">{#each hits as h (h.uri)}<Chip onclick={() => pick(h)}>{h.title}</Chip>{/each}</div>
{/if}

{#if picked?.other_names.length}
  <p class="small">Other names ads use for "{picked.title}". Tap the ones you'd apply to:</p>
  <div class="chips">
    {#each picked.other_names as n (n)}<Chip pressed={has(n)} onclick={() => toggle(n)}>{n}</Chip>{/each}
  </div>
{/if}
{#if problem}<Notice tone="needs"><p>{problem}</p></Notice>{/if}

<Field label="Job titles to look for" group puffie="Job titles to look for. Swedish and English both work."
       hint={`Titles are matched as whole words: "nurse" finds "Nurse" and "Nurses", but not "Nursery teacher".${sweden ? " Platsbanken ads are in Swedish, so add the Swedish titles too (the first suggestion above)." : ""}`}>
  <ChipInput bind:value={value.titles} placeholder="Type a title, then Enter" label="Job titles" />
</Field>

<Field label="Titles to skip" group puffie="I'll skip ads with these words in the title.">
  <ChipInput bind:value={value.avoid} placeholder="e.g. night nurse" label="Titles to skip" />
</Field>

<Radios legend="Level" bind:value={value.level} puffie="This helps me skip ads that ask for far more years than you have." options={[
  { value: "entry", label: "Starting out: skip senior and manager roles, and ads asking for 5+ years" },
  { value: "experienced", label: "Experienced: skip internships and trainee roles" },
  { value: "any", label: "Any level" },
]} />

<style>
  .find { display: contents; }
  .line { display: flex; gap: 8px; }
  .line select { width: auto; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
</style>
