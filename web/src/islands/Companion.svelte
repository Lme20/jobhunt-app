<script lang="ts">
  // Puffie, floating over the page. It follows what you use, says what it is, shows what the engine
  // is doing, and rests on the grass when nothing happens. It never takes a click.
  // NOTE: a page can tag things: data-puffie="what to say", data-intro (where Puffie goes on arrival),
  // data-spot="done" / data-spot="needs-you" (where it goes when a task ends that way)
  import { onMount } from "svelte";
  import Puffie from "./Puffie.svelte";
  import { listen, puffie } from "../lib/engine";
  import { DEFAULT_SAY, type Mood } from "../lib/puffie";

  const PW = 96; // Puffie's size on screen
  const PH = 64;
  const REST_MS = 9000; // idle this long, and Puffie lands on the grass
  const TOP = 124; // NOTE: keeps the bubble above it on screen
  const BUSY: Mood[] = ["searching", "thinking", "needs-you"];

  let x = $state(-200);
  let y = $state(-200);
  let landed = $state(true);
  let mood = $state<Mood>("idle");
  let say = $state("");
  let bubble = $state("");
  let reduced = $state(false);
  let ready = $state(false); // NOTE: no glide for the first placement
  let restTimer: ReturnType<typeof setTimeout> | undefined;

  function geo() {
    const p = document.querySelector("[data-panel]")?.getBoundingClientRect();
    return { w: innerWidth, h: innerHeight, right: p?.right ?? innerWidth };
  }
  // NOTE: the strip of sky right of the panel; null when there's no room (narrow windows)
  function lane(g = geo()) {
    const room = g.w - g.right;
    return room >= PW + 24 ? g.right + (room - PW) / 2 : null;
  }
  function bubbleFor(px: number, g = geo()) {
    // NOTE: in the sky strip the bubble stays inside it, off the content
    if (px >= g.right) return `left: 50%; transform: translateX(-50%); max-width: ${Math.max(140, g.w - g.right - 20)}px`;
    return `right: -4px; max-width: min(260px, calc(100vw - 32px))`;
  }

  function place(nx: number, ny: number, line: string | null, stand = false) {
    x = nx;
    y = ny;
    landed = stand;
    bubble = bubbleFor(nx);
    if (line !== null) say = line;
    if (!stand) restLater();
  }

  function land(line: string | null) {
    const g = geo();
    // NOTE: feet in the grass: its blades start 72px above the bottom
    place(lane(g) ?? g.w - PW - 16, g.h - PH - 58, line, true);
  }

  /** Float beside an element, at its height, in the sky strip. Without a strip, stay put and talk. */
  function goTo(el: Element, line: string | null) {
    const g = geo();
    const lx = lane(g);
    if (reduced || lx === null) {
      if (line !== null) say = line;
      return;
    }
    const r = el.getBoundingClientRect();
    place(lx, Math.max(TOP, Math.min(r.top + r.height / 2 - PH / 2, g.h - 200)), line);
  }

  function restLater() {
    clearTimeout(restTimer);
    restTimer = setTimeout(() => {
      if (BUSY.includes(mood)) return restLater();
      land("Having a rest on the grass. Click anything and I'll come along.");
    }, REST_MS);
  }

  const hint = (el: Element | null) => el?.getAttribute("data-puffie") ?? null;
  // NOTE: no hint of its own: drop an old line rather than show it next to something else
  const lineFor = (el: Element | null) => hint(el) ?? (BUSY.includes(mood) ? null : "");

  function onClick(e: MouseEvent) {
    const t = (e.target as Element).closest?.("[data-panel] :is(button, a, input, textarea, select, summary, [data-puffie])");
    if (!t) return;
    const tagged = t.closest("[data-puffie]");
    goTo(tagged ?? t, lineFor(tagged));
  }

  function onFocus(e: FocusEvent) {
    const t = e.target as Element;
    if (!t.closest?.("[data-panel]")) return;
    const field = t.matches("input, textarea, select");
    if (!field && !t.matches(":focus-visible")) return; // NOTE: mouse clicks are handled by onClick
    const tagged = t.closest("[data-puffie]");
    goTo(field ? t : tagged ?? t, lineFor(tagged));
  }

  // NOTE: islands load their data first, so look for the page's intro a few times
  function arrive(first = false, tries = 10) {
    const intro = document.querySelector("[data-intro]");
    const engineLine = puffie.get().say;
    if (intro) goTo(intro, first && engineLine ? engineLine : hint(intro));
    else if (tries > 0) setTimeout(() => arrive(first, tries - 1), 200);
  }

  onMount(() => {
    listen();
    const mq = matchMedia("(prefers-reduced-motion: reduce)");
    reduced = mq.matches;
    land("");
    requestAnimationFrame(() => (ready = true));
    // NOTE: pages render after this island; give them a moment
    const hello = setTimeout(() => arrive(true), 700);

    const onMotion = () => {
      reduced = mq.matches;
      if (reduced) land(null);
    };
    const onResize = () => {
      if (landed || lane() === null) land(null);
      else bubble = bubbleFor(x);
    };
    const onPage = () => setTimeout(() => arrive(), 50);

    const stop = puffie.subscribe(({ mood: m, say: s }) => {
      const line = s || (m === "idle" ? "" : DEFAULT_SAY[m]);
      mood = m;
      if (m === "searching") {
        const lx = lane();
        if (lx !== null && !reduced) place(lx, TOP + 10, line);
        else if (line) say = line;
      } else if (m === "done" || m === "needs-you") {
        const spot = document.querySelector(`[data-spot="${m}"]`);
        if (spot) goTo(spot, line);
        else say = line;
      } else if (m === "error") {
        land(line);
      } else if (line) {
        say = line;
      }
    });

    document.addEventListener("click", onClick, true);
    document.addEventListener("focusin", onFocus);
    document.addEventListener("astro:page-load", onPage);
    addEventListener("resize", onResize);
    mq.addEventListener("change", onMotion);
    return () => {
      stop();
      clearTimeout(hello);
      clearTimeout(restTimer);
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("focusin", onFocus);
      document.removeEventListener("astro:page-load", onPage);
      removeEventListener("resize", onResize);
      mq.removeEventListener("change", onMotion);
    };
  });

  const motion = $derived(reduced || landed ? "" : mood === "searching" ? "loop" : "float");
