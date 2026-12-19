"""Production-ready public web scrapers and open-feed adapters for Pakistan & global remote jobs.

Covers:
- LinkedIn (public guest job API: Pakistan cities, Remote, Internships, and role-targeted searches)
- LinkedIn Posts (web search for public LinkedIn posts announcing open Pakistan & Remote internships)
- Mustakbil (Pakistan)
- BrightSpyre (Pakistan)
- Jobz.pk (Pakistan)
- Remotive (Global Remote JSON API)
- We Work Remotely (Global Remote RSS)
- Working Nomads (Global Remote JSON API)

Only accesses unauthenticated, publicly available job listing endpoints and feeds
without bypassing authentication walls, paywalls, or anti-bot challenges.
"""
import concurrent.futures
import email.utils
import html
import json
import logging
import random
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

MAX_RESPONSE_BYTES = 8 * 1024 * 1024
RETRYABLE_STATUSES = {429, 500, 502, 503, 504}

USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
)
USER_AGENT = USER_AGENTS[0]

PK_CITIES = (
    "pakistan", "lahore", "karachi", "islamabad", "rawalpindi", "faisalabad",
    "multan", "peshawar", "quetta", "sialkot", "gujranwala", "hyderabad",
    "abbottabad", "bahawalpur", "sargodha", "sukkur", "gujrat", "mardan",
    "kasur", "sahiwal", "mirpur", "gilgit", "skardu", "punjab", "sindh",
    "khyber pakhtunkhwa", "kpk", "balochistan", "azad kashmir", "ajk",
    "wah", "taxila", "sheikhupura", "jhelum", "rahim yar khan",
    "dera ghazi khan", "larkana", "nawabshah", "okara", "chiniot",
    "kamoke", "mandi bahauddin", "swat", "kohat", "bannu", "gwadar",
    "khuzdar", "turbat", "muzaffarabad", "kotli", "attock", "chakwal",
)

_MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

_THREAD_LOCAL = threading.local()


def _get_session():
    sess = getattr(_THREAD_LOCAL, "session", None)
    if sess is None:
        sess = requests.Session()
        adapter = HTTPAdapter(pool_connections=12, pool_maxsize=16, max_retries=0)
        sess.mount("https://", adapter)
        sess.mount("http://", adapter)
        _THREAD_LOCAL.session = sess
    return sess


