<script lang="ts">
  // A job's fit, 0 to 10: mint from 7, blue from 5, grey below. With percent, the share of the ad's skills you have.
  let { value, percent = false }: { value: number; percent?: boolean } = $props();
  const tone = $derived(percent ? "quiet" : value >= 7 ? "good" : value >= 5 ? "ok" : "quiet");
</script>

<span class="badge {tone}" class:wide={percent}
      title={percent ? "Share of the skills in the ad that you have" : "Fit, 0 to 10"}>{value}{percent ? "%" : ""}</span>

<style>
  .badge {
    flex: none;
    min-width: 32px;
    height: 32px;
    padding: 0 6px;
    border-radius: 10px;
    display: grid;
    place-items: center;
    font-weight: 800;
    font-size: var(--text-md);
    font-variant-numeric: tabular-nums;
  }
  .wide { font-size: var(--text-sm); }
  .good { background: var(--good); color: var(--good-ink); }
  .ok { background: var(--ok); color: var(--ink); }
  .quiet { background: var(--quiet); color: var(--quiet-ink); }
</style>