</script>

<div class="companion" class:ready class:landed class:reduced style="left: {Math.round(x)}px; top: {Math.round(y)}px">
  <div class={motion}>
    <div class={reduced ? "" : `mood-${mood}`}>
      <Puffie {mood} scale={4} standing={landed} />
    </div>
  </div>
  <!-- NOTE: always in the page, so screen readers hear each new line -->
  <div class="bubble" class:empty={!say} style={bubble} role="status" aria-live="polite">{say}</div>
</div>

<style>
  .companion {
    position: fixed;
    z-index: 30;
    width: 96px;
    height: 64px;
    pointer-events: none;
  }
  .companion.ready { transition: left 0.9s var(--spring), top 0.9s var(--spring); }
  .companion.ready.landed { transition: left 1.6s ease-in-out, top 1.6s cubic-bezier(0.55, 0, 0.75, 1); }
  .companion.reduced { transition: none; }

  .bubble {
    position: absolute;
    bottom: 74px;
    width: max-content;
    background: var(--panel);
    color: var(--ink);
    border: 2px solid var(--ink);
    border-radius: 12px;
    box-shadow: var(--shadow-bubble);
    padding: 8px 12px;
    font-size: var(--text);
    font-weight: 600;
    line-height: 1.35;
    transition: opacity 0.2s;
  }
  .bubble.empty { opacity: 0; }

  .float { animation: bob 3.2s steps(6) infinite; }
  .loop { animation: loop 1.8s linear infinite; }
  .mood-done { animation: hop 0.5s ease-out 2; }
  .mood-needs-you { animation: wave 0.45s steps(2) 6; transform-origin: 50% 90%; }
  @keyframes bob { 50% { transform: translateY(-6px); } }
  @keyframes loop {
    0%, 100% { transform: translate(0, 0); }
    25% { transform: translate(26px, -16px); }
    50% { transform: translate(0, -32px); }
    75% { transform: translate(-26px, -16px); }
  }
  @keyframes hop { 0%, 100% { transform: translateY(0); } 40% { transform: translateY(-16px); } }
  @keyframes wave { 50% { transform: rotate(-8deg); } }
  @media (prefers-reduced-motion: reduce) {
    .float, .loop, .mood-done, .mood-needs-you { animation: none; }
  }
</style>
