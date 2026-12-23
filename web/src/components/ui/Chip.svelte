<script lang="ts">
  // A small rounded label. With onclick it's a button; with pressed it toggles; with href it's a link.
  // tone: plain, white (on a tinted box), gap (amber: missing), good (mint).
  import type { Snippet } from "svelte";

  let { tone = "plain", onclick, pressed, removable = false, href, target, rel, title, puffie, children }: {
    tone?: "plain" | "white" | "gap" | "good";
    onclick?: (e: MouseEvent) => void;
    pressed?: boolean;
    removable?: boolean;
    href?: string;
    target?: string;
    rel?: string;
    title?: string;
    puffie?: string;
    children: Snippet;
  } = $props();
</script>

{#if href}
  <a class="chip {tone}" {href} {target} {rel} {title} data-puffie={puffie}>{@render children()}</a>
{:else if onclick}
  <button type="button" class="chip {tone}" class:on={pressed} aria-pressed={pressed} {onclick} {title} data-puffie={puffie}>
    {@render children()}{#if removable}<span class="x" aria-hidden="true">×</span>{/if}
  </button>
{:else}
  <span class="chip {tone}" {title}>{@render children()}</span>
{/if}

<style>
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 0;
    border-radius: var(--r-pill);
    padding: 6px 12px;
    font: inherit;
    font-size: var(--text-sm);
    font-weight: 600;
    line-height: 1.2;
    text-decoration: none;
    color: var(--ink);
    background: var(--mist);
  }
  button.chip, a.chip { cursor: pointer; min-height: 32px; transition: background-color 0.15s; }
  button.chip:hover, a.chip:hover { background: var(--mist-strong); color: var(--ink); }
  .white { background: var(--panel); }
  .gap { background: var(--needs); color: var(--needs-ink); }
  .good, .chip.on { background: var(--good); color: var(--good-ink); }
  button.chip.on:hover { background: var(--good); filter: brightness(0.97); }
  .x { color: var(--ink-soft); font-size: 15px; line-height: 1; }
</style>