def _request_with_retry(url, params=None, timeout=10, accept="html", max_retries=2):
    """Fetch a public URL with connection pooling, polite jitter, and exponential backoff."""
    full_url = f"{url}?{urlencode(params)}" if params else url
    accept_header = (
        "application/json, text/plain, */*"
        if accept == "json"
        else "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8"
        if accept == "xml"
        else "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    )
    last_exc = None
    sess = _get_session()
    for attempt in range(max_retries + 1):
        headers = {
            "User-Agent": USER_AGENTS[(attempt + random.randint(0, len(USER_AGENTS) - 1)) % len(USER_AGENTS)],
            "Accept": accept_header,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
        try:
            resp = sess.get(full_url, headers=headers, timeout=timeout, stream=True)
            status = resp.status_code
            if status in RETRYABLE_STATUSES and attempt < max_retries:
                resp.close()
                backoff = min(3.0, (0.45 * (2 ** attempt)) + random.uniform(0.05, 0.25))
                retry_after = resp.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    backoff = min(3.5, max(backoff, float(retry_after)))
                time.sleep(backoff)
                continue
            resp.raise_for_status()
            chunks = []
            total = 0
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_RESPONSE_BYTES:
                    chunks.append(chunk[: MAX_RESPONSE_BYTES - (total - len(chunk))])
                    break
                chunks.append(chunk)
            resp.close()
            raw_bytes = b"".join(chunks)
            return raw_bytes.decode("utf-8", errors="replace")
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(min(2.5, (0.35 * (2 ** attempt)) + random.uniform(0.05, 0.2)))
                continue
            raise
    if last_exc:
        raise last_exc
    raise ValueError(f"Failed to fetch {url}")


def _fetch_html(url, params=None, timeout=10):
    return _request_with_retry(url, params=params, timeout=timeout, accept="html", max_retries=2)


def _fetch_json(url, params=None, timeout=12):
    text = _request_with_retry(url, params=params, timeout=timeout, accept="json", max_retries=2)
    return json.loads(text)


def _fetch_xml(url, params=None, timeout=12):
    return _request_with_retry(url, params=params, timeout=timeout, accept="xml", max_retries=2)


def _strip_tags(value):
    s = re.sub(r"<[^>]+>", " ", str(value or ""))
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _clean_linkedin_url(url, job_id=""):
    raw = html.unescape(str(url or "").strip())
    if raw:
        try:
            u = urlsplit(raw)
            if u.scheme in ("http", "https") and u.netloc:
                return urlunsplit(("https", u.netloc.lower(), u.path.rstrip("/"), "", ""))
        except ValueError:
            pass
    if job_id:
        return f"https://www.linkedin.com/jobs/view/{job_id}"
    return ""


def _is_pakistan_location(location):
    low = str(location or "").lower()
    return any(city in low for city in PK_CITIES)


def _normalize_employment(raw_emp, title="", seniority=""):
    text = f"{raw_emp or ''} {title or ''} {seniority or ''}".lower()
    if re.search(r"\b(intern|internship|trainee|apprentice)\b", text):
        return "Internship"
    raw = str(raw_emp or "").strip()
    low = raw.lower().replace("_", " ").replace("-", " ")
    if "full time" in low or low == "fulltime" or "permanent" in low:
        return "Full-time"
    if "part time" in low or low == "parttime":
        return "Part-time"
    if any(k in low for k in ("contract", "freelance", "temporary", "consult")):
        return "Contract"
    return raw[:80]


def _detect_mode(explicit_mode, title="", location="", description=""):
    if explicit_mode:
        return explicit_mode
    hay = f"{title} {location}".lower()
    if any(k in hay for k in ("remote", "work from home", "wfh", "worldwide", "anywhere", "global")):
        return "Remote"
    if "hybrid" in hay:
        return "Hybrid"
    if any(k in hay for k in ("on-site", "onsite", "on site")):
        return "On-site"
    desc_head = str(description or "")[:600].lower()
    if re.search(r"\b(fully remote|100% remote|work from home)\b", desc_head):
        return "Remote"
    if re.search(r"\bhybrid\b", desc_head):
        return "Hybrid"
    return ""


def _parse_dmy_date(value):
    """Parse dates like '19-Dec-2026' or '19 Dec 2026' into ISO YYYY-MM-DD."""
    s = str(value or "").strip()
    m = re.fullmatch(r"(\d{1,2})[-/\s]+([A-Za-z]{3,9})[-/\s,]+(\d{4})", s)
    if m:
        mon = _MONTH_MAP.get(m.group(2).lower())
        if mon:
            try:
                return datetime(int(m.group(3)), mon, int(m.group(1)), tzinfo=timezone.utc).isoformat()
            except ValueError:
                return ""
    return s


def _parse_rfc2822_date(value):
    s = str(value or "").strip()
    if not s:
        return ""
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except (TypeError, ValueError):
        return s


# ---------------------------------------------------------------------------
# 1. LinkedIn Public Guest Job Scraper (Primary Pakistan + Remote + Internship)
# ---------------------------------------------------------------------------

def _parse_linkedin_cards(page_html):
    cards = []
    for li in re.findall(r"<li\b[^>]*>.*?</li>", page_html, re.S):
        urn_m = re.search(r"urn:li:jobPosting:(\d+)", li)
        job_id = urn_m.group(1) if urn_m else ""

        title_m = re.search(
            r'class="[^"]*base-search-card__title[^"]*"[^>]*>(.*?)</h[1-6]>',
            li,
            re.S,
        )
        company_m = re.search(
            r'class="[^"]*base-search-card__subtitle[^"]*"[^>]*>(.*?)</h[1-6]>',
            li,
            re.S,
        )
        loc_m = re.search(
            r'class="[^"]*job-search-card__location[^"]*"[^>]*>(.*?)</span>',
            li,
            re.S,
        )
        link_m = re.search(
            r'class="[^"]*base-card__full-link[^"]*"[^>]*href="([^"]+)"',
            li,
            re.S,
        )
        if not link_m:
            link_m = re.search(
                r'href="([^"]+)"[^>]*class="[^"]*base-card__full-link[^"]*"',
                li,
                re.S,
            )
        time_m = re.search(r'<time[^>]*datetime="([^"]+)"', li)
        sal_m = re.search(
            r'class="[^"]*job-search-card__salary-info[^"]*"[^>]*>(.*?)</span>',
            li,
            re.S,
        )

        title = _strip_tags(title_m.group(1)) if title_m else ""
        company = _strip_tags(company_m.group(1)) if company_m else ""
        location = _strip_tags(loc_m.group(1)) if loc_m else ""
        url = _clean_linkedin_url(link_m.group(1) if link_m else "", job_id)
        posted = time_m.group(1).strip() if time_m else ""
        salary = _strip_tags(sal_m.group(1)) if sal_m else ""

        if title and url:
            cards.append({
                "job_id": job_id,
                "title": title,
                "company": company or "Unconfirmed",
                "location": location,
                "url": url,
                "posted": posted,
                "salary": salary,
            })
    return cards


def _fetch_linkedin_detail(job_id):
    if not job_id:
        return {}
    try:
        detail_html = _fetch_html(
            f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}",
            timeout=6,
        )
    except Exception:
        return {}

    desc = ""
    desc_m = re.search(
        r'class="[^"]*show-more-less-html__markup[^"]*"[^>]*>(.*?)</div>',
        detail_html,
        re.S,
    )
    if desc_m:
        desc = desc_m.group(1)

    criteria = {}
    for item in re.findall(
        r'<li[^>]*class="[^"]*description__job-criteria-item[^"]*"[^>]*>(.*?)</li>',
        detail_html,
        re.S,
    ):
        k_m = re.search(r"<h3[^>]*>(.*?)</h3>", item, re.S)
        v_m = re.search(r"<span[^>]*>(.*?)</span>", item, re.S)
        if k_m and v_m:
            criteria[_strip_tags(k_m.group(1)).lower()] = _strip_tags(v_m.group(1))

    sal_m = re.search(r'class="[^"]*salary[^"]*main-job-card__salary-info[^"]*"[^>]*>(.*?)</div>', detail_html, re.S)
    salary = _strip_tags(sal_m.group(1)) if sal_m else ""

    return {
        "description": desc,
        "seniority": criteria.get("seniority level", ""),
        "employment": criteria.get("employment type", ""),
        "industry": criteria.get("industries", ""),
        "salary": salary,
    }


def fetch_linkedin(c, p, row, clean, skills):
    source = c.get("label") or "LinkedIn"
    opts = c.get("options") or {}
    role = clean(p.get("role"))[:100]
    pref_loc = clean(p.get("preferred_location"))[:100]
    user_loc = clean(p.get("location"))[:100]
    work_mode = clean(p.get("work_mode")).lower()
    emp_pref = clean(p.get("employment")).lower()
    top_skills = skills(p.get("skills"))[:2] if callable(skills) else []

    location = pref_loc or user_loc or str(opts.get("default_location") or "Pakistan")
    if location.lower() in ("remote", "anywhere", "worldwide", "global"):
        location = str(opts.get("default_location") or "Pakistan")

    # Multi-strategy queries: targeted role + Pakistan hubs + Remote + Internships
    # Tuple format: (keywords, location, start, extra_params)
    fresh = {"f_TPR": "r1296000"}  # Past 15 days to align with active job lifecycle
    queries = []
    if role and len(role) >= 2:
        mode_extra = {**fresh, "f_WT": "2"} if work_mode == "remote" else dict(fresh)
        queries.append((role, location, 0, mode_extra))
        queries.append((role, location, 10, mode_extra))
        queries.append((role, location, 20, mode_extra))
        queries.append((role, location, 30, mode_extra))
        # Always include Remote opportunities for the user's role
        queries.append((role, "Pakistan", 0, {**fresh, "f_WT": "2"}))
        queries.append((role, "Worldwide", 0, {**fresh, "f_WT": "2"}))
        # Always include Internships for the user's role / Pakistan
        if emp_pref == "internship" or "intern" in role.lower():
            queries.append((role, location, 0, {**fresh, "f_E": "1"}))
        else:
            queries.append((f"{role} intern", "Pakistan", 0, {**fresh, "f_E": "1"}))
        # If user specified a single Pakistani city, also pull nationwide Pakistan matches
        if _is_pakistan_location(location) and location.lower() != "pakistan":
            queries.append((role, "Pakistan", 0, dict(fresh)))
        # Add skill-based query if user has concrete technical skills
        if top_skills:
            queries.append((" ".join(top_skills), "Pakistan", 0, dict(fresh)))
            queries.append((" ".join(top_skills), "Worldwide", 0, {**fresh, "f_WT": "2"}))
    else:
        # Broad Pakistan-wide coverage: major cities + tech + remote + internships
        queries.extend([
            ("", "Pakistan", 0, dict(fresh)),
            ("", "Pakistan", 10, dict(fresh)),
            ("", "Pakistan", 20, dict(fresh)),
            ("Software Engineer", "Pakistan", 0, dict(fresh)),
            ("Software Engineer", "Pakistan", 10, dict(fresh)),
            ("Developer", "Pakistan", 0, dict(fresh)),
            ("Intern", "Pakistan", 0, {**fresh, "f_E": "1"}),
            ("", "Lahore, Pakistan", 0, dict(fresh)),
            ("", "Karachi, Pakistan", 0, dict(fresh)),
            ("", "Islamabad, Pakistan", 0, dict(fresh)),
            ("", "Pakistan", 0, {**fresh, "f_WT": "2"}),
        ])

    # If the user searched a non-Pakistan location, keep a Pakistan feed too
    if not _is_pakistan_location(location) and opts.get("include_pakistan", True):
        queries.append((role or "", "Pakistan", 0, dict(fresh)))

    def _search_page(kw, loc, start, extra):
        params = {"keywords": kw, "location": loc, "start": start}
        if extra:
            params.update(extra)
        page_html = _fetch_html(
            "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
            params=params,
            timeout=10,
        )
        cards = _parse_linkedin_cards(page_html)
        hint_mode = "Remote" if extra.get("f_WT") == "2" else ""
        hint_emp = "Internship" if extra.get("f_E") == "1" else ""
        for card in cards:
            if hint_mode:
                card["hint_mode"] = hint_mode
            if hint_emp:
                card["hint_emp"] = hint_emp
        return cards

    raw_cards = []
    succeeded = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(queries))) as pool:
        futs = [pool.submit(_search_page, kw, loc, start, extra) for kw, loc, start, extra in queries]
        for fut in futs:
            try:
                cards = fut.result()
                raw_cards.extend(cards)
                succeeded += 1
            except Exception as exc:
                logger.debug("LinkedIn search page failed: %s", exc)
                continue

    if not succeeded:
        raise ValueError("LinkedIn public job feed temporarily unavailable")

    # Deduplicate by job_id or url, keeping up to 120 fresh listings
    unique = {}
    for card in raw_cards:
        key = card["job_id"] or card["url"]
        if key not in unique:
            unique[key] = card
        else:
            # Preserve remote/internship hints if discovered via targeted filter
            if card.get("hint_mode") and not unique[key].get("hint_mode"):
                unique[key]["hint_mode"] = card["hint_mode"]
            if card.get("hint_emp") and not unique[key].get("hint_emp"):
                unique[key]["hint_emp"] = card["hint_emp"]
    cards_list = list(unique.values())[:120]

    # Enrich top listings with full job descriptions & criteria in parallel
    details = {}
    enrich_ids = [x["job_id"] for x in cards_list[:18] if x["job_id"]]
    if enrich_ids:
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            fut_map = {pool.submit(_fetch_linkedin_detail, jid): jid for jid in enrich_ids}
            for fut, jid in fut_map.items():
                try:
                    details[jid] = fut.result(timeout=7)
                except Exception:
                    details[jid] = {}

    out = []
    for card in cards_list:
        det = details.get(card["job_id"]) or {}
        desc = det.get("description") or f"{card['title']} at {card['company']} ({card['location']})."
        emp = _normalize_employment(
            det.get("employment") or card.get("hint_emp", ""),
            title=card["title"],
            seniority=det.get("seniority", ""),
        )
        mode = _detect_mode(
            card.get("hint_mode", ""),
            title=card["title"],
            location=card["location"] or location,
            description=desc,
        )
        raw_meta = {
            "applyUrl": card["url"],
            "seniority": det.get("seniority", ""),
            "industry": det.get("industry", ""),
            "salary": det.get("salary") or card.get("salary", ""),
        }
        r = row(
            source,
            card["title"],
            card["company"],
            card["location"] or location,
            card["url"],
            desc,
            mode,
            emp,
            card["posted"],
            raw=raw_meta,
        )
        if not r:
            continue
        if _is_pakistan_location(r["location"]):
            r["metadata"]["providerCountry"] = "pk"
        r["metadata"]["provider"] = "linkedin"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 2. Mustakbil (Pakistan)
