"""Job sources. Each function returns a list of job dicts made by job().

Keyless public APIs only, except Jooble and Adzuna, which need a free key in
an environment variable and are skipped without one.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

UA = "jobhunt/0.2 (personal job search script)"


# ---------- helpers ----------

def get(url, as_json=True, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8", "replace")
    return json.loads(body) if as_json else body


class _Text(HTMLParser):
    BLOCK = {"p", "br", "li", "div", "h1", "h2", "h3", "h4", "tr"}

    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(raw):
    p = _Text()
    p.feed(raw or "")
    text = re.sub(r"[ \t]+", " ", "".join(p.parts))
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def job(source, jid, title, company, location, url, posted, text):
    return {"id": f"{source}-{jid}", "source": source, "title": (title or "").strip(),
            "company": (company or "").strip(), "location": (location or "").strip(),
            "url": url or "", "posted": str(posted or ""), "text": text or ""}


def short_id(j):
    """Copy-friendly id: URL-based ids (crawled pages, Himalayas) become source-<8 hex>."""
    if len(j["id"]) <= 24:
        return j["id"]
    import hashlib
    return f"{j['source']}-{hashlib.sha1(j['id'].encode()).hexdigest()[:8]}"


def dedup_key(j):
    """Same job posted on two boards: same title and company."""
    title = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", j["title"])  # "(Contract)", "[Remote]"
    company = re.sub(r"\b(ab|aktiebolag|inc|ltd|llc|llp|gmbh|as|oy|a/s|sa|bv|plc|corp|corporation)\b\.?", " ",
                     j["company"].lower())
    return (re.sub(r"\W+", " ", title).strip().lower(), re.sub(r"\W+", " ", company).strip())


def from_unix(ts):
    if not ts:
        return ""
    ts = ts / 1000 if ts > 1e11 else ts  # some APIs send milliseconds
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).date()


def parse_rss(xml_text, source, company=""):
    out = []
    for item in ET.fromstring(xml_text).iter("item"):
        link = item.findtext("link") or ""
        out.append(job(source, item.findtext("guid") or link, item.findtext("title"), company,
                       item.findtext("region") or "", link, item.findtext("pubDate"),
                       html_to_text(item.findtext("description"))))
    return out


# ---------- Sweden ----------

def jobtech(cfg, since):
    """Platsbanken (Arbetsförmedlingen). Municipality is filtered client-side, so page through."""
    out, codes = [], set(cfg.get("municipality_codes", []))
    # NOTE: keyword searches, plus every ad in a field when Getting started picked one
    searches = ([{"q": q} for q in cfg.get("queries", [])]
                + [{"occupation-field": f} for f in cfg.get("occupation_fields", [])])
    for s in searches:
        for offset in range(0, 1000, 100):  # TODO: a field across all of Sweden can pass 1000 ads; filter by region server-side
            params = urllib.parse.urlencode({**s, "published-after": since.strftime("%Y-%m-%dT%H:%M:%S"),
                                             "limit": 100, "offset": offset})
            hits = get(f"https://jobsearch.api.jobtechdev.se/search?{params}").get("hits", [])
            for h in hits:
                out += parse_jobtech_hit(h, codes)
            if len(hits) < 100:
                break
    return out


def parse_jobtech_hit(h, codes):
    addr = h.get("workplace_address") or {}
    code = addr.get("municipality_code")
    if codes and code and code not in codes:
        return []
    j = job("jobtech", h["id"], h.get("headline"), (h.get("employer") or {}).get("name"),
            addr.get("municipality") or "", h.get("webpage_url"), h.get("publication_date"),
            (h.get("description") or {}).get("text"))
    if apply := jobtech_apply_details(h):
        j["apply"] = apply
    return [j]


# NOTE: ATS integration ids ("teamtailor-8870475-2340228") aren't references a person quotes
ATS_REF = re.compile(r"^[a-z]+(-\d+)+$", re.I)


def jobtech_apply_details(h):
    """Platsbanken's apply fields, outside the ad text: email, form link, apply on Platsbanken, deadline."""
    a = h.get("application_details") or {}
    out = {"email": (a.get("email") or "").strip(), "url": (a.get("url") or "").strip(),
           "via_af": bool(a.get("via_af")), "other": (a.get("other") or a.get("information") or "").strip(),
           "reference": "" if ATS_REF.match(a.get("reference") or "") else (a.get("reference") or "").strip(),
           "deadline": str(h.get("application_deadline") or "")[:10]}
    return {k: v for k, v in out.items() if v}


def jobtech_apply(jid):
    """Apply fields for one Platsbanken ad, for jobs stored before `apply` was kept. None if unreachable."""
    try:
        return jobtech_apply_details(get(f"https://jobsearch.api.jobtechdev.se/ad/{jid}"))
    except Exception:  # NOTE: removed ad or offline: fall back to the ad text, and try again next time
        return None


