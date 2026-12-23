<script lang="ts">
  // Getting started: shown once, one step at a time. The field of work comes first, as it decides which job
  // boards jobhunt reads. Only what's needed to start lives here; everything else is in Settings.
  import { onMount } from "svelte";
  import { api, demo } from "../lib/engine";
  import { draftFrom, finishWelcome, handWritten, loadSetup, saveStep, START_INTRO, START_NAMES,
           type Answers, type SetupState, type StartId } from "../lib/setup";
  import Button from "../components/ui/Button.svelte";
  import Notice from "../components/ui/Notice.svelte";
  import Progress from "../components/ui/Progress.svelte";
  import FieldStep from "./setup/Field.svelte";
  import Claude from "./setup/Claude.svelte";
  import Import from "./setup/Import.svelte";
  import Letter from "./setup/Letter.svelte";

  type Id = StartId | "ready";
  let s = $state<SetupState | null>(null);
  let draft = $state<Answers>({});
  let letter = $state<Record<string, any>>({ sentences: [], liked: [] }); // NOTE: not an answer; kept apart from draft
  let claudeReady = $state(false);
  let i = $state(0);
  let busy = $state(false);
  let problem = $state("");
  let top: HTMLElement;

  const order = $derived<Id[]>([...(s?.welcome ?? []), "ready"]);
  const id = $derived<Id>(order[i] ?? "field");
  const last = $derived(id === "ready");
  const hand = $derived(s && id === "cv" ? handWritten(s, "cv") : []);
  const cvDone = $derived(!!s?.steps.find((x) => x.id === "cv")?.done);
  const home = import.meta.env.BASE_URL.replace(/\/?$/, "/");
  const liked = $derived((letter.liked as number[]).map((n) => letter.sentences[n]).filter(Boolean) as string[]);
  const field = $derived(s?.fields.find((f) => f.id === draft.field?.id));

  // NOTE: what a step needs before you can go on; the rest can wait for Settings
  const ready = $derived.by(() => {
    if (id === "field") return !!draft.field?.id && !!draft.field?.titles?.length;
    if (id === "cv") return hand.length > 0 || cvDone || (draft.cv?.jobs ?? []).some((j: any) => !j.hidden && j.bullets?.some((b: any) => b.text?.trim()));
    if (id === "letter") return !liked.length || liked.join(" ").length >= 200;
    return true;
  });

  // NOTE: what Puffie says as each step opens
  const GREETING: Record<Id, string> = {
    field: "Hi, I'm Puffie! First: what kind of work are you after?",
    claude: "I write your applications with Claude. Sign in once and I do the rest.",
    cv: "Drop your CV and I sort it into pieces. Your words stay yours.",
    letter: "Tick the sentences that sound like you. I copy the tone, not the words.",
    // TODO: point to the fine-tuning page once it exists, instead of Settings
    ready: "All set! After this, you can fine-tune everything in Settings.",
  };
  const NAME = (x: Id) => (x === "ready" ? "You're all set" : START_NAMES[x]);
  const INTRO = (x: Id) => (x === "ready" ? "jobhunt keeps all of this in files on your computer. Nothing goes to a jobhunt server." : START_INTRO[x]);

  function take(next: SetupState) {
    s = next;
    draft = draftFrom(next.answers);
  }

  onMount(async () => {
    try {
      take(await loadSetup());
      if (!s!.start) throw new Error("jobhunt needs a restart to show the new Getting started. Quit it from the menu bar and open it again.");
      claudeReady = !!s!.start.find((x) => x.id === "claude")?.done;
      // NOTE: resume where you stopped: the first step that still needs you
      const first = s!.start.findIndex((x) => !x.done && !x.optional);
      i = demo ? 0 : first < 0 ? s!.welcome.length : first; // NOTE: the demo shows the whole flow
    } catch (e) {
      problem = (e as Error).message;
      s = null; // NOTE: show the problem instead of a half-loaded page
    }
  });

  function show(n: number) {
    i = n;
    top?.scrollIntoView({ block: "start" });
  }

  async function save() {
    if (id === "field") {
      const f = draft.field!;
      take(await saveStep("field", { id: f.id, remote: f.remote, titles: f.titles,
                                     places: draft.where?.places ?? [], municipality_codes: draft.where?.municipality_codes ?? [] }));
    } else if (id === "cv" && !hand.length && (draft.cv?.jobs ?? []).length) {
      const cv = { ...draft.cv,
                   jobs: (draft.cv!.jobs ?? []).filter((j: any) => !j.hidden),
                   education: (draft.cv!.education ?? []).filter((e: any) => !e.hidden) };
      const me = draft.background ?? {};
      take(await saveStep("cv", cv));
      if (me.name) take(await saveStep("background", me));
    } else if (id === "letter" && liked.length) {
      take(await api<SetupState>("/api/setup/voice", { method: "POST", body: JSON.stringify({ name: "letter", text: liked.join("\n\n") }) }));
    }
  }

  async function next() {
    busy = true;
    problem = "";
    try {
      if (last) {
        await finishWelcome();
        await api("/api/fetch", { method: "POST", body: "{}" });
        location.href = home;
        return;
      }
      await save();
      show(i + 1);
    } catch (e) {
      problem = (e as Error).message;
    }
    busy = false;
  }

  const skip = $derived((id === "claude" && !claudeReady) || (id === "letter" && !liked.length));