# ---------------------------------------------------------------------------

def _parse_mustakbil_cards(page_html):
    cards = []
    for art in re.findall(r"<article\b[^>]*>.*?</article>", page_html, re.S):
        link_m = re.search(
            r'class="[^"]*jc-title__link[^"]*"[^>]*href="(/jobs/job/\d+[^"]*)"[^>]*>(.*?)</a>',
            art,
            re.S,
        )
        if not link_m:
            link_m = re.search(
                r'href="(/jobs/job/\d+[^"]*)"[^>]*class="[^"]*jc-title__link[^"]*"[^>]*>(.*?)</a>',
                art,
                re.S,
            )
        if not link_m:
            continue
        path = link_m.group(1).split("?")[0]
        title = _strip_tags(link_m.group(2))
        url = f"https://www.mustakbil.com{path}"

        comp_m = re.search(r'class="[^"]*jc-byline__name[^"]*"[^>]*>(.*?)</span>', art, re.S)
        company = _strip_tags(comp_m.group(1)) if comp_m else "Unconfirmed"

        loc_m = re.search(r'class="[^"]*jc-byline__place[^"]*"[^>]*>(.*?)</span>\s*</p>', art, re.S)
        if not loc_m:
            loc_m = re.search(r'class="[^"]*jc-byline__place[^"]*"[^>]*>(.*?)</span>', art, re.S)
        location = _strip_tags(loc_m.group(1)) if loc_m else "Pakistan"
        if location and "pakistan" not in location.lower():
            location = f"{location}, Pakistan"

        remote = bool(re.search(r"jc-pill--remote", art))
        hybrid = bool(re.search(r"jc-pill--hybrid", art))
        mode = "Remote" if remote else "Hybrid" if hybrid else _detect_mode("", title, location)

        facts = [_strip_tags(f) for f in re.findall(r'class="[^"]*jc-fact(?:\s[^"]*)?"[^>]*>(.*?)</span>', art, re.S)]
        employment = ""
        salary = ""
        for fact in facts:
            low = fact.lower().strip(" ,")
            if not employment and any(k in low for k in ("full-time", "full time", "part-time", "part time", "contract", "intern", "freelance")):
                employment = fact.strip(" ,")
            if not salary and any(k in low for k in ("pkr", "rs.", "rs ", "usd", "$", "/month", "per month")):
                salary = fact.strip(" ,")
        employment = _normalize_employment(employment, title=title)

        time_m = re.search(r'<time[^>]*datetime="([^"]+)"', art)
        posted = time_m.group(1).strip() if time_m else ""

        summary_parts = [f"{title} at {company}", f"Location: {location}"]
        clean_facts = [f.strip(" ,") for f in facts if f.strip(" ,") and not f.strip(" ,").lower().startswith("posted")]
        if clean_facts:
            summary_parts.append("Details: " + " · ".join(clean_facts[:5]))

        cards.append({
            "title": title,
            "company": company,
            "location": location or "Pakistan",
            "url": url,
            "mode": mode,
            "employment": employment,
            "salary": salary,
            "posted": posted,
            "description": "\n".join(summary_parts),
        })
    return cards


