#!/usr/bin/env python3
"""
Paris Credit Desk - Internship Radar
Collects public internship postings, classifies them against the search thesis,
scores them, and writes data.json for the static dashboard.

Standard library only. Run: python watch.py
"""

import hashlib
import html as htmlmod
import json
import re
import sys
import time
import unicodedata
import urllib.request
import urllib.error
from datetime import datetime, date, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES_PATH = ROOT / "sources.json"
DATA_PATH = ROOT / "data.json"
SEEN_PATH = ROOT / "seen.json"
OVERRIDES_PATH = ROOT / "overrides.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
TIMEOUT = 45

CONTRACT_TYPES = {"stage", "internship", "alternance", "vie", "apprenticeship", "trainee"}
FULL_TIME_TYPES = {"cdi", "full-time", "full time", "permanent", "cdd"}
MONTHS = {
    "jan": 1, "january": 1, "janvier": 1,
    "feb": 2, "february": 2, "fevrier": 2, "février": 2,
    "mar": 3, "march": 3, "mars": 3,
    "apr": 4, "april": 4, "avril": 4,
    "may": 5, "mai": 5,
    "jun": 6, "june": 6, "juin": 6,
    "jul": 7, "july": 7, "juillet": 7,
    "aug": 8, "august": 8, "aout": 8, "août": 8,
    "sep": 9, "sept": 9, "september": 9, "septembre": 9,
    "oct": 10, "october": 10, "octobre": 10,
    "nov": 11, "november": 11, "novembre": 11,
    "dec": 12, "december": 12, "decembre": 12, "décembre": 12,
}


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

def fetch(url, timeout=TIMEOUT, attempts=3):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/json,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        },
    )
    last = None
    for i in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                charset = r.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace"), r.status
        except Exception as e:
            last = e
            if i < attempts - 1:
                time.sleep(1.5 * (i + 1))
    raise last


def clean(s):
    if s is None:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = htmlmod.unescape(s)
    s = s.replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def deaccent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s):
    return deaccent(clean(s)).lower()


