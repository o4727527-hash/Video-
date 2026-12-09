"""Wikipedia & Wikidata research fetcher (no API key required) and duplicate-topic guard."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import requests  # type: ignore
    _HAS_REQUESTS = True
except ImportError:
    requests = None  # type: ignore
    _HAS_REQUESTS = False

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
USER_AGENT = "StickmanEngineV2/2.0 (historical-explainer-pipeline; contact@example.org)"


@dataclass
class ResearchSource:
    title: str
    url: str
    source_type: str  # "wikipedia" | "wikidata"
    extract: str
    qid: Optional[str] = None
    facts: List[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.facts is None:
            self.facts = []

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _http_get_json(url: str, params: Optional[Dict[str, str]] = None, timeout: float = 8.0) -> dict:
    if params:
        qs = urllib.parse.urlencode(params)
        sep = "&" if "?" in url else "?"
        full_url = f"{url}{sep}{qs}"
    else:
        full_url = url

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if _HAS_REQUESTS and requests is not None:
        resp = requests.get(full_url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.json()

    req = urllib.request.Request(full_url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _split_fact_sentences(text: str, max_sentences: int = 12) -> List[str]:
    raw = re.split(r"(?<=[.!?])\s+", text.strip())
    facts = [s.strip() for s in raw if len(s.strip()) > 20]
    return facts[:max_sentences]


def fetch_wikipedia_pages(topic: str, limit: int = 2) -> List[ResearchSource]:
    """Search Wikipedia and fetch extracts for up to `limit` pages."""
    search_data = _http_get_json(
        "https://en.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "list": "search",
            "srsearch": topic,
            "srlimit": str(limit),
            "format": "json",
        },
    )
    hits = search_data.get("query", {}).get("search", [])
    sources: List[ResearchSource] = []
    for hit in hits[:limit]:
        title = str(hit.get("title", "")).strip()
        if not title:
            continue
        page_data = _http_get_json(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "prop": "extracts|info",
                "inprop": "url",
                "explaintext": "1",
                "exintro": "1",
                "titles": title,
                "format": "json",
            },
        )
        pages = page_data.get("query", {}).get("pages", {})
        for page in pages.values():
            extract = str(page.get("extract", "")).strip()
            url = str(page.get("fullurl", f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"))
            if extract:
                sources.append(
                    ResearchSource(
                        title=title,
                        url=url,
                        source_type="wikipedia",
                        extract=extract[:2400],
                        facts=_split_fact_sentences(extract, max_sentences=10),
                    )
                )
    return sources


def fetch_wikidata_entity(topic: str) -> Optional[ResearchSource]:
    """Search Wikidata for entity QID and structured claims/dates."""
    search = _http_get_json(
        "https://www.wikidata.org/w/api.php",
        params={
            "action": "wbsearchentities",
            "search": topic,
            "language": "en",
            "limit": "1",
            "format": "json",
        },
    )
    items = search.get("search", [])
    if not items:
        return None
    item = items[0]
    qid = str(item.get("id", ""))
    label = str(item.get("label", topic))
    desc = str(item.get("description", ""))
    url = f"https://www.wikidata.org/wiki/{qid}"

    ent_data = _http_get_json(
        "https://www.wikidata.org/w/api.php",
        params={
            "action": "wbgetentities",
            "ids": qid,
            "props": "claims|descriptions",
            "languages": "en",
            "format": "json",
        },
    )
    entity = ent_data.get("entities", {}).get(qid, {})
    claims = entity.get("claims", {})
    fact_lines: List[str] = [f"{label}: {desc} (Wikidata {qid})."]
    # Extract time/quantity literals from claims (e.g. P585 point in time, P580 start, P582 end)
    for pid, clist in claims.items():
        for cl in clist[:2]:
            dv = cl.get("mainsnak", {}).get("datavalue", {})
            if dv.get("type") == "time":
                t_val = str(dv.get("value", {}).get("time", ""))
                m = re.search(r"([+-]?\d{3,4})-(\d{2})-(\d{2})", t_val)
                if m:
                    yr = m.group(1).lstrip("+")
                    fact_lines.append(f"Wikidata {pid} date recorded: {yr}-{m.group(2)}-{m.group(3)}.")
            elif dv.get("type") == "quantity":
                amt = str(dv.get("value", {}).get("amount", "")).lstrip("+")
                if amt:
                    fact_lines.append(f"Wikidata {pid} quantity: {amt}.")

    return ResearchSource(
        title=f"{label} (Wikidata)",
        url=url,
        source_type="wikidata",
        extract=" ".join(fact_lines[:10]),
        qid=qid,
        facts=fact_lines[:10],
    )


def _offline_demo_sources(topic: str) -> List[ResearchSource]:
    """Offline fallback facts strictly for offline --demo verification when network is unreachable."""
    return [
        ResearchSource(
            title="Siege of Malta (1565) - Wikipedia",
            url="https://en.wikipedia.org/wiki/Great_Siege_of_Malta",
            source_type="wikipedia",
            extract=(
                "The Great Siege of Malta took place in 1565 when the Ottoman Empire tried to invade Malta, "
                "then held by the Knights Hospitaller. The siege lasted from 18 May to 11 September 1565. "
                "Around 6,100 defenders including 500 knights resisted an Ottoman force of about 40,000 soldiers "
                "and 130 galleys across 116 days of intense fighting around Fort St Elmo and Birgu."
            ),
            facts=[
                "The Great Siege of Malta occurred in 1565.",
                "The siege lasted from 18 May to 11 September 1565 (116 days).",
                "About 6,100 defenders including 500 knights faced roughly 40,000 Ottoman soldiers.",
                "The Ottoman armada included around 130 galleys.",
            ],
        ),
        ResearchSource(
            title="Jean Parisot de Valette - Wikipedia",
            url="https://en.wikipedia.org/wiki/Jean_Parisot_de_Valette",
            source_type="wikipedia",
            extract=(
                "Jean Parisot de Valette served as the 49th Grand Master of the Order of Saint John from 1557 "
                "to 1568. At age 70, he commanded the defense of Malta in 1565."
            ),
            facts=[
                "Jean Parisot de Valette was the 49th Grand Master from 1557 to 1568.",
                "He was 70 years old during the 1565 siege.",
            ],
        ),
        ResearchSource(
            title="Great Siege of Malta (Wikidata)",
            url="https://www.wikidata.org/wiki/Q216337",
            source_type="wikidata",
            qid="Q216337",
            extract="Great Siege of Malta: 1565 military siege of Malta (Wikidata Q216337). Start: 1565-05-18. End: 1565-09-11.",
            facts=[
                "Wikidata Q216337: Great Siege of Malta in 1565.",
                "Duration recorded: 116 days.",
            ],
        ),
    ]


def fetch_research_bundle(topic: str, allow_offline_demo: bool = False) -> List[ResearchSource]:
    """Fetch 2-3 Wikipedia/Wikidata pages for the topic before script generation."""
    sources: List[ResearchSource] = []
    try:
        sources.extend(fetch_wikipedia_pages(topic, limit=2))
        wd = fetch_wikidata_entity(topic)
        if wd:
            sources.append(wd)
    except Exception as exc:
        if not allow_offline_demo:
            raise RuntimeError(f"Failed to fetch Wikipedia/Wikidata research for '{topic}': {exc}") from exc

    if not sources:
        if allow_offline_demo:
            return _offline_demo_sources(topic)
        raise RuntimeError(f"No Wikipedia/Wikidata sources returned for '{topic}'.")
    return sources[:3]


def load_used_topics(path: Optional[Path] = None) -> List[str]:
    p = path or (DATA_DIR / "used_topics.json")
    if not p.exists():
        return []
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [str(t) for t in data.get("used_topics", [])]


def is_topic_used(topic: str, path: Optional[Path] = None) -> bool:
    norm = topic.strip().lower()
    return any(t.strip().lower() == norm for t in load_used_topics(path))


def assert_topic_unused(topic: str, path: Optional[Path] = None) -> None:
    if is_topic_used(topic, path):
        raise ValueError(f"Topic '{topic}' already exists in used_topics.json; duplicate topics are rejected.")


def mark_topic_used(topic: str, path: Optional[Path] = None) -> List[str]:
    p = path or (DATA_DIR / "used_topics.json")
    topics = load_used_topics(p)
    if topic.strip().lower() not in {t.strip().lower() for t in topics}:
        topics.append(topic.strip())
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"used_topics": topics}, f, indent=2)
    return topics
