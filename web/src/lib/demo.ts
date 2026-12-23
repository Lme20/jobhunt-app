// Demo mode: sample data when no engine key is around (GitHub Pages, `npm run dev:ui`).
// NOTE: made-up person and jobs; nothing here is saved anywhere.
import type { SetupState } from "./setup";

const job = (id: string, title: string, company: string, location: string, fit: number | null, stack: number | null,
             reason: string, gaps: string[] = [], extra = {}) => ({
  id, title, company, location, posted: "2026-12-05", url: "", source: "demo", fit, reason, stack,
  matched: 4, wanted: 4 + gaps.length, gaps, years: 0, applied: false, tailored: false, new: false, ...extra,
});

const JOBS = [
  job("demo-1", "Installationselektriker", "Elkraft Väst AB", "Göteborg", 8, 83,
      "Housing and office work like yours, in Göteborg, and they want someone who plans their own day.", ["KNX"], { new: true, posted: "2026-12-17" }),
  job("demo-2", "Electrician, service and maintenance", "Fastighetsservice Norden", "Mölndal", 7, 71,
      "Service work in offices fits your three years at Elkraft; on-call duty every fifth week.", ["On-call", "B licence"]),
  job("demo-3", "Elektriker till byggprojekt", "Bygg & El i Kungälv", "Kungälv", 6, 60,
      "New builds are your strength; the ad asks for an ESA certificate you don't list.", ["ESA", "Solar panels"]),
  job("demo-4", "Electrical installer, solar", "SolTak Sverige", "Göteborg", 5, 50,
      "Solar is new to you, but they train installers and value tidy, careful work.", ["Solar panels", "Working at heights"]),
  job("demo-5", "Senior electrical engineer", "Industri Elteknik", "Trollhättan", 2, 33,
      "An engineering role asking for a degree and eight years; not a fit.", ["Degree", "PLC", "AutoCAD"], { years: 8 }),
  job("demo-6", "Elektriker, bostadsrenovering", "Renova Hem & El", "Partille", 8, 80,
      "Rewiring older homes, just like your years at HemEl, with customers you talk to every day.", ["Asbestos course"], { new: true, posted: "2026-12-16" }),
  job("demo-7", "Electrician, hospital maintenance", "Sjukhusfastigheter Väst", "Göteborg", 7, 75,
      "Steady daytime work keeping wards and labs running; they ask for care around patients and safety rules.", ["Medical rooms"], { applied: true, posted: "2026-11-28" }),
  job("demo-8", "Larm- och säkerhetstekniker", "Trygg Fastighet Larm", "Lerum", 5, 40,
      "Alarm and access systems use your wiring skills, but most of the job is programming panels.", ["Alarm systems", "Access control"]),
  job("demo-9", "Lärling till elektriker", "Kungsbacka Elinstallation", "Kungsbacka", 3, 100,
      "An apprentice role; you finished yours in 2021, so it would be a step back."),
  job("demo-10", "Electrician, EV chargers", "Laddkraft Norden", "Göteborg", 6, 50,
      "Installing chargers at homes and car parks is close to your housing work; you'd travel around the region.", ["EV charging", "Travel"]),
];

const TEXT = "We're looking for an electrician to join our team in Göteborg.\n\nYou'll work on new flats and offices, " +
  "from drawings to final inspection, together with a small, friendly team.\n\nYou have:\n- A certificate as an electrician\n" +
  "- A few years of experience\n- A driving licence (B)\n\nWe offer a permanent job, a service van and training.";

