<script lang="ts">
  // The one button. primary: the main action on a screen. quiet: the rest. plain: on a tinted box. link: small text.
  // With href it's a link that looks like a button. `puffie` is what Puffie says when you use it.
  import type { Snippet } from "svelte";
  import type { HTMLButtonAttributes } from "svelte/elements";

  type Props = HTMLButtonAttributes & {
    variant?: "primary" | "quiet" | "plain" | "link";
    size?: "md" | "sm";
    href?: string;
    target?: string;
    rel?: string;
    puffie?: string;
    busy?: boolean;
    children: Snippet;
  };
  let { variant = "quiet", size = "md", href, target, rel, puffie, busy = false, children, class: cls = "",
        disabled, ...rest }: Props = $props();
</script>

{#if href}
  <a {href} {target} {rel} class="btn {variant} {size} {cls}" data-puffie={puffie}>{@render children()}</a>
{:else}
  <!-- NOTE: busy = a task this button started is running; it can't be pressed again meanwhile -->
  <button type="button" class="btn {variant} {size} {cls}" class:busy data-puffie={puffie}
          disabled={disabled || busy} aria-busy={busy || undefined} {...rest}>
    {#if busy}<span class="spin" aria-hidden="true"></span>{/if}{@render children()}
  </button>
{/if}

<style>
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    min-height: 36px;
    padding: 0 14px;
    border: 0;
    border-radius: var(--r-btn);
    font: inherit;
    font-size: var(--text);
    font-weight: 700;
    line-height: 1.2;
    text-decoration: none;
    color: var(--ink);
    background: var(--mist);
    cursor: pointer;
    transition: background-color 0.15s, transform 0.1s;
  }
  .btn:hover { background: var(--mist-strong); color: var(--ink); }
  .btn:active { transform: scale(0.97); }
  .btn:disabled { opacity: 0.5; cursor: default; transform: none; }
  .btn.busy:disabled { opacity: 0.85; cursor: progress; }
  .spin {
    width: 14px;
    height: 14px;
    border-radius: 50%;
    border: 2px solid currentColor;
    border-right-color: transparent;
    animation: spin 0.8s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  .primary { background: var(--ink); color: #fff; }
  .primary:hover { background: var(--ink-hover); color: #fff; }
  .plain { background: var(--panel); }
  .plain:hover { background: var(--mist); }
  .link {
    min-height: 28px;
    padding: 0 2px;
    background: transparent;
    color: var(--ink-soft);
    font-size: var(--text-sm);
    font-weight: 600;
    text-decoration: underline;
  }
  .link:hover { background: transparent; color: var(--ink); }

  .sm { min-height: 28px; padding: 0 10px; font-size: var(--text-sm); }
  .sm .spin { width: 12px; height: 12px; }

  @media (prefers-reduced-motion: reduce) {
    .btn:active { transform: none; }
    .spin { animation-duration: 2.4s; }
  }
</style>
