<script lang="ts">
  // Getting started: sign in to Claude through Claude Code, on the user's subscription. No key, no terminal:
  // the engine starts the sign-in, claude.ai opens in the browser, and this page checks until it's done.
  import { onDestroy, onMount } from "svelte";
  import { api } from "../../lib/engine";
  import { claudeLogin, claudeStatus, type ClaudeStatus } from "../../lib/setup";
  import Button from "../../components/ui/Button.svelte";
  import Notice from "../../components/ui/Notice.svelte";

  let { ready = $bindable(false) }: { ready?: boolean } = $props();
  let st = $state<ClaudeStatus | null>(null);
  let waiting = $state(false);
  let installing = $state(false);
  let problem = $state("");
  let timer: ReturnType<typeof setInterval> | undefined;

  async function check() {
    try {
      st = await claudeStatus();
      ready = st.ready;
      if (st.ready || (installing && st.installed)) stop();
    } catch (e) {
      problem = (e as Error).message;
      stop();
    }
  }

  function stop() {
    clearInterval(timer);
    timer = undefined;
    waiting = false;
    installing = false;
  }

  // NOTE: the engine runs `./jh install-claude` as a task (Puffie and the activity log follow it);
  // this only checks until Claude Code shows up, then the sign-in below takes over
  async function install() {
    problem = "";
    try {
      await api("/api/claude/install", { method: "POST", body: "{}" });
      installing = true;
      clearInterval(timer);
      timer = setInterval(check, 3000);
      setTimeout(() => installing && (stop(), (problem = "The install didn't finish. The activity log says why. Press Install Claude Code to try again.")), 10 * 60_000);
    } catch (e) {
      problem = (e as Error).message;
    }
  }

  async function connect() {
    problem = "";
    try {
      await claudeLogin();
      waiting = true;
      clearInterval(timer);
      timer = setInterval(check, 3000); // NOTE: the sign-in happens in the browser; notice when it's done
      setTimeout(() => waiting && (stop(), (problem = "The sign-in didn't finish. Press Connect Claude to try again.")), 5 * 60_000);
    } catch (e) {
      problem = (e as Error).message;
    }
  }

  onMount(check);
  onDestroy(stop);
</script>

{#if !st}
  <p class="small">Checking…</p>
{:else if st.ready}
  <Notice tone="good"><p><b>Connected{st.account ? ` as ${st.account}` : st.how === "API" ? " with an API key" : ""}.</b> You're ready for the next step.</p></Notice>
{:else if !st.installed}
  <div class="box">
    <Notice tone="needs" title="Claude Code isn't on this computer yet">
      <p>jobhunt talks to Claude through Claude Code. Press the button to install it. It takes a minute or two, and you don't need a password.</p>
    </Notice>
    <Button variant="primary" onclick={install} busy={installing}>{installing ? "Installing Claude Code…" : "Install Claude Code"}</Button>
  </div>
{:else}
  <div class="box">
    <ol>
      <li>Press the button. Claude's sign-in page opens in your browser.</li>
      <li>Sign in with your Claude account and allow access.</li>
      <li>Come back here. This page notices by itself.</li>
    </ol>
    <Button variant="primary" onclick={connect} busy={waiting}>{waiting ? "Waiting for you to sign in…" : "Connect Claude"}</Button>
  </div>
{/if}
{#if problem}<Notice tone="needs" role="alert"><p>{problem}</p></Notice>{/if}
{#if st && !st.ready}
  <p class="small">No Claude account? Press Continue to skip for now: jobhunt still finds jobs, and you paste its prompts into Claude yourself.</p>
{/if}

<style>
  .box { display: flex; flex-direction: column; align-items: flex-start; gap: 12px; background: var(--field); border-radius: 12px; padding: 18px; }
  ol { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 4px; }
</style>
