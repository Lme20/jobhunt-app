<script lang="ts">
  // A tinted box with a message. info: blue. good: mint. needs: amber, something for you to do.
  import type { Snippet } from "svelte";

  let { tone = "info", title = "", role, children }:
    { tone?: "info" | "good" | "needs"; title?: string; role?: "status" | "alert"; children: Snippet } = $props();
</script>

<div class="notice {tone}" {role}>
  {#if title}<p class="title">{title}</p>{/if}
  {@render children()}
</div>

<style>
  .notice { border-radius: var(--r-row); padding: 12px 16px; font-size: var(--text); display: flex; flex-direction: column; gap: 6px; }
  .title { font-weight: 800; font-size: var(--text-md); }
  .info { background: var(--mist); color: var(--ink); }
  .good { background: var(--good); color: var(--good-ink); }
  .needs { background: var(--needs); color: var(--needs-ink); }
</style>