# ---------- company boards (kind = function name) ----------

def greenhouse(slug, name):
    data = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    return [job("gh", j["id"], j.get("title"), name, (j.get("location") or {}).get("name"),
                j.get("absolute_url"), j.get("updated_at"),
                html_to_text(html.unescape(j.get("content") or "")))  # content is entity-escaped HTML
            for j in data.get("jobs", [])]


def lever(slug, name, host="api.lever.co"):
    data = get(f"https://{host}/v0/postings/{slug}?mode=json")
    return [job("lever", j["id"], j.get("text"), name, (j.get("categories") or {}).get("location"),
                j.get("hostedUrl"), from_unix(j.get("createdAt")), j.get("descriptionPlain"))
            for j in data]


def lever_eu(slug, name):
    return lever(slug, name, "api.eu.lever.co")


def ashby(slug, name):
    data = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")

    def places(j):  # NOTE: a job can be open in several cities; the location filter needs them all
        locs = [j.get("location"), *(s.get("location") for s in j.get("secondaryLocations") or [])]
        return ("Remote " if j.get("isRemote") else "") + ", ".join(loc for loc in locs if loc)
    return [job("ashby", j["id"], j.get("title"), name, places(j),
                j.get("jobUrl"), j.get("publishedAt"), j.get("descriptionPlain"))
            for j in data.get("jobs", []) if j.get("isListed", True)]


def teamtailor(slug, name):
    # Custom domains (careers.example.com) serve the same feed: put the host in slug.
    host = slug if "." in slug else f"{slug}.teamtailor.com"
    return parse_rss(get(f"https://{host}/jobs.rss", as_json=False), "tt", name)


def smartrecruiters(slug, name):
    # The list endpoint has no description; the title filter still works without it.
    data = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100")
    out = []
    for j in data.get("content", []):
        loc = j.get("location") or {}
        where = ", ".join(x for x in (loc.get("city"), loc.get("country")) if x)
        out.append(job("sr", j["id"], j.get("name"), name, ("Remote " if loc.get("remote") else "") + where,
                       f"https://jobs.smartrecruiters.com/{slug}/{j['id']}", j.get("releasedDate"), ""))
    return out


def workable(slug, name):
    data = get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true")
    return [job("workable", j.get("shortcode"), j.get("title"), name,
                ", ".join(x for x in (j.get("city"), j.get("country")) if x) or ("Remote" if j.get("telecommuting") else ""),
                j.get("url") or j.get("shortlink"), j.get("published_on"), html_to_text(j.get("description")))
            for j in data.get("jobs", [])]


def recruitee(slug, name):
    data = get(f"https://{slug}.recruitee.com/api/offers/")
    return [job("recruitee", j["id"], j.get("title"), name,
                ("Remote " if j.get("remote") else "") + (j.get("location") or ""),
                j.get("careers_url"), j.get("published_at"),
                html_to_text((j.get("description") or "") + (j.get("requirements") or "")))
            for j in data.get("offers", [])]


def personio(slug, name):
    root = ET.fromstring(get(f"https://{slug}.jobs.personio.de/xml", as_json=False))
    out = []
    for p in root.iter("position"):
        pid = p.findtext("id")
        desc = " ".join(html_to_text(v.text) for v in p.iter("value") if v.text)
        out.append(job("personio", pid, p.findtext("name"), name, p.findtext("office"),
                       f"https://{slug}.jobs.personio.de/job/{pid}", p.findtext("createdAt"), desc))
    return out


def breezy(slug, name):
    data = get(f"https://{slug}.breezy.hr/json")
    return [job("breezy", j["id"], j.get("name"), name, (j.get("location") or {}).get("name"),
                j.get("url"), j.get("published_date"), "")
            for j in data]


def workday(slug, name, search=""):
    """slug = 'tenant.wdN/Site', from https://tenant.wdN.myworkdayjobs.com/Site (./jh detect finds it).
    search: Workday's own search box (e.g. 'Sweden'), so big employers don't return thousands.
    The list has no description: tailoring fetches the job page for it."""
    host, site = slug.split("/", 1)
    api = f"https://{host}.myworkdayjobs.com/wday/cxs/{host.split('.')[0]}/{site}/jobs"
    out = []
    for offset in range(0, 400, 20):  # Workday silently returns nothing for limit > 20
        body = json.dumps({"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": search}).encode()
        data = get(api, data=body, headers={"Content-Type": "application/json", "Accept": "application/json"})
        posts = data.get("jobPostings") or []
        for p in posts:
            where = p.get("locationsText") or ""
            if re.fullmatch(r"\d+ Locations", where) and search:  # a placeholder, not a place
                where = f"{search} and other locations"  # the search hit, so one of them is `search`
            out.append(job("workday", p["externalPath"], p.get("title"), name, where,
                           f"https://{host}.myworkdayjobs.com/{site}{p['externalPath']}", p.get("postedOn"), ""))
        if len(posts) < 20 or offset + 20 >= data.get("total", 0):
            break
    return out