</script>

{#if problem && !s}
  <Notice tone="needs" title="Can't reach jobhunt" role="alert"><p>{problem}</p></Notice>
{:else if !s}
  <p class="small">Getting things ready…</p>
{:else}
  <div class="welcome" bind:this={top}>
    <header>
      <p class="kicker">Getting started · {i + 1} of {order.length}</p>
      <h1 data-intro data-puffie={GREETING[id]}>{NAME(id)}</h1>
      <p class="intro">{INTRO(id)}</p>
      <Progress steps={order.length} at={i} />
    </header>

    <div class="form">
      {#if id === "field"}
        <FieldStep bind:value={draft.field!} bind:where={draft.where!} fields={s.fields} titles={draft.want?.titles ?? []} />
      {:else if id === "claude"}
        <Claude bind:ready={claudeReady} />
      {:else if id === "cv"}
        {#if hand.length}
          <Notice><p>You already wrote {hand.join(" and ")} yourself, so jobhunt keeps yours. Change it any time in Settings.</p></Notice>
        {:else}
          {#if cvDone && !(draft.cv?.jobs ?? []).length}
            <Notice tone="good"><p>jobhunt already has your CV. Add a PDF only if you want to replace it.</p></Notice>
          {/if}
          <Import bind:cv={draft.cv!} bind:background={draft.background!} bind:letter claude={claudeReady} />
        {/if}
      {:else if id === "letter"}
        <Letter bind:value={letter} files={(s.start.find((x) => x.id === "letter")?.files ?? []) as string[]} />
      {:else}
        <div class="summary">
          <!-- NOTE: people who set up by hand have their boards and titles in config.toml, not in the answers -->
          <div><span>Field</span><b>{field?.name ?? (s.hand.config.includes("jobtech") ? "Set by hand in config.toml" : "Not picked")}</b></div>
          <div><span>Jobs</span><b>{draft.want?.titles?.join(", ") || (s.hand.config.includes("filters") ? "Set by hand in config.toml" : "None yet")}</b></div>
          <div><span>Claude</span><b>{claudeReady ? "Connected" : "Not connected: copy-paste mode"}</b></div>
          <div><span>CV</span><b>{cvDone ? "Ready" : "Not added yet"}</b></div>
        </div>
      {/if}
    </div>

    {#if problem}<Notice tone="needs" role="alert"><p>{problem}</p></Notice>{/if}
    <div class="actions">
      {#if i > 0}<Button onclick={() => show(Math.max(0, i - 1))} disabled={busy}>Back</Button>{/if}
      <Button variant="primary" onclick={next} disabled={!ready} {busy}
              puffie={last ? "I'll save everything and look for your first jobs." : undefined}>
        {last ? "Find my first jobs" : skip ? "Skip for now" : "Continue"}
      </Button>
    </div>
  </div>
{/if}

<style>
  .welcome { width: 100%; max-width: 760px; margin: 0 auto; display: flex; flex-direction: column; gap: 24px; padding-bottom: 8px; }
  header { display: flex; flex-direction: column; gap: 6px; }
  .kicker { font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); }
  h1 { font-size: 28px; }
  .intro { color: var(--ink-soft); margin-bottom: 10px; }
  .form { display: flex; flex-direction: column; gap: 16px; }
  .actions { display: flex; justify-content: flex-end; gap: 8px; }
  .summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
  .summary div { display: flex; flex-direction: column; gap: 2px; background: var(--field); border-radius: 12px; padding: 12px 14px; }
  .summary span { font-size: var(--text-sm); font-weight: 700; color: var(--ink-soft); }
</style>