const SETUP: SetupState = {
  steps: [
    { id: "cv", done: true, jobs: 2, items: 4, education: 1 },
    { id: "background", done: true },
    { id: "want", done: true },
    { id: "where", done: true },
    { id: "voice", done: false, files: [], optional: true },
    { id: "sources", done: true, keys: {} },
    { id: "schedule", done: true },
  ],
  welcome: ["field", "claude", "cv", "letter"],
  start: [
    { id: "field", done: true },
    { id: "claude", done: true, optional: true },
    { id: "cv", done: true },
    { id: "letter", done: false, files: [], optional: true },
  ],
  fields: [
    { id: "it", name: "IT and tech", titles: ["Software developer", "Support technician", "System administrator", "Data analyst", "Software tester"], platsbanken: "Data/IT", remote: ["jobicy", "remotive", "weworkremotely"] },
    { id: "hosp", name: "Hotels and restaurants", titles: ["Chef", "Waiter", "Hotel receptionist", "Barista", "Kitchen assistant"], platsbanken: "Hotell, restaurang, storhushåll", remote: [] },
    { id: "care", name: "Health and care", titles: ["Assistant nurse", "Personal assistant", "Nurse", "Care worker", "Dental assistant"], platsbanken: "Hälso- och sjukvård", remote: [] },
    { id: "build", name: "Building and trades", titles: ["Electrician", "Carpenter", "Plumber", "Painter", "Construction worker"], platsbanken: "Bygg och anläggning", remote: [] },
    { id: "shop", name: "Shops and sales", titles: ["Shop assistant", "Store manager", "Sales representative", "Cashier", "Customer service"], platsbanken: "Försäljning, inköp, marknadsföring", remote: ["remotive"] },
    { id: "media", name: "Design and media", titles: ["Graphic designer", "Photographer", "Copywriter", "Video editor", "Social media manager"], platsbanken: "Kultur, media, design", remote: ["remotive"] },
  ],
  welcomed: true,
  app: { pdf: "TinyTeX", pdf_check: true, claude: "Claude Code" },
  hand: { config: [], profile: [], bank: [] },
  answers: {
    cv: {
      summary: "Electrician with six years in homes and offices, known for tidy work and clear planning.",
      jobs: [
        { id: "elkraft-a1b2c3", company: "Elkraft Väst AB", place: "Göteborg", title: "Installation electrician", start: "2021", end: "now",
          bullets: [{ id: "elkraft-1", title: "New flats", text: "Wired 40 new flats, from drawings to final inspection." },
                    { id: "elkraft-2", title: "Offices", text: "Kept a three-storey office running: lighting, faults and upgrades." }] },
        { id: "hemel-d4e5f6", company: "HemEl", place: "Partille", title: "Apprentice electrician", start: "2019", end: "2021",
          bullets: [{ id: "hemel-1", title: "Homes", text: "Renovated wiring in 60 homes with a senior electrician." },
                    { id: "hemel-2", title: "Customers", text: "Explained the work and costs to home owners before we started." }] },
      ],
      education: [{ school: "Hvitfeldtska gymnasiet", place: "Göteborg", degree: "Electrical programme", start: "2016", end: "2019" }],
      languages: "Swedish (native), English (good), Portuguese (native)",
    },
    background: { name: "Ana Lima", location: "Göteborg", email: "ana@example.com", languages: "Swedish and English",
                  facts: "Certified electrician since 2019\nB driving licence", comfortable: "electrical installation, fault finding",
                  used: "lighting control", gaps: "No ESA certificate yet" },
    field: { id: "build", remote: false },
    want: { titles: ["Electrician", "elektriker", "installationselektriker"], avoid: ["engineer"], level: "experienced" },
    where: { places: ["Göteborg", "Mölndal", "Kungälv"], municipality_codes: ["1480", "1481", "1482"] },
    sources: { jobtech: true, arbeitnow: true, himalayas: true },
    schedule: { fetch_on_start: true, every_hours: 12 },
    done_at: "2026-12-01T09:00:00",
  },
};

const DEMO_FILES = [{ name: "Ana_Lima_CV.pdf", url: "#" }, { name: "Ana_Lima_Cover_Letter.pdf", url: "#" }];
const ask = (what: string, status: string, quotes: string[], absent: string[] = [], present: string[] = []) =>
  ({ ask: what, status, quotes, absent, present });