def iso_date(value):
    """Best-effort date -> YYYY-MM-DD."""
    if not value:
        return ""
    s = clean(value)
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    m = re.search(r"(\d{1,2})\s+([A-Za-zÀ-ÿ]+)\.?\s+(\d{4})", s)
    if m:
        day = int(m.group(1))
        mon = MONTHS.get(deaccent(m.group(2)).lower())
        if mon:
            return f"{int(m.group(3)):04d}-{mon:02d}-{day:02d}"
    m = re.search(r"([A-Za-zÀ-ÿ]+)\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m:
        mon = MONTHS.get(deaccent(m.group(1)).lower())
        if mon:
            return f"{int(m.group(3)):04d}-{mon:02d}-{int(m.group(2)):02d}"
    return ""


def month_from_text(s):
    """Return (year, month) if a month-year appears in the text."""
    if not s:
        return None
    t = deaccent(s).lower()
    m = re.search(r"(jan|january|janvier|feb|february|fevrier|mar|march|mars|apr|april|avril|may|mai|jun|june|juin|jul|july|juillet|aug|august|aout|sep|sept|september|septembre|oct|october|octobre|nov|november|novembre|dec|december|decembre)\.?\s*(20\d{2})", t)
    if m:
        return int(m.group(2)), MONTHS.get(m.group(1), 0)
    m = re.search(r"(20\d{2})\s*(jan|january|janvier|feb|february|fevrier|mar|march|mars|apr|april|avril|may|mai|jun|june|juin|jul|july|juillet|aug|august|aout|sep|sept|september|septembre|oct|october|octobre|nov|november|novembre|dec|december|decembre)", t)
    if m:
        return int(m.group(1)), MONTHS.get(m.group(2), 0)
    return None


def start_bucket(title):
    ym = month_from_text(title)
    if not ym:
        return "unknown"
    year, month = ym
    if year == 2027 and 4 <= month <= 9:
        return "apr_sep_2027"
    if year == 2027 and 1 <= month <= 3:
        return "jan_mar_2027"
    if year >= 2028:
        return "2028_plus"
    if year <= 2026:
        return "before_2027"
    return "unknown"


def make_id(firm_slug, url, title):
    h = hashlib.sha1(f"{firm_slug}|{url}|{title}".encode("utf-8", "ignore")).hexdigest()
    return h[:16]


# ----------------------------------------------------------------------------
# Classification
# ----------------------------------------------------------------------------

def classify_seat(title):
    t = norm(title)
    if re.search(r"investment specialist|product specialist|rfp|appel d'offre|marketing|business development|client development|investor relations|commercial|sales|distribution", t):
        return "product"
    if re.search(r"portfolio management assistant|operations|kyc|middle office|back office|risk|valuation|compliance|controle|contrôle|juridique", t):
        return "ops"
    if re.search(r"credit research|research|recherche|esg analyst|analyste esg|assistant esg|esg & obligataire|sustainable finance|finance durable|sri", t):
        return "research"
    if re.search(r"analyste credit|analyste crédit|credit analyst|analyste obligataire|assistant gerant|assistant gérant|gerant|gérant|portfolio manager|investment analyst|investment associate|credit analyst intern|fixed income analyst", t):
        return "investor"
    return "other"


def classify_lane(title):
    t = norm(title)
    if re.search(r"private equity|private debt|dette privee|dette privée|venture|real estate|immobilier|infrastructure|clo|special situations|litigation finance|litigation financing", t):
        return "out"
    if re.search(r"convertible|convertibles", t):
        return "convertibles"
    if re.search(r"credit|crédit|high yield|high-yield|\bhy\b|fixed income|obligataire|bond|dette|taux", t):
        return "credit"
    return "other"


def is_sell_side(title, description=""):
    t = norm(title + " " + description)
    if "sell side" in t or "sell-side" in t:
        return True
    if "research" in t and any(k in t for k in ["equity", "credit", "quantitative", "macro"]):
        return True
    if "sales" in t and "structured" in t:
        return True
    return False


def language_for(firm):
    lang = (firm.get("language") or "").lower()
    if "english-working" in lang:
        return "English-working"
    if "french / english" in lang:
        return "French nice-to-have"
    if "french" in lang:
        return "French required"
    return "Unknown"


# ----------------------------------------------------------------------------
# Parsers
# ----------------------------------------------------------------------------

def parse_fyntraq(html, firm):
    offers = []
    closed_idx = html.rfind("Closed roles")
    open_html = html[:closed_idx] if closed_idx != -1 else html
    closed_html = html[closed_idx:] if closed_idx != -1 else ""

    for section, status in ((open_html, "open"), (closed_html, "closed")):
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", section, re.S)
        for row in rows:
            if "<th" in row:
                continue
            a = re.search(r'<a title="([^"]+)"[^>]*href="([^"]+)"', row)
            if a:
                title = clean(a.group(1))
                href = a.group(2)
                url = href if href.startswith("http") else "https://fyntraq.io" + href
            else:
                # Closed rows have no link; the role is a truncated span.
                s = re.search(r'<span[^>]*title="([^"]+)"', row)
                if not s:
                    continue
                title = clean(s.group(1))
                url = firm.get("fyntraq", "")
            if re.match(r"^detected on\b", norm(title)) or norm(title) in {"role", "contract", "location"}:
                continue
            cells = [clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            cells = [c for c in cells if c]

            contract = ""
            for c in cells:
                if c.lower() in CONTRACT_TYPES or c.lower() in FULL_TIME_TYPES:
                    contract = c
                    break
            if not contract:
                # Fyntraq sometimes puts the type inside a badge with extra text
                for c in cells:
                    cl = c.lower()
                    if "internship" in cl or "stage" in cl:
                        contract = "Internship"
                        break

            dates = [iso_date(c) for c in cells if iso_date(c)]
            published = dates[0] if dates else ""
            closed = dates[-1] if status == "closed" and len(dates) > 1 else ""

            location = ""
            for c in cells:
                if re.match(r"^[A-ZÀ-Ý][A-Za-zÀ-ÿ\-' ]+,\s*[A-ZÀ-Ý][A-Za-zÀ-ÿ\-' ]+$", c):
                    location = c
                    break
            if not location:
                for c in cells:
                    if c in {"Paris", "London", "Milan", "Frankfurt", "Brussels", "Singapore", "New York", "Nyon", "Geneva", "Zurich", "Madrid", "Luxembourg"}:
                        location = c
                        break

            offers.append({
                "firm_slug": firm["slug"],
                "firm": firm["name"],
                "title": title,
                "url": url,
                "source": "Fyntraq",
                "contract": contract,
                "published": published,
                "closed": closed,
                "location": location,
                "status": status,
            })
    return offers


def parse_eiffel(data, firm):
    offers = []
    if not isinstance(data, list):
        return offers
    for j in data:
        title = clean((j.get("title") or {}).get("rendered", ""))
        acf = j.get("acf") or {}
        ctype = (acf.get("contract_type") or {}).get("type", "")
        if ctype != "Internship" and "stage" not in norm(title):
            continue
        offers.append({
            "firm_slug": firm["slug"],
            "firm": firm["name"],
            "title": title,
            "url": j.get("link", ""),
            "source": "Eiffel WP",
            "contract": ctype or "Internship",
            "published": (j.get("date") or "")[:10],
            "closed": "",
            "location": "Paris",
            "status": "open",
        })
    return offers


def parse_rss(xml, firm):
    offers = []
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
        title = clean((re.search(r"<title>(.*?)</title>", item, re.S) or [None, ""])[1])
        link = clean((re.search(r"<link>(.*?)</link>", item, re.S) or [None, ""])[1])
        pub = clean((re.search(r"<pubDate>(.*?)</pubDate>", item, re.S) or [None, ""])[1])
        desc = clean((re.search(r"<description>(.*?)</description>", item, re.S) or [None, ""])[1])
        if not title:
            continue
        # This feed is Kepler Cheuvreux, a broker. Treat every role as sell-side
        # unless the posting explicitly belongs to Ellipsis, the asset manager.
        sell = True
        actual_firm = "Kepler Cheuvreux (sell-side)"
        if "ellipsis" in norm(title + " " + desc):
            sell = False
            actual_firm = "Ellipsis Asset Management"
        offers.append({
            "firm_slug": firm["slug"],
            "firm": actual_firm,
            "title": title,
            "url": link,
            "source": "Teamtailor RSS",
            "contract": "Internship" if re.search(r"internship|stage|alternance", norm(title)) else "Full-time",
            "published": iso_date(pub),
            "closed": "",
            "location": next((c for c in ["Paris", "London", "Nyon", "Geneva", "Milan", "Frankfurt", "Brussels", "Singapore", "New York"] if c.lower() in norm(title + " " + desc)), ""),
            "status": "open",
            "sell_side": sell,
        })
    return offers


def parse_ofi(html, firm):
    offers = []
    blocks = re.findall(r'<a href="#list-[^"]+"[\s\S]*?</a>', html)
    for b in blocks:
        m = re.search(r">\s*([^<]+?)\s*<br\s*/?>", b, re.S)
        if not m:
            continue
        title = clean(m.group(1))
        if not title or title.lower().startswith("9 offre"):
            continue
        spans = [clean(x) for x in re.findall(r'<span class="font-light">(.*?)</span>', b, re.S)]
        location = spans[0] if spans else ""
        contract = spans[1] if len(spans) > 1 else ""
        offers.append({
            "firm_slug": firm["slug"],
            "firm": firm["name"],
            "title": title,
            "url": firm.get("html", ""),
            "source": "OFI HTML",
            "contract": contract or ("Internship" if "stage" in norm(title) else ""),
            "published": "",
            "closed": "",
            "location": location,
            "status": "open",
        })
    return offers


def parse_dnca(html, firm):
    offers = []
    text = clean(html)
    if "aucune offre" in norm(text):
        return offers
    # If offers appear later, capture links that look like job pages.
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]{3,160}?)</a>', html):
        href, label = m.group(1), clean(m.group(2))
        if not label or len(label) < 4:
            continue
        if re.search(r"stage|analyste|crédit|credit|gérant|gerant|investment|risk|risque", norm(label)):
            offers.append({
                "firm_slug": firm["slug"],
                "firm": firm["name"],
                "title": label,
                "url": href if href.startswith("http") else "https://www.dnca-investments.com" + href,
                "source": "DNCA HTML",
                "contract": "Internship" if "stage" in norm(label) else "",
                "published": "",
                "closed": "",
                "location": "Paris",
                "status": "open",
            })
    return offers