def eightfold(slug, name, search=""):
    """Eightfold career sites (Ericsson): slug = host, e.g. 'jobs.ericsson.com'; search = location."""
    domain = slug.split(".", 1)[1]
    out, start = [], 0
    while start < 200:
        q = urllib.parse.urlencode({"domain": domain, "query": "", "location": search, "start": start})
        data = get(f"https://{slug}/api/pcsx/search?{q}").get("data") or {}
        posts = data.get("positions") or []
        for p in posts:
            d = get(f"https://{slug}/api/pcsx/position_details?position_id={p['id']}&domain={domain}&hl=en").get("data") or {}
            out.append(job("eightfold", p["id"], p.get("name"), name, "; ".join(p.get("locations") or []),
                           f"https://{slug}{p.get('positionUrl') or '/careers/job/' + str(p['id'])}",
                           from_unix(p.get("postedTs")), html_to_text(d.get("jobDescription"))))
        start += len(posts)
        if not posts or start >= data.get("count", 0):
            break
    return out


BOARDS = {f.__name__: f for f in (greenhouse, lever, lever_eu, ashby, teamtailor, smartrecruiters,
                                  workable, recruitee, personio, breezy, workday, eightfold)}


# ---------- remote / international boards ----------

def remotive(category):
    data = get(f"https://remotive.com/api/remote-jobs?category={category}")
    return [job("remotive", j["id"], j.get("title"), j.get("company_name"),
                j.get("candidate_required_location"), j.get("url"), j.get("publication_date"),
                html_to_text(j.get("description")))
            for j in data.get("jobs", [])]


def remote_location(remote, location):
    """Prefix "Remote" unless the location already says it ("Remote job" became "Remote Remote job")."""
    location = location or ""
    return f"Remote {location}".strip() if remote and "remote" not in location.lower() else location


def arbeitnow():
    # ponytail: first page only (~100 newest); follow links.next if a 2-day cadence misses jobs
    data = get("https://www.arbeitnow.com/api/job-board-api")
    return [job("arbeitnow", j["slug"], j.get("title"), j.get("company_name"),
                remote_location(j.get("remote"), j.get("location")), j.get("url"),
                from_unix(j.get("created_at")), html_to_text(j.get("description")))
            for j in data.get("data", [])]


def thehub(countries):
    """The Hub, Nordic startup jobs (checked in a browser 2026-11-13: /api/v2/jobs, 100 per page).
    The list has no description or location; the country filter gives the location, and the
    scoring step reads each job page's JobPosting data for the text."""
    names = {"SE": "Sweden", "DK": "Denmark", "NO": "Norway", "FI": "Finland", "IS": "Iceland"}
    out = []
    for cc in countries:
        for page in range(1, 6):
            data = get(f"https://thehub.io/api/v2/jobs?countryCode={cc}&page={page}&limit=100")
            for j in data.get("docs", []):
                out.append(job("thehub", j["id"], j.get("title"), (j.get("company") or {}).get("name"),
                               ("Remote " if j.get("isRemote") else "") + names.get(cc, cc),
                               f"https://thehub.io/jobs/{j['id']}", "", ""))
            if page >= data.get("pages", 1):
                break
    return out


def jobicy(geo):
    data = get(f"https://jobicy.com/api/v2/remote-jobs?count=100&geo={geo}")
    return [job("jobicy", j["id"], j.get("jobTitle"), j.get("companyName"), j.get("jobGeo") or "Remote",
                j.get("url"), j.get("pubDate"), html_to_text(j.get("jobDescription") or j.get("jobExcerpt")))
            for j in data.get("jobs", [])]


def himalayas(queries):
    out = []
    for q in queries:
        data = get(f"https://himalayas.app/jobs/api/search?{urllib.parse.urlencode({'q': q, 'sort': 'recent'})}")
        for j in data.get("jobs", []):
            out.append(job("himalayas", j.get("guid") or j.get("applicationLink"), j.get("title"),
                           j.get("companyName"),
                           "Remote " + ", ".join(j.get("locationRestrictions") or ["Worldwide"]),
                           j.get("applicationLink"),  # Himalayas' terms: apply via this link
                           from_unix(j.get("pubDate")), html_to_text(j.get("description") or j.get("excerpt"))))
    return out


