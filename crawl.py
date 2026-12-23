"""Crawler for career sites without a feed.

listing page(s) -> links to job pages -> the JobPosting data on each page.
Most career sites embed schema.org JobPosting data (JSON-LD) for Google Jobs,
so one parser covers SuccessFactors, Workday, Teamtailor, Jobylon and most others.

Polite by default: obeys robots.txt, waits between requests, caps pages per site.
JavaScript-only sites (e.g. Salesforce pages) need render = true, which uses a
headless browser: pip install playwright && python -m playwright install chromium
"""
import html
import json
import re
import time
import urllib.parse
import urllib.robotparser
from html.parser import HTMLParser

from sources import UA, get, html_to_text, job

DELAY = 1.5  # seconds between requests to the same site


class _Page(HTMLParser):
    """Collects links (href, text), JSON-LD blocks, microdata and the first <h1>."""

    def __init__(self):
        super().__init__()
        self.links, self.ld, self.props, self.h1 = [], [], {}, ""
        self.h1_rest = ""  # text after a <br> in the <h1>: often the job's location
        self._a = self._ld = self._prop = self._h1 = None

    def handle_starttag(self, tag, attrs):
        if self._a:  # space between elements, or "<span>Gothenburg</span><h3>AI Engineer</h3>"
            self._a[1] += " "  # reads "GothenburgAI Engineer" and the title filter misses it
        if tag == "br" and self._h1 is not None:
            self._h1.append("\n")
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self._a = [a["href"], ""]
        if tag == "script" and a.get("type") == "application/ld+json":
            self._ld = []
        if a.get("itemprop") in ("title", "description", "datePosted", "hiringOrganization",
                                 "streetAddress", "addressLocality", "addressCountry"):
            if a.get("content"):
                self.props.setdefault(a["itemprop"], a["content"])
            elif not self._prop:
                self._prop = [a["itemprop"], [], tag, 0]
        if self._prop and tag == self._prop[2]:
            self._prop[3] += 1  # depth, so a nested <span> doesn't end the capture
        if tag == "h1" and not self.h1:
            self._h1 = []

    def handle_endtag(self, tag):
        if self._a and tag != "a":
            self._a[1] += " "
        if tag == "a" and self._a:
            self.links.append((self._a[0], " ".join(self._a[1].split())))
            self._a = None
        if tag == "script" and self._ld is not None:
            self.ld.append("".join(self._ld))
            self._ld = None
        if self._prop and tag == self._prop[2]:
            self._prop[3] -= 1
            if self._prop[3] == 0:
                self.props.setdefault(self._prop[0], " ".join(self._prop[1]).strip())
                self._prop = None
        if tag == "h1" and self._h1 is not None:  # "Software Engineer<br>Poznan, Gothenburg"
            lines = [" ".join(line.split()) for line in "".join(self._h1).split("\n") if line.strip()]
            self.h1, self.h1_rest = (lines + ["", ""])[0], " ".join(lines[1:])
            self._h1 = None

    def handle_data(self, data):
        if self._a:
            self._a[1] += data
        if self._ld is not None:
            self._ld.append(data)
        if self._prop:
            self._prop[1].append(data)
        if self._h1 is not None:
            self._h1.append(data)


def parse(html):
    p = _Page()
    p.feed(html)
    if not p.links and "<urlset" in html[:2000]:  # XML sitemap: titles are usually in the URL slug
        p.links = [(u, re.sub(r"[-_]+", " ", u.rstrip("/").split("/")[-2 if re.search(r"/[A-Z0-9]{5,}/?$", u) else -1]))
                   for u in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", html)]
    return p


# ---------- fetching ----------

_robots = {}


def allowed(url):
    root = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(url))
    if root not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(get(root + "/robots.txt", as_json=False).splitlines())
        except Exception:
            rp = None  # no robots.txt (or unreachable): allowed
        _robots[root] = rp
    rp = _robots[root]
    return rp is None or rp.can_fetch(UA, url)


