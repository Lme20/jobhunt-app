<script lang="ts">
  // A soft box on the panel, for one thing: a job's details, one job in your CV.
  import type { Snippet } from "svelte";

  let { tone = "soft", children, class: cls = "" }: { tone?: "soft" | "mist"; class?: string; children: Snippet } = $props();
</script>

<section class="card {tone} {cls}">{@render children()}</section>

<style>
  .card { border-radius: var(--r-card); padding: 24px; display: flex; flex-direction: column; gap: 16px; min-width: 0; }
  .soft { background: var(--soft); }
  .mist { background: var(--mist); padding: 16px; gap: 12px; }
</style>