def fetch_mustakbil(c, p, row, clean):
    source = c.get("label") or "Mustakbil (Pakistan)"
    urls = [
        ("https://www.mustakbil.com/jobs/pakistan", None),
        ("https://www.mustakbil.com/jobs/pakistan", {"page": 2}),
    ]
    cards = []
    succeeded = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(_fetch_html, u, params, 10) for u, params in urls]
        for fut in futs:
            try:
                page_html = fut.result()
                cards.extend(_parse_mustakbil_cards(page_html))
                succeeded += 1
            except Exception as exc:
                logger.debug("Mustakbil page failed: %s", exc)
                continue

    if not succeeded:
        raise ValueError("Mustakbil job feed temporarily unavailable")

    unique = {x["url"]: x for x in cards}
    out = []
    for item in unique.values():
        r = row(
            source,
            item["title"],
            item["company"],
            item["location"],
            item["url"],
            item["description"],
            item["mode"],
            item["employment"],
            item["posted"],
            raw={"applyUrl": item["url"], "salary": item.get("salary", "")},
        )
        if not r:
            continue
        r["metadata"]["providerCountry"] = "pk"
        r["metadata"]["provider"] = "mustakbil"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 3. BrightSpyre (Pakistan)
# ---------------------------------------------------------------------------

def _parse_brightspyre_cards(page_html):
    cards = []
    blocks = page_html.split('typeof="JobPosting"')
    for block in blocks[1:]:
        link_m = re.search(
            r'class="[^"]*title-job[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            block,
            re.S,
        )
        if not link_m:
            link_m = re.search(
                r'href="([^"]+)"[^>]*class="[^"]*title-job[^"]*"[^>]*>(.*?)</a>',
                block,
                re.S,
            )
        if not link_m:
            continue
        href = link_m.group(1).strip()
        url = href if href.startswith("http") else f"https://www.brightspyre.com{href}"
        title = _strip_tags(link_m.group(2))

        comp_m = re.search(r'<span[^>]*property="name"[^>]*>(.*?)</span>', block, re.S)
        company = _strip_tags(comp_m.group(1)) if comp_m else ""
        if not company or company.upper() == "N/A":
            alt_m = re.search(r'property="logo"[^>]*alt="([^"]+)"', block)
            company = _strip_tags(alt_m.group(1)) if alt_m else "Unconfirmed"

        loc_m = re.search(r'property="addressLocality"[^>]*>(.*?)</span>', block, re.S)
        reg_m = re.search(r'property="addressRegion"[^>]*>(.*?)</span>', block, re.S)
        loc_parts = [
            _strip_tags(m.group(1))
            for m in (loc_m, reg_m)
            if m and _strip_tags(m.group(1)) not in ("", "-", "N/A")
        ]
        location = ", ".join(dict.fromkeys(loc_parts)) if loc_parts else "Pakistan"
        if "pakistan" not in location.lower():
            location = f"{location}, Pakistan"

        emp_m = re.search(r'property="employmentType"[^>]*>(.*?)</(?:span|div|p|td)', block, re.S)
        employment = _strip_tags(emp_m.group(1)) if emp_m else ""
        if employment in ("-", "N/A"):
            employment = ""
        employment = _normalize_employment(employment, title=title)

        ind_m = re.search(r'property="industry"[^>]*>(.*?)</(?:span|div|p|td)', block, re.S)
        industry = _strip_tags(ind_m.group(1)) if ind_m else ""
        if industry in ("-", "N/A"):
            industry = ""

        posted_m = re.search(r'property="datePosted"[^>]*>(.*?)</(?:span|div|p|td)', block, re.S)
        posted = _strip_tags(posted_m.group(1)) if posted_m else ""

        exp_m = re.search(r'property="validThrough"[^>]*>(.*?)</(?:span|div|p|td)', block, re.S)
        expires = _strip_tags(exp_m.group(1)) if exp_m else ""

        desc_parts = [f"{title} at {company}", f"Location: {location}"]
        if industry:
            desc_parts.append(f"Industry: {industry}")
        if employment:
            desc_parts.append(f"Employment Type: {employment}")
        if expires:
            desc_parts.append(f"Application Deadline: {expires}")

        cards.append({
            "title": title,
            "company": company or "Unconfirmed",
            "location": location,
            "url": url,
            "mode": _detect_mode("", title, location),
            "employment": employment,
            "industry": industry,
            "posted": posted,
            "expires": expires,
            "description": "\n".join(desc_parts),
        })
    return cards