# ----------------------------------------------------------------------------
# Scoring and tiering
# ----------------------------------------------------------------------------

def evaluate(offer, firm):
    title = offer["title"]
    contract = norm(offer.get("contract", ""))
    seat = offer.get("seat") or classify_seat(title)
    lane = offer.get("lane") or classify_lane(title)
    sell = offer.get("sell_side", False)
    if firm.get("slug") == "ellipsis":
        sell = sell or is_sell_side(title)
    bucket = start_bucket(title)
    lang = language_for(firm)

    is_stage = any(k in contract for k in CONTRACT_TYPES) or "stage" in norm(title) or "internship" in norm(title)
    is_full_time = any(k in contract for k in FULL_TIME_TYPES)

    eligible = is_stage and not is_full_time and not sell and lane != "out"

    score = 0
    score += {"investor": 30, "research": 10, "ops": 2, "product": 0, "other": 4}.get(seat, 0)
    score += {"credit": 20, "convertibles": 18, "other": 6, "out": 0}.get(lane, 0)
    score += {"apr_sep_2027": 25, "jan_mar_2027": 10, "2028_plus": 5, "before_2027": 0, "unknown": 8}.get(bucket, 0)
    score += 10 if lang == "English-working" else 6 if lang == "French nice-to-have" else 3
    score += {"A": 15, "B+": 12, "B": 10, "C+": 7, "C": 5, "A (negative)": 0}.get(firm.get("conversion", ""), 5)
    score += 5 if eligible else 0
    score = min(100, score)

    reasons = []
    if sell:
        reasons.append("Sell-side research — excluded by your mandate.")
    if lane == "out":
        reasons.append("Private credit / PE / real estate / infrastructure — out of scope.")
    if is_full_time:
        reasons.append("Full-time / CDI — not eligible for a stage.")
    if seat == "investor":
        reasons.append("Investor seat: analyst / assistant PM in the decision room.")
    elif seat == "research":
        reasons.append("Research pool: credit/ESG research support, not the decision room.")
    elif seat == "ops":
        reasons.append("Operations / PM assistant: transaction monitoring, KYC, reporting.")
    elif seat == "product":
        reasons.append("Product / RFP / marketing: distribution, not investment.")
    if lane in ("credit", "convertibles"):
        reasons.append(f"Lane: {lane}.")
    if bucket == "apr_sep_2027":
        reasons.append("Start window: April–September 2027 — your priority.")
    elif bucket == "jan_mar_2027":
        reasons.append("Start window: January–March 2027 — before your April target.")
    elif bucket == "unknown":
        reasons.append("Start date not stated — verify before applying.")
    if lang == "French required":
        reasons.append("French required — a real filter at A2.")

    if sell or lane == "out":
        tier = "excluded"
    elif not eligible:
        tier = "not_eligible"
    elif seat == "investor" and lane in ("credit", "convertibles") and bucket == "apr_sep_2027":
        tier = "tier1"
    elif seat == "investor" and lane in ("credit", "convertibles"):
        tier = "tier2"
    elif seat == "investor" and bucket == "apr_sep_2027":
        tier = "tier2"
    elif seat == "research" and lane in ("credit", "convertibles"):
        tier = "tier3"
    elif lane in ("credit", "convertibles") or seat == "research":
        tier = "tier3"
    else:
        tier = "fallback"

    return {
        "seat": seat,
        "lane": lane,
        "sell_side": sell,
        "language": lang,
        "start_bucket": bucket,
        "eligible": eligible,
        "score": score,
        "tier": tier,
        "reasons": reasons,
    }


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------

