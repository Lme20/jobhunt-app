<script lang="ts">
  // Something is in progress: a label and a sliding bar. `hint` is an optional second line.
  let { label, hint = "" }: { label: string; hint?: string } = $props();
</script>

<div class="working" role="status" aria-live="polite">
  <div class="text">
    <span class="label">{label}</span>
    {#if hint}<span class="hint">{hint}</span>{/if}
  </div>
  <div class="track" aria-hidden="true"><span></span></div>
</div>

<style>
  .working {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 12px 14px;
    border-radius: var(--r-field);
    background: var(--ok);
  }
  .text { display: flex; flex-direction: column; gap: 2px; }
  .label { font-weight: 700; font-size: var(--text); color: var(--ink); }
  .hint { font-size: var(--text-sm); color: var(--ink-soft); }

  .track {
    position: relative;
    height: 6px;
    border-radius: var(--r-pill);
    background: var(--panel);
    overflow: hidden;
  }
  /* NOTE: no real progress from the engine, so the bar slides instead of filling */
  .track span {
    position: absolute;
    inset: 0 auto 0 0;
    width: 35%;
    border-radius: var(--r-pill);
    background: var(--blue-strong);
    animation: slide 1.4s ease-in-out infinite;
  }
  @keyframes slide {
    0% { transform: translateX(-100%); }
    100% { transform: translateX(290%); }
  }
  @media (prefers-reduced-motion: reduce) {
    .track span { animation: breathe 2s ease-in-out infinite; width: 100%; }
    @keyframes breathe { 50% { opacity: 0.4; } }
  }
</style>