class Fetcher:
    """Plain HTTP, or a headless browser when render=True (one browser per crawl)."""

    def __init__(self, render=False):
        self.render, self._pw = render, None

    def __enter__(self):
        if self.render:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError:
                raise RuntimeError("this site needs render = true: pip install playwright && "
                                   "python -m playwright install chromium")
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch()
            self._page = self._browser.new_page(user_agent=UA)
        return self

    def __exit__(self, *exc):
        if self._pw:
            self._browser.close()
            self._pw.stop()

    def __call__(self, url):
        if not allowed(url):
            raise PermissionError(f"robots.txt disallows {url}")
        if not self.render:
            return get(url, as_json=False)
        self._page.goto(url, wait_until="networkidle", timeout=60000)
        return self._page.content()


# ---------- parsing a job page ----------

def _postings(node):
    """Yield every JobPosting object inside a JSON-LD value (dicts, lists, @graph)."""
    if isinstance(node, list):
        for n in node:
            yield from _postings(n)
    elif isinstance(node, dict):
        t = node.get("@type")
        if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
            yield node
        yield from _postings(node.get("@graph", []))


def _location(loc):
    locs = loc if isinstance(loc, list) else [loc]
    out = []
    for l in locs:
        addr = (l or {}).get("address", l) if isinstance(l, dict) else {}
        if isinstance(addr, dict):
            out.append(", ".join(x for x in (addr.get("addressLocality"), addr.get("addressCountry")) if isinstance(x, str)))
    return "; ".join(x for x in out if x)


def posting(page, url, source="web", company=""):
    """Job dict from one job page: JSON-LD first, then microdata, then <h1> + page text."""
    p = parse(page)
    for block in p.ld:
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        for jp in _postings(data):
            org = jp.get("hiringOrganization")
            org = org.get("name") if isinstance(org, dict) else org
            remote = "Remote " if jp.get("jobLocationType") == "TELECOMMUTE" else ""
            return job(source, url, jp.get("title"), org or company, remote + _location(jp.get("jobLocation")),
                       url, jp.get("datePosted"), html_to_text(html.unescape(jp.get("description") or "")))
    if p.props.get("title"):
        where = p.props.get("streetAddress") or ", ".join(
            p.props[k] for k in ("addressLocality", "addressCountry") if p.props.get(k))
        return job(source, url, p.props["title"], p.props.get("hiringOrganization") or company, where, url,
                   p.props.get("datePosted"), html_to_text(p.props.get("description", "")))
    # No structured data: use the <main> element if there is one (skips menus, footers and
    # embedded app data), and a "Location:" / "Ort:" line if the page has one.
    body = page[page.find("<main"): page.find("</main>")] if "<main" in page and "</main>" in page else page
    text = html_to_text(body)
    where = re.search(r"(?:Location|Ort|Placering|Plats)\s*:\s*([^\n]{2,60})", text)
    location = where.group(1).strip() if where else p.h1_rest
    return job(source, url, p.h1, company, location, url, "", text[:15000])


def fetch_posting(url, render=False):
    with Fetcher(render) as fetch:
        return posting(fetch(url), url)


# ---------- crawling a site ----------

def crawl(site, skip_url, title_ok):
    """site: a [[crawl]] table from config.toml. Returns job dicts.

    skip_url(url) -> True for ads already seen (not re-fetched).
    site["require"]: optional regex the parsed job (title, location, text) must match, e.g. a city.
    title_ok(text) -> False drops a link before its page is fetched.
    """
    starts = site["start"] if isinstance(site["start"], list) else [site["start"]]
    pattern = re.compile(site["link"])
    require = re.compile(site["require"], re.I) if site.get("require") else None
    out = []
    with Fetcher(site.get("render", False)) as fetch:
        candidates = {}
        for start in starts:
            for href, text in parse(fetch(start)).links:
                url = urllib.parse.urljoin(start, href).split("#")[0]
                if pattern.search(url) and url not in candidates and not skip_url(url):
                    candidates[url] = text
            time.sleep(DELAY)
        # Title filter first, then the cap: capping first meant a sitemap's first 40 links (mostly
        # non-matching titles) used up the budget and a matching ad at position 60 was never read.
        wanted = [url for url, text in candidates.items() if not text or title_ok(text)]
        for url in wanted[: site.get("max_jobs", 30)]:
            j = posting(fetch(url), url, "crawl", site["name"])
            time.sleep(DELAY)
            if require and not require.search(" ".join((j["title"], j["location"], j["text"]))):
                continue  # e.g. not in Gothenburg
            out.append(j)
    return out