// NOTE: demo-1 shows the check with gaps and a PDF problem, demo-6 with everything in place;
// demo-2 asks for a short note, to show the "Wrote about" choice
const DETAIL_EXTRA: Record<string, object> = {
  "demo-1": {
    tailored: true, letter_kind: "letter", missing: [], files: DEMO_FILES,
    checks: {
      pdfs: { cv: [{ what: "Your CV is longer than one page.",
                     fix: "Shorten or remove a point under Your CV in Settings, then make them again." }], letter: [] },
      ad: { by: "claude", items: [
        ask("Elinstallation i nyproduktion", "found", ["Drog el i 40 nya lägenheter"]),
        ask("Utbildad elektriker", "found", ["El- och energiprogrammet"]),
        ask("Felsökning", "words", ["hittar fel"], ["felsökning"]),
        ask("Vana vid kundkontakt", "found", ["Förklarade jobbet och priset för villaägare"]),
        ask("KNX", "missing", [], ["KNX"]),
        ask("Svenska", "found", ["svenska (modersmål)"]),
      ] },
    },
  },
  "demo-6": {
    tailored: true, letter_kind: "letter", missing: [], files: DEMO_FILES,
    checks: {
      pdfs: { cv: [], letter: [] },
      ad: { by: "claude", items: [
        ask("Renovering av el i bostäder", "found", ["Renoverade elen i 60 hem"]),
        ask("Utbildad elektriker", "found", ["El- och energiprogrammet"]),
        ask("Kundkontakt", "found", ["Förklarade jobbet och priset för villaägare"]),
      ] },
    },
  },
  "demo-2": {
    verdict: "maybe", verdict_reason: "Service work you know well; the on-call weeks are new to you.",
    letter_kind: "note", missing: [],
    how_to_apply: { method: "form", to: "", reference: "", deadline: "2027-01-15", url: "",
                    asks: ["CV", "a short note on a problem you solved on a job"] },
    note_plan: { example: "Tracing a fault in an office's lighting circuits",
                 why: "It shows the careful fault-finding service work needs.",
                 alternatives: ["Rewiring an older home at HemEl", "Planning a new build's electrics"],
                 strongest_match: "fault-finding" },
  },
};

/** What the engine would answer, for a GET; null means "not in the demo". */
// NOTE: a few of Platsbanken's 290, from two counties (14 Västra Götaland, 12 Skåne), so the picker has something to show
const DemoMunis = [
  { name: "Göteborg", code: "1480" }, { name: "Mölndal", code: "1481" }, { name: "Kungälv", code: "1482" },
  { name: "Lund", code: "1281" }, { name: "Malmö", code: "1280" }, { name: "Helsingborg", code: "1283" },
];

export function demoGet(path: string): unknown {
  const p = path.split("?")[0];
  if (p === "/api/jobs") return { jobs: [...JOBS].sort((a, b) => (b.fit ?? 0) - (a.fit ?? 0)) }; // NOTE: the engine sends best fit first
  if (p === "/api/setup") return SETUP;
  if (p === "/api/status") return { version: "demo", ai: "Claude Code", task: null, mood: "idle", say: "" };
  const m = p.match(/^\/api\/jobs\/([^/]+)$/);
  if (m) {
    const j = JOBS.find((x) => x.id === decodeURIComponent(m[1])) ?? JOBS[0];
    return { ...j, text: TEXT, files: [], email: false, verdict: null, verdict_reason: "", ...(DETAIL_EXTRA[j.id] ?? {}) };
  }
  if (p.startsWith("/api/setup/occupation")) return { results: [] };
  if (p === "/api/claude/status") return { ready: true, how: "Claude Code", account: "ana@example.com", installed: true };
  if (p === "/api/setup/municipalities") return { results: DemoMunis };
  return null;
}

/** What Puffie says when you press a button in the demo. */
export const DEMO_ACTIONS: Record<string, [string, string]> = {
  fetch: ["searching", "In the real app I'd be looking through the job boards now."],
  rate: ["thinking", "In the real app Claude would rate each job against your CV now."],
  tailor: ["thinking", "In the real app Claude would pick your CV lines and write a letter now."],
};
