<script lang="ts">
  // How far through a set of steps you are: one bar per step.
  let { steps, at }: { steps: number; at: number } = $props();
</script>

<div class="progress" role="progressbar" aria-valuemin={1} aria-valuemax={steps} aria-valuenow={at + 1}
     aria-label="Step {at + 1} of {steps}">
  {#each Array(steps) as _, n}<span class:on={n <= at}></span>{/each}
</div>

<style>
  .progress { display: flex; gap: 6px; }
  span { flex: 1; height: 6px; border-radius: var(--r-pill); background: var(--mist); transition: background-color 0.3s; }
  span.on { background: var(--blue-strong); }
</style>