def main():
    cfg = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    firms = cfg["firms"]
    firm_by_slug = {f["slug"]: f for f in firms}
    today = date.today().isoformat()

    seen = {}
    if SEEN_PATH.exists():
        try:
            seen = json.loads(SEEN_PATH.read_text(encoding="utf-8"))
        except Exception:
            seen = {}

    overrides = []
    if OVERRIDES_PATH.exists():
        try:
            overrides = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
        except Exception:
            overrides = []

    previous = {}
    if DATA_PATH.exists():
        try:
            previous = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except Exception:
            previous = {}

    offers = []
    health = []
    failed_sources = set()

    for firm in firms:
        slug = firm["slug"]
        firm_offers = []

        if firm.get("fyntraq"):
            try:
                html, status = fetch(firm["fyntraq"])
                parsed = parse_fyntraq(html, firm)
                firm_offers.extend(parsed)
                health.append({"firm": firm["name"], "source": "Fyntraq", "status": "ok", "http": status, "count": len(parsed)})
            except Exception as e:
                failed_sources.add((slug, "Fyntraq"))
                health.append({"firm": firm["name"], "source": "Fyntraq", "status": "error", "error": str(e)[:180], "count": 0})

        if firm.get("wp"):
            try:
                raw, status = fetch(firm["wp"])
                data = json.loads(raw)
                parsed = parse_eiffel(data, firm)
                firm_offers.extend(parsed)
                health.append({"firm": firm["name"], "source": "WordPress API", "status": "ok", "http": status, "count": len(parsed)})
            except Exception as e:
                failed_sources.add((slug, "WordPress API"))
                health.append({"firm": firm["name"], "source": "WordPress API", "status": "error", "error": str(e)[:180], "count": 0})

        if firm.get("rss"):
            try:
                raw, status = fetch(firm["rss"])
                parsed = parse_rss(raw, firm)
                firm_offers.extend(parsed)
                health.append({"firm": firm["name"], "source": "Teamtailor RSS", "status": "ok", "http": status, "count": len(parsed)})
            except Exception as e:
                failed_sources.add((slug, "Teamtailor RSS"))
                health.append({"firm": firm["name"], "source": "Teamtailor RSS", "status": "error", "error": str(e)[:180], "count": 0})

        if firm.get("html"):
            try:
                raw, status = fetch(firm["html"])
                if slug == "ofi":
                    parsed = parse_ofi(raw, firm)
                elif slug == "dnca":
                    parsed = parse_dnca(raw, firm)
                else:
                    parsed = []
                firm_offers.extend(parsed)
                health.append({"firm": firm["name"], "source": "HTML", "status": "ok", "http": status, "count": len(parsed)})
            except Exception as e:
                failed_sources.add((slug, "HTML"))
                health.append({"firm": firm["name"], "source": "HTML", "status": "error", "error": str(e)[:180], "count": 0})

        for o in firm_offers:
            o["id"] = make_id(slug, o.get("url", ""), o["title"])
            o.update(evaluate(o, firm))
            o["first_seen"] = seen.get(o["id"], today)
            o["is_new"] = o["id"] not in seen
            seen.setdefault(o["id"], today)

            for ov in overrides:
                if ov.get("match") and ov["match"].lower() in o["title"].lower():
                    for k in ("seat", "tier", "notes"):
                        if k in ov:
                            o[k] = ov[k]

        offers.extend(firm_offers)

    # If a source fails, keep its last known open offers instead of dropping
    # them. The health panel still shows the failure, and the row is marked
    # stale so it is not mistaken for a fresh posting.
    if previous:
        current_ids = {o["id"] for o in offers}
        for old in previous.get("offers", []):
            key = (old.get("firm_slug"), old.get("source"))
            if (
                old.get("status") == "open"
                and key in failed_sources
                and old.get("id") not in current_ids
            ):
                cached = dict(old)
                cached["stale"] = True
                cached["reasons"] = list(old.get("reasons", [])) + [
                    "Cached from the last successful run — source unavailable today."
                ]
                offers.append(cached)

    # Deduplicate by firm + title + publication date, preferring open rows.
    # This removes duplicate WP records while preserving genuine reposts.
    dedup = {}
    for o in offers:
        key = (o["firm_slug"], norm(o["title"]), o.get("published", ""))
        if key not in dedup or (o.get("status") == "open" and dedup[key].get("status") != "open"):
            dedup[key] = o
    offers = list(dedup.values())

    # Sort: tier order, then score, then date.
    tier_order = {"tier1": 0, "tier2": 1, "tier3": 2, "fallback": 3, "not_eligible": 4, "excluded": 5}
    offers.sort(key=lambda o: (tier_order.get(o["tier"], 9), -o.get("score", 0), o.get("published", "")), reverse=False)

    # Firm summaries
    firm_summaries = []
    for f in firms:
        fo = [o for o in offers if o["firm_slug"] == f["slug"]]
        # Kepler's feed carries sell-side roles under the Ellipsis source key;
        # they must not inflate the Ellipsis firm card.
        if f["slug"] == "ellipsis":
            fo = [o for o in fo if not o.get("sell_side")]
        open_fo = [o for o in fo if o.get("status") == "open"]
        relevant_fo = [o for o in open_fo if o.get("tier") in ("tier1", "tier2", "tier3")]
        dates = sorted([o["published"] for o in fo if o.get("published")], reverse=True)
        windows = f.get("windows", [])
        rolling = any(w.get("rolling") for w in windows)
        watch_now = any(
            not w.get("rolling") and w.get("from", "") <= today <= w.get("to", "")
            for w in windows
        )
        next_window = next(
            (w for w in windows if not w.get("rolling") and w.get("from", "") > today),
            None,
        )
        firm_summaries.append({
            "slug": f["slug"],
            "name": f["name"],
            "short": f.get("short", f["name"]),
            "route": f.get("route", ""),
            "language": f.get("language", ""),
            "conversion": f.get("conversion", ""),
            "out": bool(f.get("out")),
            "fallback": bool(f.get("fallback")),
            "direct": bool(f.get("direct")),
            "notes": f.get("notes", ""),
            "manual": f.get("manual", ""),
            "open_count": len(open_fo),
            "relevant_count": len(relevant_fo),
            "total_count": len(fo),
            "tier1_count": len([o for o in open_fo if o["tier"] == "tier1"]),
            "last_posting": dates[0] if dates else "",
            "windows": windows,
            "watch_now": watch_now,
            "rolling": rolling,
            "next_window": next_window,
        })

    # New offers today
    new_ids = [o["id"] for o in offers if o.get("is_new") and o.get("status") == "open"]
    counts = {
        "total": len([o for o in offers if o.get("status") == "open"]),
        "new": len(new_ids),
        "tier1": len([o for o in offers if o.get("status") == "open" and o["tier"] == "tier1"]),
        "tier2": len([o for o in offers if o.get("status") == "open" and o["tier"] == "tier2"]),
        "tier3": len([o for o in offers if o.get("status") == "open" and o["tier"] == "tier3"]),
        "excluded": len([o for o in offers if o.get("status") == "open" and o["tier"] == "excluded"]),
    }

    payload = {
        "meta": cfg.get("meta", {}),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "today": today,
        "counts": counts,
        "offers": offers,
        "firms": firm_summaries,
        "health": health,
    }

    DATA_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # Cap seen at 3000 most recent ids to keep the file small.
    if len(seen) > 3000:
        seen = dict(list(seen.items())[-3000:])
    SEEN_PATH.write_text(json.dumps(seen, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Wrote {DATA_PATH} — {counts['total']} open offers, {counts['new']} new, {counts['tier1']} tier 1.")
    for h in health:
        if h["status"] != "ok":
            print(f"  ! {h['firm']} / {h['source']}: {h.get('error', '')}", file=sys.stderr)


if __name__ == "__main__":
    main()