def fetch_brightspyre(c, p, row, clean):
    source = c.get("label") or "BrightSpyre (Pakistan)"
    role = clean(p.get("role"))[:80] if p else ""
    urls = [
        ("https://www.brightspyre.com/jobs", None),
        ("https://www.brightspyre.com/jobs", {"page": 2}),
        ("https://www.brightspyre.com/jobs", {"page": 3}),
        ("https://www.brightspyre.com/jobs", {"page": 4}),
        ("https://www.brightspyre.com/jobs", {"page": 5}),
    ]
    if role and len(role) >= 2:
        urls.append(("https://www.brightspyre.com/jobs", {"search": role}))

    cards = []
    succeeded = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(urls))) as pool:
        futs = [pool.submit(_fetch_html, u, params, 10) for u, params in urls]
        for fut in futs:
            try:
                page_html = fut.result()
                cards.extend(_parse_brightspyre_cards(page_html))
                succeeded += 1
            except Exception as exc:
                logger.debug("BrightSpyre page failed: %s", exc)
                continue

    if not succeeded:
        raise ValueError("BrightSpyre job feed temporarily unavailable")

    unique = {x["url"]: x for x in cards}
    out = []
    for item in unique.values():
        raw_meta = {
            "applyUrl": item["url"],
            "industry": item["industry"],
            "validThrough": item["expires"],
        }
        r = row(
            source,
            item["title"],
            item["company"],
            item["location"],
            item["url"],
            item["description"],
            item["mode"],
            item["employment"],
            item["posted"],
            raw=raw_meta,
        )
        if not r:
            continue
        r["metadata"]["providerCountry"] = "pk"
        r["metadata"]["provider"] = "brightspyre"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 4. Jobz.pk (Pakistan)
# ---------------------------------------------------------------------------

def _parse_jobzpk_cards(page_html):
    cards = []
    blocks = re.findall(
        r'<div\s+class="row_container">(.*?)(?=<div\s+class="row_container">|<!--|</section>|</div>\s*</div>\s*</div>)',
        page_html,
        re.S,
    )
    for block in blocks:
        c1 = re.search(r'<div\s+class="cell1"[^>]*>.*?<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not c1:
            continue
        href = c1.group(1).strip()
        if "_jobs-" not in href:
            continue
        url = href if href.startswith("http") else f"https://www.jobz.pk/{href.lstrip('/')}"
        title = _strip_tags(c1.group(2))
        if not title:
            continue

        c2 = re.search(r'<div\s+class="cell2"[^>]*>(.*?)</div>', block, re.S)
        company = _strip_tags(c2.group(1)) if c2 else "Unconfirmed"
        if not company:
            company = "Unconfirmed"

        inner_cells = re.findall(r'<div\s+class="inner_cell"[^>]*>(.*?)</div>', block, re.S)
        city = _strip_tags(inner_cells[0]) if len(inner_cells) >= 1 else ""
        date_raw = _strip_tags(inner_cells[1]) if len(inner_cells) >= 2 else ""

        location = city or "Pakistan"
        if "pakistan" not in location.lower():
            location = f"{location}, Pakistan"

        posted = _parse_dmy_date(date_raw)
        employment = _normalize_employment("", title=title)
        mode = _detect_mode("", title=title, location=location)

        desc_parts = [f"{title} at {company}", f"Location: {location}"]
        if employment:
            desc_parts.append(f"Employment Type: {employment}")
        if date_raw:
            desc_parts.append(f"Posted: {date_raw}")

        cards.append({
            "title": title,
            "company": company,
            "location": location,
            "url": url,
            "mode": mode,
            "employment": employment,
            "posted": posted,
            "description": "\n".join(desc_parts),
        })
    return cards


def fetch_jobzpk(c, p, row, clean):
    source = c.get("label") or "Jobz.pk (Pakistan)"
    page_html = _fetch_html("https://www.jobz.pk/", timeout=10)
    cards = _parse_jobzpk_cards(page_html)
    if not cards:
        raise ValueError("Jobz.pk job feed returned no listings")

    unique = {x["url"]: x for x in cards}
    out = []
    for item in list(unique.values())[:100]:
        r = row(
            source,
            item["title"],
            item["company"],
            item["location"],
            item["url"],
            item["description"],
            item["mode"],
            item["employment"],
            item["posted"],
            raw={"applyUrl": item["url"]},
        )
        if not r:
            continue
        r["metadata"]["providerCountry"] = "pk"
        r["metadata"]["provider"] = "jobzpk"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 5. Remotive (Global Remote Jobs JSON API)
# ---------------------------------------------------------------------------

def fetch_remotive(c, p, row, clean):
    source = c.get("label") or "Remotive"
    role = clean(p.get("role"))[:60] if p else ""
    calls = [{"limit": 60}]
    if role and len(role) >= 3:
        calls.append({"search": role, "limit": 40})

    raw_jobs = []
    succeeded = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(calls)) as pool:
        futs = [pool.submit(_fetch_json, "https://remotive.com/api/remote-jobs", params, 12) for params in calls]
        for fut in futs:
            try:
                data = fut.result()
                batch = data.get("jobs") if isinstance(data, dict) else []
                if isinstance(batch, list):
                    raw_jobs.extend(batch)
                    succeeded += 1
            except Exception as exc:
                logger.debug("Remotive request failed: %s", exc)
                continue

    if not succeeded:
        raise ValueError("Remotive job feed temporarily unavailable")

    unique = {}
    for x in raw_jobs:
        if isinstance(x, dict) and x.get("url"):
            unique[x["url"]] = x

    out = []
    for x in list(unique.values())[:100]:
        loc = clean(x.get("candidate_required_location")) or "Worldwide"
        emp = _normalize_employment(x.get("job_type"), title=x.get("title", ""))
        raw_meta = {
            "applyUrl": x.get("url"),
            "salary": x.get("salary") or "",
            "category": x.get("category") or "",
            "tags": x.get("tags") if isinstance(x.get("tags"), list) else [],
        }
        r = row(
            source,
            x.get("title"),
            x.get("company_name"),
            loc,
            x.get("url"),
            x.get("description") or "",
            "Remote",
            emp,
            x.get("publication_date") or "",
            raw=raw_meta,
        )
        if not r:
            continue
        if _is_pakistan_location(r["location"]):
            r["metadata"]["providerCountry"] = "pk"
        r["metadata"]["provider"] = "remotive"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 6. We Work Remotely (Global Remote RSS)
