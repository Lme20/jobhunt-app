// Puffie, the pixel cloud: one body, six faces, one per engine mood.
export type Mood = "idle" | "searching" | "thinking" | "done" | "needs-you" | "error";

export const W = 24; // canvas, in pixels: room around the body for extras (sparkles, "!", wind)
export const H = 16;
const OX = 4; // where the body sits on the canvas
const OY = 3;

const BODY = [
  "......WWW.......",
  "....WWWWWW.WW...",
  "...WWWWWWWWWWW..",
  "..WWWWWWWWWWWWW.",
  ".WWWWWWWWWWWWWWW",
  "WWWWWWWWWWWWWWWW",
  "WWWWWWWWWWWWWWWW",
  "WWWWWWWWWWWWWWWW",
  "WWWWWWWWWWWWWWWW",
  ".SSSSSSSSSSSSSS.",
  "..SSSSSSSSSSSS..",
  "....k......k....",
  "...kk.....kk....",
];

const INK = "#1F4A63";
const BLUSH = "#F6B8C8";
const SKY = "#A8D4EE";

type Point = [row: number, col: number];
type Face = {
  eyes: Point[];
  mouth: Point[];
  extra: Point[]; // NOTE: sparkles, "!", thought cloud, wind or rain, in one colour
  extraColor: string;
  body?: Record<string, string>;
  blush?: boolean;
};

const FACES: Record<Mood, Face> = {
  idle: { eyes: [[5, 4], [6, 4], [5, 10], [6, 10]], mouth: [[8, 7], [8, 8]], extra: [], extraColor: SKY },
  searching: {
    eyes: [[5, 5], [6, 5], [5, 11], [6, 11]], mouth: [[8, 8], [8, 9]],
    extra: [[4, -2], [6, -3], [6, -2], [8, -2]], extraColor: SKY,
  },
  thinking: {
    eyes: [[4, 5], [4, 11]], mouth: [[8, 7], [8, 8]],
    extra: [[0, 15], [-2, 16], [-2, 17], [-3, 16], [-3, 17]], extraColor: SKY,
  },
  done: {
    eyes: [[6, 3], [5, 4], [6, 5], [6, 9], [5, 10], [6, 11]], mouth: [[7, 7], [7, 8], [8, 7], [8, 8]],
    extra: [[-3, 1], [-2, 0], [-2, 1], [-2, 2], [-1, 1]], extraColor: "#3FBF8F",
  },
  "needs-you": {
    eyes: [[5, 4], [5, 5], [6, 4], [6, 5], [5, 10], [5, 11], [6, 10], [6, 11]], mouth: [[8, 7]],
    extra: [[-3, 16], [-2, 16], [-1, 16], [1, 16]], extraColor: "#F2A93B",
  },
  error: {
    eyes: [[6, 3], [6, 4], [6, 10], [6, 11]], mouth: [[8, 6], [7, 7], [7, 8], [8, 9]],
    extra: [[11, 7], [12, 8], [11, 9]], extraColor: "#7FB6DA", body: { W: "#DCE4EA", S: "#B7C3CC" }, blush: false,
  },
};

export type Px = { x: number; y: number; color: string };
/** Puffie in parts, so each can move on its own: eyes blink, feet kick, extras twinkle. */
export type Sprite = { body: Px[]; eyes: Px[]; feet: Px[]; extra: Px[] };

const filled = (r: number, c: number) => r >= 0 && r < BODY.length && c >= 0 && c < 16 && BODY[r][c] !== ".";
const at = (points: Point[], color: string): Px[] => points.map(([r, c]) => ({ x: c + OX, y: r + OY, color }));

export function sprite(mood: Mood): Sprite {
  const face = FACES[mood] ?? FACES.idle;
  const colors: Record<string, string> = { W: "#FFFFFF", S: SKY, k: INK, ...face.body };
  const body: Px[] = [];
  const feet: Px[] = [];
  for (let r = -1; r <= BODY.length; r++) {
    for (let c = -1; c <= 16; c++) {
      if (filled(r, c)) (BODY[r][c] === "k" ? feet : body).push({ x: c + OX, y: r + OY, color: colors[BODY[r][c]] });
      // NOTE: outline = empty pixel next to the body; feet are already ink
      else if ([[0, 1], [1, 0], [0, -1], [-1, 0]].some(([a, b]) => filled(r + a, c + b) && BODY[r + a][c + b] !== "k"))
        body.push({ x: c + OX, y: r + OY, color: INK });
    }
  }
  const blush = face.blush === false ? [] : at([[7, 2], [7, 3], [7, 12], [7, 13]], BLUSH);
  return { body: [...body, ...blush, ...at(face.mouth, INK)], eyes: at(face.eyes, INK), feet, extra: at(face.extra, face.extraColor) };
}

/** Every pixel to draw for a mood, as [x, y, color] on the W x H canvas. */
export function pixels(mood: Mood): [number, number, string][] {
  const s = sprite(mood);
  return [...s.body, ...s.eyes, ...s.feet, ...s.extra].map((p) => [p.x, p.y, p.color]);
}

/** What Puffie says when the engine sent nothing more specific. */
export const DEFAULT_SAY: Record<Mood, string> = {
  idle: "Ready when you are",
  searching: "Looking for jobs",
  thinking: "Working on it",
  done: "Done",
  "needs-you": "Your turn: have a look",
  error: "Something went wrong",
};
