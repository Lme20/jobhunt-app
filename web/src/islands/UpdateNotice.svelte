<script lang="ts">
  // A slim line under the header when a newer jobhunt is out. Closing it hides it until the next version.
  // NOTE: only the app's engine checks (serve.watch_updates), so the demo and `./jh serve` never show it
  import { update } from "../lib/engine";

  let closed = $state(typeof localStorage !== "undefined" ? localStorage.getItem("jh-update-closed") : null);
  const shown = $derived($update && $update.version !== closed ? $update : null);

  function close() {
    if (!$update) return;
    localStorage.setItem("jh-update-closed", $update.version);
    closed = $update.version;
  }
</script>

{#if shown}
  <div class="update" role="status" data-puffie="A new jobhunt. Replacing the app keeps all your jobs and answers.">
    <p>
      <strong>jobhunt {shown.version} is out.</strong>
      <a href={shown.url} target="_blank" rel="noopener">Download it</a>, then replace the app in Applications. Your jobs and answers stay.
    </p>
    <button type="button" class="x" aria-label="Hide until the next version" onclick={close}>×</button>
  </div>
{/if}

<style>
  .update {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 0 0 12px;
    padding: 8px 8px 8px 14px;
    font-size: var(--text-sm);
    background: var(--mist);
    border: 1.5px solid var(--mist-strong);
    border-radius: var(--r-field);
  }
  p { flex: 1; margin: 0; }
  a { font-weight: 700; }
  .x {
    width: 28px; height: 28px; flex: none;
    font-size: 18px; line-height: 1; color: var(--ink-soft);
    background: transparent; border: 0; border-radius: 8px; cursor: pointer;
  }
  .x:hover { background: var(--mist-strong); }
</style>