# ---------------------------------------------------------------------------

def _parse_wwr_rss(xml_text):
    items = []
    root = ET.fromstring(xml_text)
    for item in root.findall(".//item"):
        def _txt(tag_name):
            for child in item:
                if child.tag.split("}")[-1] == tag_name:
                    return (child.text or "").strip()
            return ""

        raw_title = _txt("title")
        link = _txt("link") or _txt("guid")
        if not raw_title or not link:
            continue

        if ":" in raw_title:
            company, title = [part.strip() for part in raw_title.split(":", 1)]
        else:
            company, title = "Unconfirmed", raw_title

        region = _txt("region") or _txt("country") or "Worldwide"
        if "anywhere" in region.lower():
            region = "Worldwide"
        skills_raw = _txt("skills")
        tags = [s.strip() for s in skills_raw.split(",") if s.strip()][:20]
        emp = _normalize_employment(_txt("type"), title=title)
        posted = _parse_rfc2822_date(_txt("pubDate"))
        expires = _parse_rfc2822_date(_txt("expires_at"))

        items.append({
            "title": title,
            "company": company or "Unconfirmed",
            "location": region,
            "url": link,
            "employment": emp,
            "category": _txt("category"),
            "tags": tags,
            "posted": posted,
            "expires": expires,
            "description": _txt("description"),
        })
    return items


def fetch_weworkremotely(c, p, row, clean):
    source = c.get("label") or "We Work Remotely"
    feeds = [
        "https://weworkremotely.com/remote-jobs.rss",
        "https://weworkremotely.com/categories/remote-programming-jobs.rss",
        "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
        "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
        "https://weworkremotely.com/categories/remote-design-jobs.rss",
        "https://weworkremotely.com/categories/remote-product-jobs.rss",
    ]
    items = []
    succeeded = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(feeds)) as pool:
        futs = [pool.submit(_fetch_xml, u, None, 14) for u in feeds]
        for fut in futs:
            try:
                xml_text = fut.result()
                items.extend(_parse_wwr_rss(xml_text))
                succeeded += 1
            except Exception as exc:
                logger.debug("We Work Remotely RSS feed failed: %s", exc)
                continue
    if not succeeded or not items:
        raise ValueError("We Work Remotely RSS feed returned no listings")

    unique = {x["url"]: x for x in items if x.get("url")}
    out = []
    for item in list(unique.values())[:350]:
        raw_meta = {
            "applyUrl": item["url"],
            "category": item["category"],
            "tags": item["tags"],
            "expires_at": item["expires"],
        }
        r = row(
            source,
            item["title"],
            item["company"],
            item["location"],
            item["url"],
            item["description"],
            "Remote",
            item["employment"],
            item["posted"],
            raw=raw_meta,
        )
        if not r:
            continue
        r["metadata"]["provider"] = "weworkremotely"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 7. Working Nomads (Global Remote JSON API)
# ---------------------------------------------------------------------------

def fetch_workingnomads(c, p, row, clean):
    source = c.get("label") or "Working Nomads"
    data = _fetch_json("https://www.workingnomads.com/api/exposed_jobs/", timeout=12)
    records = data if isinstance(data, list) else []
    if not records:
        raise ValueError("Working Nomads feed returned no listings")

    out = []
    for x in records[:300]:
        if not isinstance(x, dict) or not x.get("url"):
            continue
        loc = clean(x.get("location")) or "Worldwide"
        tags_raw = str(x.get("tags") or "")
        tags = [t.strip() for t in tags_raw.split(",") if t.strip()][:20]
        emp = _normalize_employment("", title=x.get("title", ""))
        raw_meta = {
            "applyUrl": x.get("url"),
            "category": x.get("category_name") or "",
            "tags": tags,
        }
        r = row(
            source,
            x.get("title"),
            x.get("company_name"),
            loc,
            x.get("url"),
            x.get("description") or "",
            "Remote",
            emp,
            x.get("pub_date") or "",
            raw=raw_meta,
        )
        if not r:
            continue
        if _is_pakistan_location(r["location"]):
            r["metadata"]["providerCountry"] = "pk"
        r["metadata"]["provider"] = "workingnomads"
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# 8. LinkedIn Posts Web Search (Pakistan & Remote Open Internships)
# ---------------------------------------------------------------------------

_PK_CITY_LABELS = (
    ("islamabad", "Islamabad, Pakistan"),
    ("rawalpindi", "Rawalpindi, Pakistan"),
    ("lahore", "Lahore, Pakistan"),
    ("karachi", "Karachi, Pakistan"),
    ("faisalabad", "Faisalabad, Pakistan"),
    ("multan", "Multan, Pakistan"),
    ("peshawar", "Peshawar, Pakistan"),
    ("quetta", "Quetta, Pakistan"),
    ("sialkot", "Sialkot, Pakistan"),
    ("gujranwala", "Gujranwala, Pakistan"),
    ("hyderabad", "Hyderabad, Pakistan"),
    ("abbottabad", "Abbottabad, Pakistan"),
    ("bahawalpur", "Bahawalpur, Pakistan"),
    ("sargodha", "Sargodha, Pakistan"),
    ("gujrat", "Gujrat, Pakistan"),
    ("mardan", "Mardan, Pakistan"),
    ("mirpur", "Mirpur, Pakistan"),
    ("gilgit", "Gilgit, Pakistan"),
    ("pakistan", "Pakistan"),
)

