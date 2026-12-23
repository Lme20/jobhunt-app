// `npm run dev`: the engine and the Astro dev server together, then the link with the key.
// NOTE: `npm run dev:ui` is Astro alone, which shows the demo with sample data.
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../..", import.meta.url));
const python = process.env.PYTHON ?? (process.platform === "win32" ? "python" : "python3");
const opener = { darwin: ["open"], win32: ["cmd", "/c", "start", ""] }[process.platform] ?? ["xdg-open"];
const kids = [];

function engine(port) {
  return new Promise((resolve, reject) => {
    const p = spawn(python, ["jh", "serve", "--dev", "--no-open"], { cwd: root, env: { ...process.env, JH_PORT: String(port) } });
    let out = "";
    const read = (chunk) => {
      out += chunk;
      process.stdout.write(`[engine] ${chunk}`);
      const m = out.match(/running at (\S+)/);
      if (m) resolve({ proc: p, url: m[1] });
    };
    p.stdout.on("data", read);
    p.stderr.on("data", read);
    // NOTE: your own jobhunt may already hold 8737; the dev engine takes the next free port
    p.on("exit", () => reject(new Error(/is taken/.test(out) ? "taken" : out.trim() || "the engine stopped")));
  });
}

let started;
for (let port = Number(process.env.JH_PORT ?? 8737); port < 8747 && !started; port++) {
  try {
    started = await engine(port);
  } catch (e) {
    if (e.message !== "taken") { console.error(`[engine] ${e.message}`); process.exit(1); }
  }
}
if (!started) { console.error("[engine] No free port between 8737 and 8746"); process.exit(1); }
kids.push(started.proc);

// NOTE: the engine allows http://localhost:4321 only, so Astro must not move to another port
const astro = spawn("npx", ["astro", "dev", "--port", "4321"], { stdio: ["inherit", "pipe", "inherit"], shell: process.platform === "win32" });
kids.push(astro);
let opened = false;
let reused = false; // NOTE: Astro 7 reuses a dev server that's already running, then exits
astro.stdout.on("data", (chunk) => {
  process.stdout.write(chunk);
  if (/already running/i.test(String(chunk))) reused = true;
  if (!opened && /localhost:4321/.test(String(chunk))) {
    opened = true;
    console.log(`\njobhunt (dev): ${started.url}\n`);
    if (!process.env.JH_NO_OPEN) spawn(opener[0], [...opener.slice(1), started.url], { stdio: "ignore", detached: true }).unref();
  }
});

const stop = () => { for (const k of kids) k.kill(); process.exit(0); };
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
astro.on("exit", () => {
  if (!reused) return stop();
  console.log("[dev] Using the Astro dev server that was already running. Ctrl+C stops the engine.");
});