def workingnomads():
    data = get("https://www.workingnomads.com/api/exposed_jobs/")
    return [job("wn", j.get("url"), j.get("title"), j.get("company_name"), j.get("location"),
                j.get("url"), j.get("pub_date"), html_to_text(j.get("description")))
            for j in data if (j.get("category_name") or "").lower() in ("development", "")]


def weworkremotely():
    jobs = parse_rss(get("https://weworkremotely.com/categories/remote-programming-jobs.rss", as_json=False), "wwr")
    for j in jobs:  # titles look like "Company: Role"
        if ": " in j["title"]:
            j["company"], j["title"] = j["title"].split(": ", 1)
    return jobs


def hn_whoishiring(pattern):
    """Latest monthly 'Ask HN: Who is hiring?' thread, top-level comments matching pattern."""
    stories = get("https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=5")
    story = next(h for h in stories["hits"] if "who is hiring" in h["title"].lower())
    thread = get(f"https://hn.algolia.com/api/v1/items/{story['objectID']}")
    keep, out = re.compile(pattern, re.I), []
    for c in thread.get("children", []):
        text = html_to_text(c.get("text"))
        if not text or not keep.search(text):
            continue
        first = text.split("\n", 1)[0]
        parts = [p.strip() for p in first.split("|")]  # convention: Company | Role | Location | ...
        out.append(job("hn", c["id"], parts[1] if len(parts) > 1 else first[:80], parts[0][:60],
                       " ".join(parts[2:4]), f"https://news.ycombinator.com/item?id={c['id']}",
                       c.get("created_at"), text))
    return out


# ---------- keyed aggregators (skipped without a key) ----------

def jooble(cfg):
    key = os.environ.get("JOOBLE_KEY")
    if not key:
        return []
    # Free keys have a lifetime cap of ~500 requests: one request per run, on purpose.
    body = json.dumps({"keywords": cfg["keywords"], "location": cfg["location"]}).encode()
    data = get(f"https://jooble.org/api/{key}", data=body, headers={"Content-Type": "application/json"})
    return [job("jooble", j.get("id"), j.get("title"), j.get("company"), j.get("location"),
                j.get("link"), j.get("updated"), html_to_text(j.get("snippet")))
            for j in data.get("jobs", [])]


def adzuna(cfg):
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        return []
    out = []
    for country in cfg["countries"]:
        params = urllib.parse.urlencode({"app_id": app_id, "app_key": app_key, "results_per_page": 50,
                                         "what_or": cfg["what_or"], "max_days_old": 4})
        for j in get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?{params}").get("results", []):
            out.append(job("adzuna", j.get("id"), j.get("title"), (j.get("company") or {}).get("display_name"),
                           (j.get("location") or {}).get("display_name"), j.get("redirect_url"),
                           j.get("created"), j.get("description")))
    return out


# ---------- board detection for `jh detect` ----------

PATTERNS = [
    ("greenhouse", r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([\w-]+)"),
    ("greenhouse", r"boards-api\.greenhouse\.io/v1/boards/([\w-]+)"),
    ("lever_eu", r"jobs\.eu\.lever\.co/([\w-]+)"),
    ("lever", r"jobs\.lever\.co/([\w-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([\w.-]+)"),
    ("smartrecruiters", r"(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)"),
    ("workable", r"apply\.workable\.com/([\w-]+)"),
    ("recruitee", r"([\w-]+)\.recruitee\.com"),
    ("personio", r"([\w-]+)\.jobs\.personio\.(?:de|com)"),
    ("breezy", r"([\w-]+)\.breezy\.hr"),
    ("teamtailor", r"([\w-]+)\.teamtailor\.com"),
    ("workday", r"([\w-]+\.wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?(?!wday/)([\w-]+)"),
]
UNSUPPORTED = {"my.site.com": "Salesforce", "jobylon.com": "Jobylon", "haileyhr": "HaileyHR",
               "varbi.com": "Varbi", "reachmee": "ReachMee", "successfactors": "SuccessFactors"}
IGNORE_SLUGS = {"www", "app", "api", "assets", "cdn", "embed", "scripts", "static", "careers", "jobs"}


def detect(url):
    """Guess which board a careers page uses. Returns (kind, slug) list and unsupported names."""
    page = url + "\n" + get(url, as_json=False)
    found = []
    for kind, pat in PATTERNS:
        for slug in re.findall(pat, page, re.I):
            slug = "/".join(slug) if isinstance(slug, tuple) else slug  # workday: tenant.wdN/Site
            if slug.lower() not in IGNORE_SLUGS and (kind, slug) not in found:
                found.append((kind, slug))
    host = urllib.parse.urlparse(url).netloc
    if "teamtailor" in page.lower() and not any(k == "teamtailor" for k, _ in found):
        found.append(("teamtailor", host))  # Teamtailor on a custom domain
    other = sorted({v for k, v in UNSUPPORTED.items() if k in page.lower()})
    return found, other