_INTERN_MENTION_RE = re.compile(r"\b(intern|interns|internship|internships|trainee|apprenticeship)\b", re.I)

_INTERN_OPEN_SIGNAL_RE = re.compile(
    r"\b("
    r"hiring|we(?:'|’)?re\s+hiring|we\s+are\s+hiring|"
    r"open|opens|opening|openings|now\s+open|"
    r"apply|apply\s+now|applications?\s+(?:are\s+)?(?:now\s+)?open|accepting\s+applications?|"
    r"looking\s+for|seeking|recruiting|opportunity|opportunities|"
    r"positions?\s+available|vacanc(?:y|ies)|join\s+our\s+team|"
    r"registration\s+open|paid\s+intern(?:ship)?|unpaid\s+intern(?:ship)?|"
    r"leading\s+to\s+job|send\s+your\s+(?:cv|resume)|drop\s+your\s+(?:cv|resume)|"
    r"google\s+form|share\s+your\s+(?:cv|resume)|summer\s+internship|winter\s+internship|spring\s+internship"
    r")\b",
    re.I,
)

_INTERN_EXCLUDE_RE = re.compile(
    r"\b("
    r"completed\s+my|successfully\s+completed|finished\s+my|concluded\s+my|"
    r"wrapping\s+up\s+my|my\s+internship\s+(?:experience|journey|at)|"
    r"i(?:'|’)?m\s+(?:happy|excited|thrilled|glad|delighted|pleased)\s+to\s+share\s+that\s+i|"
    r"i\s+am\s+(?:happy|excited|thrilled|glad|delighted|pleased)\s+to\s+share\s+that\s+i|"
    r"starting\s+a\s+new\s+position|started\s+a\s+new\s+position|"
    r"grateful\s+for\s+the\s+opportunity\s+to\s+intern|"
    r"ranked\s+as\s+a\s+top|ph\.?d\.?\s+in"
    r")\b",
    re.I,
)


def _normalize_post_text(value):
    text = html.unescape(str(value or ""))
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\s*[-|]\s*LinkedIn\s*$", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def _is_open_internship_post(text, source_url=""):
    if source_url and "linkedin.com" not in source_url.lower():
        return False
    norm = _normalize_post_text(text)
    if len(norm) < 18:
        return False
    if not _INTERN_MENTION_RE.search(norm):
        return False
    if _INTERN_EXCLUDE_RE.search(norm):
        return False
    return bool(_INTERN_OPEN_SIGNAL_RE.search(norm))


def _extract_post_location_and_mode(text, default_scope="pakistan"):
    low = text.lower()
    is_remote = bool(re.search(r"\b(remote|virtual|work\s+from\s+home|wfh|worldwide|anywhere|online\s+internship)\b", low))
    is_hybrid = bool(re.search(r"\bhybrid\b", low))
    is_onsite = bool(re.search(r"\b(on-?site|on\s+site|in-?office)\b", low))

    mode = "Remote" if is_remote else "Hybrid" if is_hybrid else "On-site" if is_onsite else ""
    location = ""
    for needle, label in _PK_CITY_LABELS:
        if re.search(rf"\b{re.escape(needle)}\b", low):
            location = label
            break

    if not location:
        if is_remote or default_scope == "remote":
            location = "Worldwide"
            if not mode:
                mode = "Remote"
        else:
            location = "Pakistan"
    elif is_remote and not mode:
        mode = "Remote"
    return location, mode


def _extract_post_company(text):
    patterns = (
        r"\b(?:at|with)\s+([A-Z][A-Za-z0-9&.\-']+(?:\s+[A-Z][A-Za-z0-9&.\-']+){0,3})",
        r"\b([A-Z][A-Za-z0-9&.\-']+(?:\s+[A-Z][A-Za-z0-9&.\-']+){0,2})\s+(?:is\s+hiring|is\s+looking\s+for|is\s+excited\s+to\s+announce|is\s+seeking)",
        r"\bbrand\s+([A-Z][A-Za-z0-9&.\-']+)",
    )
    bad = {"We", "Our", "The", "Apply", "Hiring", "Location", "Remote", "Pakistan", "Intern", "Internship", "Fresh", "Now", "Open", "Spring", "Summer", "Winter"}
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            cand = re.sub(r"[\s,.:;|!\-–—]+$", "", m.group(1)).strip()
            first = cand.split()[0] if cand else ""
            if cand and len(cand) >= 2 and first not in bad:
                return cand[:120]
    return "LinkedIn Post"


def _extract_post_title(text):
    # Strip leading decorative emojis / hashtags like "📢 #Hiring WE ARE HIRING!"
    t = re.sub(r"^[^\wA-Za-z0-9]+", "", text).strip()
    t = re.sub(r"^(?:#[A-Za-z0-9_]+\s*)+", "", t).strip()
    t = re.sub(r"^(?:we\s+are\s+hiring[!:\s|-]*|we(?:'|’)re\s+hiring[!:\s|-]*|hiring[!:\s|-]*)", "", t, flags=re.I).strip()
    # Cut before long post body markers
    t = re.split(
        r"(?:\s+Apply\s+through|\s+Responsibilities\b|\s+Location\s*:|\s+If\s+you\s+|\s+We\s+are\s+looking\s+for|\s+Complete\s+real-world|\s+https?://)",
        t,
        maxsplit=1,
        flags=re.I,
    )[0].strip()
    # Keep first sentence if still long
    if len(t) > 110:
        sent = re.split(r"(?<=[.!?\u2014])\s+", t, maxsplit=1)[0].strip()
        if len(sent) >= 18:
            t = sent
    t = re.sub(r"[\s\-–—|:;,]+$", "", t).strip()
    if len(t) > 115:
        t = t[:112].rsplit(" ", 1)[0].strip() + "..."
    if not t:
        t = text[:110].strip()
    if "intern" not in t.lower() and "trainee" not in t.lower():
        t = f"{t} (Internship)"
    return t[:200]


