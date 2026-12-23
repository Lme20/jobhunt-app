<script lang="ts">
  // Settings: every section from Getting started, plus job boards, timing, and the app's own status.
  import { onMount } from "svelte";
  import { allHand, draftFrom, handWritten, loadSetup, saveStep, STEP_INTRO, STEP_NAMES,
           type Answers, type SetupState, type StepId } from "../lib/setup";
  import Button from "../components/ui/Button.svelte";
  import Notice from "../components/ui/Notice.svelte";
  import Tabs from "../components/ui/Tabs.svelte";
  import Section from "./setup/Section.svelte";

  type Tab = StepId | "app";
  let s = $state<SetupState | null>(null);
  let draft = $state<Answers>({});
  let tab = $state<Tab>("cv");
  let busy = $state(false);
  let note = $state("");
  let problem = $state("");

  const hand = $derived(s && tab !== "app" ? handWritten(s, tab) : []);

  // NOTE: what Puffie says beside each tab
  const TAB_LINE: Record<Tab, string> = {
    cv: "Your work history, in your own words.",
    background: "Your details, and what you can and can't do.",
    want: "The kinds of jobs I should look for.",
    where: "Where you'd like to work.",
    voice: "Samples of your writing, so letters sound like you.",
    sources: "The job boards I look through.",
    schedule: "How often I look by myself.",
    app: "How jobhunt itself is doing on this computer.",
  };

  const items = $derived(s ? [
    ...s.steps.map((x) => ({ id: x.id, label: STEP_NAMES[x.id], dot: !x.done && !x.optional, puffie: TAB_LINE[x.id] })),
    { id: "app", label: "App", dot: !s.app.pdf, puffie: TAB_LINE.app },
  ] : []);

  function take(next: SetupState) {
    s = next;
    draft = draftFrom(next.answers);
  }

  onMount(async () => {
    // NOTE: #app and the like open that tab, e.g. from Puffie's "needs you"
    const want = location.hash.slice(1) as Tab;
    try {
      take(await loadSetup());
      if (want === "app" || s!.steps.some((x) => x.id === want)) tab = want;
    } catch (e) {
      problem = (e as Error).message;
    }
  });

  function go(t: string) {
    tab = t as Tab;
    note = problem = "";
    // NOTE: keep the router's state, or Back stops working
    history.replaceState(history.state, "", `#${t}`);
  }

  async function save() {
    if (tab === "app") return;
    busy = true;
    note = problem = "";
    try {
      const next = await saveStep(tab, draft[tab] ?? {});
      take(next);
      note = next.kept?.length ? "Saved. The parts you wrote by hand stay as they are." : "Saved.";
    } catch (e) {
      problem = (e as Error).message;
    }
    busy = false;
  }
</script>

{#if problem && !s}
  <Notice tone="needs" title="Can't reach jobhunt" role="alert"><p>{problem}</p></Notice>
{:else if !s}
  <p class="small">Loading your settings…</p>
{:else}
  <div class="settings">
    <aside>
      <h1 data-intro data-puffie="Everything you told me lives here. Change it any time.">Settings</h1>
      <Tabs {items} value={tab} onchange={go} label="Settings" prefix="settings" vertical />
    </aside>

    <section class="content" id="panel-settings" role="tabpanel" aria-labelledby="tab-settings-{tab}">
      {#if tab === "app"}
        <h2>App</h2>
        <p class="intro">jobhunt runs on this computer, and your CV, jobs and letters stay here.</p>
        <Notice tone={s.app.pdf ? "good" : "needs"}>
          <p>{#if s.app.pdf}Making PDFs: ready ({s.app.pdf}).
            {:else}Making PDFs: not ready yet. jobhunt gets it ready the first time you need a PDF.{/if}</p>
          <!-- TODO: the helper downloads TinyTeX here; until then only ./jh users have it -->
        </Notice>
        <Notice tone={s.app.claude !== "copy-paste" ? "good" : "needs"}>
          <p>{#if s.app.claude === "Claude Code"}Claude: using Claude Code on this computer.
            {:else if s.app.claude === "API"}Claude: using your Anthropic API key. Each rating or letter is billed to it.
            {:else}Claude: not connected, so jobhunt gives you text to paste into claude.ai, and you paste the answer back.{/if}</p>
          <!-- TODO: an API key field here, saved to the macOS Keychain by the helper -->
        </Notice>
      {:else}
        <h2>{STEP_NAMES[tab]}</h2>
        <p class="intro">{STEP_INTRO[tab]}</p>
        {#if hand.length}
          <Notice><p>You wrote {hand.join(" and ")} yourself, so jobhunt leaves {hand.length > 1 ? "them" : "it"} as {hand.length > 1 ? "they are" : "it is"}.
            Delete {hand.length > 1 ? "them" : "it"} there if you'd rather edit {hand.length > 1 ? "them" : "it"} here.</p></Notice>
        {/if}
        {#if !allHand(s, tab)}<div class="form"><Section id={tab} bind:draft {s} onvoice={take} /></div>{/if}
        {#if tab !== "voice" && !allHand(s, tab)}
          <div class="actions"><Button variant="primary" onclick={save} disabled={busy}>Save</Button></div>
        {/if}
      {/if}
      {#if note}<Notice tone="good" role="status"><p>{note}</p></Notice>{/if}
      {#if problem}<Notice tone="needs" role="alert"><p>{problem}</p></Notice>{/if}
    </section>
  </div>
{/if}

<style>
  .settings { display: grid; grid-template-columns: 210px minmax(0, 1fr); gap: 40px; align-items: start; }
  aside { position: sticky; top: 0; display: flex; flex-direction: column; gap: 12px; }
  h1 { font-size: var(--text-lg); padding-left: 14px; }
  .content { max-width: 680px; display: flex; flex-direction: column; gap: 16px; padding-bottom: 8px; }
  h2 { font-size: var(--text-lg); }
  .intro { color: var(--ink-soft); margin-top: -8px; }
  .form { display: flex; flex-direction: column; gap: 16px; }
  .actions { display: flex; gap: 8px; }
  @media (max-width: 760px) {
    .settings { grid-template-columns: minmax(0, 1fr); gap: 20px; }
    aside { position: static; }
    aside :global([role="tablist"]) { flex-direction: row; }
  }
</style>
