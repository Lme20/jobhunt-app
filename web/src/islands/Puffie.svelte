<script lang="ts">
  // Puffie's picture. The eyes blink, the feet kick (unless standing), extras twinkle.
  import { sprite, W, H, type Mood } from "../lib/puffie";

  let { mood = "idle", scale = 4, standing = false }: { mood?: Mood; scale?: number; standing?: boolean } = $props();
  const s = $derived(sprite(mood));
</script>

<svg class="puffie" class:standing width={W * scale} height={H * scale} viewBox="0 0 {W} {H}" role="img"
     aria-label="Puffie, {mood.replace('-', ' ')}">
  <g>{#each s.body as p}<rect x={p.x} y={p.y} width="1" height="1" fill={p.color} />{/each}</g>
  <g class="eyes">{#each s.eyes as p}<rect x={p.x} y={p.y} width="1" height="1" fill={p.color} />{/each}</g>
  <g class="feet">{#each s.feet as p}<rect x={p.x} y={p.y} width="1" height="1" fill={p.color} />{/each}</g>
  <g class="extra">{#each s.extra as p}<rect x={p.x} y={p.y} width="1" height="1" fill={p.color} />{/each}</g>
</svg>

<style>
  .puffie { display: block; overflow: visible; shape-rendering: crispEdges; }
  .eyes { transform-box: fill-box; transform-origin: center; animation: blink 4.6s infinite; }
  .feet { animation: kick 0.8s steps(2) infinite; }
  .standing .feet { animation: none; }
  .extra { animation: twinkle 1s steps(2) infinite; }
  @keyframes blink { 0%, 93%, 100% { transform: scaleY(1); } 96% { transform: scaleY(0.15); } }
  @keyframes kick { 50% { transform: translateY(-1px); } }
  @keyframes twinkle { 50% { opacity: 0.3; } }
  @media (prefers-reduced-motion: reduce) {
    .eyes, .feet, .extra { animation: none; }
  }
</style>