def _parse_linkedin_posts_rss(xml_text, default_scope="pakistan"):
    items = []
    root = ET.fromstring(xml_text)
    for item in root.findall(".//item"):
        raw_title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        src_el = item.find("source")
        src_url = (src_el.get("url") if src_el is not None else "") or ""

        if not raw_title or not link:
            continue
        if not _is_open_internship_post(raw_title, src_url):
            continue

        norm_text = _normalize_post_text(raw_title)
        title = _extract_post_title(norm_text)
        company = _extract_post_company(norm_text)
        location, mode = _extract_post_location_and_mode(norm_text, default_scope=default_scope)
        posted = _parse_rfc2822_date(pub_date)

        # Extract any direct application link or email embedded in the post text
        ext_links = [
            u.rstrip(".,;:!?)")
            for u in re.findall(r"https?://[^\s<>\"']+", norm_text)
            if "news.google.com" not in u.lower()
        ]
        apply_options = [{"title": "View LinkedIn Post", "url": link}]
        for u in ext_links[:2]:
            apply_options.append({"title": "Direct Link in Post", "url": u})

        desc_lines = [
            norm_text,
            "",
            f"Discovered via LinkedIn Post Web Search ({location}{' · ' + mode if mode else ''}).",
            "Open the LinkedIn post to view full details, recruiter contact, and application instructions.",
        ]
        items.append({
            "title": title,
            "company": company,
            "location": location,
            "url": link,
            "mode": mode,
            "employment": "Internship",
            "posted": posted,
            "description": "\n".join(desc_lines),
            "apply_options": apply_options,
            "norm_key": re.sub(r"[^a-z0-9]+", "", norm_text.lower())[:90],
        })
    return items


def fetch_linkedin_posts(c, p, row, clean):
    """Web-search public LinkedIn posts announcing open internships in Pakistan & Remote."""
    source = c.get("label") or "LinkedIn Posts (Internships)"
    role = clean(p.get("role"))[:60] if p else ""

    # Tuple format: (query, default_scope, gl, ceid)
    queries = [
        (
            'site:linkedin.com/posts ("internship" OR "internships") ("open" OR "hiring" OR "apply now" OR "applications open" OR "looking for interns") (Pakistan OR Lahore OR Karachi OR Islamabad) when:15d',
            "pakistan",
            "PK",
            "PK:en",
        ),
        (
            'site:linkedin.com/posts ("intern" OR "internship") ("we are hiring" OR "we\'re hiring" OR "paid internship" OR "summer internship" OR "leading to job") (Pakistan OR Lahore OR Karachi OR Islamabad OR Rawalpindi OR Faisalabad OR Peshawar OR Multan) when:15d',
            "pakistan",
            "PK",
            "PK:en",
        ),
        (
            'site:linkedin.com/posts ("remote internship" OR "virtual internship" OR "work from home internship") ("open" OR "hiring" OR "apply" OR "applications open") when:15d',
            "remote",
            "US",
            "US:en",
        ),
        (
            'site:linkedin.com/posts ("internship" OR "intern") "remote" ("we are hiring" OR "we\'re hiring" OR "applications are open" OR "internships open") when:15d',
            "remote",
            "US",
            "US:en",
        ),
    ]
    if role and len(role) >= 3:
        queries.append((
            f'site:linkedin.com/posts "{role}" ("intern" OR "internship") ("open" OR "hiring" OR "apply") (Pakistan OR remote) when:15d',
            "pakistan",
            "PK",
            "PK:en",
        ))

    def _run_query(q_text, scope, gl, ceid):
        xml_text = _fetch_xml(
            "https://news.google.com/rss/search",
            params={"q": q_text, "hl": f"en-{gl}", "gl": gl, "ceid": ceid},
            timeout=12,
        )
        return _parse_linkedin_posts_rss(xml_text, default_scope=scope)

    found = []
    succeeded = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(queries))) as pool:
        futs = [pool.submit(_run_query, q, sc, gl, ceid) for q, sc, gl, ceid in queries]
        for fut in futs:
            try:
                found.extend(fut.result())
                succeeded += 1
            except Exception as exc:
                logger.debug("LinkedIn posts web search failed: %s", exc)
                continue

    if not succeeded:
        raise ValueError("LinkedIn posts web search temporarily unavailable")

    # Deduplicate by normalized post text and URL, balancing Pakistan & Remote posts
    unique_pk = {}
    unique_remote = {}
    for item in found:
        dedup_key = item["norm_key"] or item["url"]
        if dedup_key in unique_pk or dedup_key in unique_remote:
            continue
        if item["mode"] == "Remote" and not _is_pakistan_location(item["location"]):
            unique_remote[dedup_key] = item
        else:
            unique_pk[dedup_key] = item

    # Interleave Pakistan and global Remote internship posts so both are always well represented
    pk_list = list(unique_pk.values())[:80]
    rem_list = list(unique_remote.values())[:60]
    balanced = []
    for i in range(max(len(pk_list), len(rem_list))):
        if i < len(pk_list):
            balanced.append(pk_list[i])
        if i < len(rem_list):
            balanced.append(rem_list[i])

    out = []
    for item in balanced[:140]:
        raw_meta = {
            "applyUrl": item["url"],
            "applyOptions": item["apply_options"],
            "tags": ["LinkedIn Post", "Internship"],
        }
        r = row(
            source,
            item["title"],
            item["company"],
            item["location"],
            item["url"],
            item["description"],
            item["mode"],
            item["employment"],
            item["posted"],
            raw=raw_meta,
        )
        if not r:
            continue
        if _is_pakistan_location(r["location"]):
            r["metadata"]["providerCountry"] = "pk"
        r["metadata"]["provider"] = "linkedin_posts"
        r["metadata"]["postType"] = "linkedin_post"
        r["metadata"]["applyOptions"] = item["apply_options"]
        out.append(r)
    return out
