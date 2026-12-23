<script lang="ts">
  // Where you'd like to work: places for the location filter, and municipalities for Platsbanken.
  import { api } from "../../lib/engine";
  import Chip from "../../components/ui/Chip.svelte";
  import Field from "../../components/ui/Field.svelte";
  import Notice from "../../components/ui/Notice.svelte";
  import Picker, { type PickerOption } from "../../components/ui/Picker.svelte";
  import ChipInput from "./ChipInput.svelte";

  let { value = $bindable() }: { value: Record<string, any> } = $props();
  value.places ??= [];
  value.municipality_codes ??= [];

  // NOTE: a municipality code's first two digits are its county (Malmö 1280: 12, Skåne); [name, short name]
  const Counties: Record<string, [string, string]> = {
    "01": ["Stockholms län", "Stockholm"], "03": ["Uppsala län", "Uppsala"], "04": ["Södermanlands län", "Södermanland"],
    "05": ["Östergötlands län", "Östergötland"], "06": ["Jönköpings län", "Jönköping"], "07": ["Kronobergs län", "Kronoberg"],
    "08": ["Kalmar län", "Kalmar"], "09": ["Gotlands län", "Gotland"], "10": ["Blekinge län", "Blekinge"],
    "12": ["Skåne län", "Skåne"], "13": ["Hallands län", "Halland"], "14": ["Västra Götalands län", "Västra Götaland"],
    "17": ["Värmlands län", "Värmland"], "18": ["Örebro län", "Örebro"], "19": ["Västmanlands län", "Västmanland"],
    "20": ["Dalarnas län", "Dalarna"], "21": ["Gävleborgs län", "Gävleborg"], "22": ["Västernorrlands län", "Västernorrland"],
    "23": ["Jämtlands län", "Jämtland"], "24": ["Västerbottens län", "Västerbotten"], "25": ["Norrbottens län", "Norrbotten"],
  };
  const county = (code: string) => code.slice(0, 2);

  type Muni = { name: string; code: string };
  let munis = $state<Muni[]>([]);
  let problem = $state("");
  const muniName = (code: string) => munis.find((m) => m.code === code)?.name ?? code;
  const codesIn = (cc: string) => munis.filter((m) => county(m.code) === cc).map((m) => m.code);
  const has = (code: string) => value.municipality_codes.includes(code);

  async function loadMunis() {
    if (munis.length) return;
    try {
      munis = (await api<{ results: Muni[] }>("/api/setup/municipalities")).results;
    } catch (err) {
      problem = (err as Error).message;
    }
  }
  $effect(() => { if (value.municipality_codes.length) loadMunis(); });

  // Whole counties first, then every municipality with its county beside it
  const options = $derived.by((): PickerOption[] => {
    const counties = Object.entries(Counties).flatMap(([cc, [name]]) => {
      const codes = codesIn(cc);
      return codes.length ? [{ id: `county-${cc}`, label: name, hint: `All ${codes.length} municipalities`, chosen: codes.every(has) }] : [];
    });
    const each = munis.map((m) => ({ id: m.code, label: m.name, hint: Counties[county(m.code)]?.[0], chosen: has(m.code) }));
    return [...counties, ...each];
  });

  function addPlace(name: string) {
    if (!value.places.some((p: string) => p.toLowerCase() === name.toLowerCase())) value.places = [...value.places, name];
  }

  function pick(o: PickerOption) {
    if (o.id.startsWith("county-")) {
      const cc = o.id.slice("county-".length);
      value.municipality_codes = [...value.municipality_codes, ...codesIn(cc).filter((c) => !has(c))];
      addPlace(Counties[cc][1]); // NOTE: the county's short name ("Skåne"), not all its towns, in the location filter
    } else {
      value.municipality_codes = [...value.municipality_codes, o.id];
      addPlace(o.label);
    }
  }

  // A whole county shows as one chip; removing it removes all its municipalities
  const chips = $derived.by(() => {
    const out: { key: string; label: string; codes: string[] }[] = [];
    const inCounty = new Set<string>();
    for (const [cc, [name]] of Object.entries(Counties)) {
      const codes = codesIn(cc);
      if (codes.length && codes.every(has)) {
        out.push({ key: `county-${cc}`, label: `${name} (${codes.length})`, codes });
        codes.forEach((c) => inCounty.add(c));
      }
    }
    for (const c of value.municipality_codes) if (!inCounty.has(c)) out.push({ key: c, label: muniName(c), codes: [c] });
    return out;
  });
  const remove = (codes: string[]) => (value.municipality_codes = value.municipality_codes.filter((c: string) => !codes.includes(c)));
</script>

<Field label={'Cities, countries, or "Europe"'} group puffie="Towns or cities. I'll find the ones nearby too."
       hint={'Remote ads that say "anywhere" or "worldwide" are kept too.'}>
  <ChipInput bind:value={value.places} placeholder="e.g. Malmö, Sweden" label="Places" />
</Field>

<details open={value.municipality_codes.length > 0} ontoggle={(e) => (e.currentTarget as HTMLDetailsElement).open && loadMunis()}>
  <summary data-puffie="Platsbanken is Sweden's public job board. Pick where you'd work.">In Sweden? Pick your municipalities for Platsbanken</summary>
  <div class="inside">
    {#if chips.length}
      <div class="chips">
        {#each chips as c (c.key)}
          <Chip removable title="Remove {c.label}" onclick={() => remove(c.codes)}>{c.label}</Chip>
        {/each}
      </div>
    {/if}
    <Picker {options} onpick={pick} onopen={loadMunis} label="Municipality or county"
            placeholder="Search a municipality or county" empty={munis.length ? "No municipality or county matches" : "Loading…"} />
    <p class="small">With none picked, Platsbanken searches all of Sweden. Platsbanken ads are in Swedish, so add the Swedish job titles too, under Your career.</p>
  </div>
</details>
{#if problem}<Notice tone="needs"><p>{problem}</p></Notice>{/if}

<style>
  .inside { display: flex; flex-direction: column; gap: 10px; margin-top: 12px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  summary { cursor: pointer; font-size: var(--text); font-weight: 700; color: var(--ink-soft); }
</style>
