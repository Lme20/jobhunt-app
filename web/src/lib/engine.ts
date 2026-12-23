// Client for the local engine (`./jh serve`).
// NOTE: served by the engine, `npm run dev` or Pages; the last two call http://127.0.0.1:<port>.
import { atom } from "nanostores";
import { DEMO_ACTIONS, demoGet } from "./demo";
import type { Mood } from "./puffie";

export const puffie = atom<{ mood: Mood; say: string }>({ mood: "idle", say: "" });
export const connected = atom(false);
export const changed = atom(0); // bumped when a task ends; the board reloads
export const log = atom<string[]>([]);
// A newer app on jobhunt-app's Releases, once the engine has found one (serve.check_update)
export const update = atom<{ version: string; url: string } | null>(null);
// The task the engine is running now, with its label ("Writing your CV and letter"); null when idle
export const task = atom<{ kind: string; say: string } | null>(null);

// NOTE: islands are client:only, but `astro build` may still load this module
const browser = typeof window !== "undefined";

// NOTE: the link opens #t=<token>&engine=<port>; keep both, then tidy the URL
// NOTE: localStorage, not per tab: the key lasts across restarts (state/engine-key), so bookmarks work
if (browser) {
  const hash = new URLSearchParams(location.hash.slice(1));
  for (const [key, name] of [["t", "jh-token"], ["engine", "jh-engine"]] as const) {
    const value = hash.get(key);
    if (value) localStorage.setItem(name, value);
  }
  if (hash.has("t")) history.replaceState(null, "", location.pathname + location.search);
  // NOTE: a new link in the same tab only changes the hash; reload to pick up the new key
  window.addEventListener("hashchange", () => {
    if (new URLSearchParams(location.hash.slice(1)).has("t")) location.reload();
  });
}

const token = () => (browser ? localStorage.getItem("jh-token") ?? "" : "");
const port = (browser && localStorage.getItem("jh-engine")) || "8737";
const local = browser && (location.hostname === "127.0.0.1" || location.hostname === "localhost");
export const base = local && location.port === port ? "" : `http://127.0.0.1:${port}`;

export const hasToken = () => token() !== "";

// NOTE: set only when building the public site (publish_site.sh): the latest Mac release
export const DownloadUrl: string = import.meta.env.PUBLIC_JH_DOWNLOAD ?? "";
const GetPage = `${import.meta.env.BASE_URL.replace(/\/?$/, "/")}get/`;

/** A visitor on the public site without the app: they get the download page, never the demo. */
export const needsDownload = () => browser && DownloadUrl !== "" && !hasToken();
if (needsDownload() && location.pathname !== GetPage) location.replace(GetPage);

// NOTE: no key means no engine to talk to: show sample data instead of a wall (`npm run dev:ui` only)
export const demo = browser && !hasToken() && DownloadUrl === "";

async function demoApi<T>(path: string, init: RequestInit): Promise<T> {
  await new Promise((r) => setTimeout(r, 200)); // NOTE: feels like a real answer
  if ((init.method ?? "GET") === "GET") {
    const data = demoGet(path);
    if (data === null) throw new Error("That isn't part of the demo");
    return data as T;
  }
  const kind = Object.keys(DEMO_ACTIONS).find((k) => path.includes(k));
  const [mood, say] = kind ? DEMO_ACTIONS[kind] : ["done", "Saved. In the demo, nothing is kept."];
  puffie.set({ mood: mood as Mood, say });
  if (kind) task.set({ kind, say: "Working on it (demo)" });
  if (kind) setTimeout(() => {
    task.set(null);
    puffie.set({ mood: "done", say: "That's the demo. Get jobhunt to try it with your own CV." });
  }, 2500);
  return (path.includes("/api/setup") ? demoGet("/api/setup") : {}) as T;
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  if (demo) return demoApi<T>(path, init);
  let r: Response;
  try {
    r = await fetch(base + path, {
      ...init,
      headers: { Authorization: `Bearer ${token()}`, "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    connected.set(false);
    throw new Error("Can't reach jobhunt. Is it running? Look for Puffie in your menu bar");
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error ?? `The engine answered ${r.status}`);
  return data as T;
}

// NOTE: new-tab links can't send headers, so the token rides in the query
// TODO: short-lived file tokens, so the session key stays out of browser history
export const fileHref = (url: string) => `${base}${url}?t=${encodeURIComponent(token())}`;

let source: EventSource | null = null;

export function listen() {
  if (needsDownload()) {
    puffie.set({ mood: "idle", say: "Hi, I'm Puffie! Get jobhunt and I'll look for jobs that fit you." });
    return;
  }
  if (demo) {
    connected.set(true);
    puffie.set({ mood: "idle", say: "This is a demo with a made-up CV. Nothing you do here is saved." });
    return;
  }
  if (source) return;
  source = new EventSource(`${base}/api/events?t=${encodeURIComponent(token())}`);
  source.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.type === "hello") { connected.set(true); update.set(ev.update ?? null); }
    if (ev.type === "update") update.set({ version: ev.version, url: ev.url });
    if (ev.mood) puffie.set({ mood: ev.mood, say: ev.say ?? "" });
    if (ev.type === "log") log.set([...log.get().slice(-300), ev.line]);
    if (ev.type === "task") {
      // NOTE: queued events carry no label; they only show when nothing else runs
      if (ev.state === "running") task.set({ kind: ev.kind, say: ev.say ?? "Working on it" });
      else if (ev.state === "queued") { if (!task.get()) task.set({ kind: ev.kind, say: "Starting…" }); }
      else task.set(null);
    }
    if (ev.type === "changed") changed.set(changed.get() + 1);
  };
  source.onerror = () => {
    // NOTE: EventSource retries by itself; the next "hello" restores the state
    connected.set(false);
    task.set(null); // NOTE: a lost engine runs nothing we can follow
    puffie.set({ mood: "error", say: "Can't reach jobhunt. Is it running?" });
  };
}
