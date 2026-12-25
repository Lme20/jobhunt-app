// Getting started and Settings, from the engine (onboard.py): each section's check, your answers,
// what you wrote by hand, and the app's own status.
import { api } from "./engine";

export type StepId = "cv" | "background" | "want" | "where" | "voice" | "sources" | "schedule";
// NOTE: Getting started's own steps; Settings shows StepId's
export type StartId = "field" | "claude" | "cv" | "letter";
export type FieldOption = { id: string; name: string; titles: string[]; platsbanken: string | null; remote: string[] };
export type ClaudeStatus = { ready: boolean; how: string | null; account: string | null; installed: boolean };
export type Step = { id: StepId; done: boolean; [key: string]: unknown };
export type StartStep = { id: StartId; done: boolean; [key: string]: unknown };
export type Answers = Partial<Record<StepId | "field", Record<string, any>>> & { done_at?: string };
export type AppStatus = { pdf: string | null; pdf_check: boolean; claude: string };
export type SetupState = {
  steps: Step[];
  welcome: StartId[];
  start: StartStep[];
  fields: FieldOption[];
  welcomed: boolean;
  answers: Answers;
  app: AppStatus;
  hand: { config: string[]; profile: string[]; bank: string[] };
  kept?: string[];
  saved?: string;
};

export const STEP_NAMES: Record<StepId, string> = {
  cv: "Your CV",
  background: "About you",
  want: "Your career",
  where: "Where",
  voice: "Your writing",
  sources: "Job boards",
  schedule: "When to look",
};

export const STEP_INTRO: Record<StepId, string> = {
  cv: "What you've done, in your own words. jobhunt picks from it for each application; it never writes new lines.",
  background: "What goes on top of your CV and letters, and what Claude may say about you.",
  want: "The kinds of jobs to look for.",
  where: "Where you'd like to work.",
  voice: "A bit of your own writing, so letters sound like you. You can skip this.",
  sources: "Where jobhunt looks. Every board here has jobs in all fields.",
  schedule: "When jobhunt looks for new jobs by itself. Every 2 days, unless you change it.",
};

// NOTE: Getting started's headings and lines, as worded in the approved mockup
export const START_NAMES: Record<StartId, string> = {
  field: "Getting started",
  claude: "Connect your Claude account",
  cv: "Your CV and a letter you've sent",
  letter: "Sentences that sound like you",
};

export const START_INTRO: Record<StartId, string> = {
  field: "Decide which job boards jobhunt reads. You can change it later in Settings.",
  claude: "jobhunt uses Claude to read your files and write each application. It runs on your Claude subscription: no API key, no terminal.",
  cv: "jobhunt splits them into pieces it can pick from for each job. Every line stays word for word as you wrote it.",
  letter: "From the letter you added. jobhunt copies their tone in new letters, never the sentences themselves. Tick the ones you like.",
};

// NOTE: what each section writes; when you wrote it by hand, setup leaves it be
export const WRITES: Partial<Record<StepId, { config?: string[]; profile?: string[]; bank?: string[] }>> = {
  cv: { bank: ["summaries", "job", "education", "personal"] },
  background: { config: ["me"], profile: ["about me", "skills"] },
  want: { config: ["filters"], profile: ["what i'm looking for", "not a fit"] },
  where: { config: ["jobtech"] },
  sources: { config: ["sources"] },
  schedule: { config: ["schedule"] },
};

const FILES = { config: "config.toml", profile: "profile.md", bank: "bank.toml" } as const;

/** "[filters] in config.toml" and the like, for what this section would write but you wrote by hand. */
export function handWritten(s: SetupState, id: StepId): string[] {
  const w = WRITES[id] ?? {};
  return (Object.keys(FILES) as (keyof typeof FILES)[]).flatMap((f) =>
    (w[f] ?? []).filter((x) => s.hand[f].includes(x)).map((x) => `"${x}" in ${FILES[f]}`));
}

export const loadSetup = () => api<SetupState>("/api/setup");
export const saveStep = (id: StepId, value: object) =>
  api<SetupState>(`/api/setup/${id}`, { method: "POST", body: JSON.stringify(value) });
export const finishWelcome = () => api<SetupState>("/api/setup/finish", { method: "POST", body: "{}" });

/** A short id that stays with a CV entry, so tailored files still rebuild after you edit it. */
export const newId = (prefix: string) =>
  `${prefix.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 16) || "x"}-${crypto.randomUUID().slice(0, 6)}`;

/** An editable copy of the answers: typing changes nothing until you save. */
export function draftFrom(answers: Answers): Answers {
  const d = JSON.parse(JSON.stringify(answers));
  for (const k of ["field", "cv", "background", "want", "where", "sources", "schedule"]) d[k] ??= {}; // NOTE: sections bind to these
  // NOTE: places lived under "want" before 2026-12-07
  if (!d.where.places && d.want.places) Object.assign(d.where, { places: d.want.places, municipality_codes: d.want.municipality_codes ?? [] });
  return d;
}

/** Everything this section writes is hand-written, so its form would change nothing. */
export function allHand(s: SetupState, id: StepId): boolean {
  const w = WRITES[id] ?? {};
  const all = (Object.keys(FILES) as (keyof typeof FILES)[]).flatMap((f) => w[f] ?? []);
  return all.length > 0 && handWritten(s, id).length === all.length;
}

// ---------- Getting started's own steps ----------

export type CvImport = { cv: Record<string, any>; background: Record<string, string>; dropped: number };
export type LetterImport = { text: string; sentences: string[] };

/** The file as base64, for the engine's JSON API. */
async function base64(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

/** Read a PDF on this computer. Nothing is saved until you continue. */
export const importPdf = async <T>(kind: "cv" | "letter", file: File) =>
  api<T>("/api/setup/import", { method: "POST", body: JSON.stringify({ kind, data: await base64(file) }) });
export const claudeStatus = () => api<ClaudeStatus>("/api/claude/status");
export const claudeLogin = () => api<{ started: boolean }>("/api/claude/login", { method: "POST", body: "{}" });
