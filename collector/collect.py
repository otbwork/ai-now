# -*- coding: utf-8 -*-
"""
AI NOW collector

Free-first aggregator for AI product updates, tips, releases, and creator videos.

Sources:
- Official RSS feeds configured per AI
- Google News RSS for supplemental major/known media
- YouTube Data API v3 creator discovery when YT_API_KEY is available
- Optional best-effort RSS feeds for known X/Nitter or TikTok mirrors

The script writes docs/data/feed.json. If every source fails and an existing feed
exists, it keeps the old file to avoid blank deployments.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import requests


ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "data" / "feed.json"
MAX_ITEMS = int(os.getenv("MAX_ITEMS", "120"))
MAX_OFFICIAL_PER_FEED = int(os.getenv("MAX_OFFICIAL_PER_FEED", "20"))
MAX_NEWS_PER_QUERY = int(os.getenv("MAX_NEWS_PER_QUERY", "18"))
MAX_YOUTUBE_ITEMS = int(os.getenv("MAX_YOUTUBE_ITEMS", "60"))
TRANSLATE_TO_JA = os.getenv("TRANSLATE_TO_JA", "1") != "0"
SKIP_UNTRANSLATED_ENGLISH = os.getenv("SKIP_UNTRANSLATED_ENGLISH", "1") != "0"
JAPAN_PRIORITY = os.getenv("JAPAN_PRIORITY", "1") != "0"

YT_API_KEY = os.getenv("YT_API_KEY", "").strip()
MIN_SUBSCRIBERS = int(os.getenv("MIN_SUBSCRIBERS", "30000"))
MIN_VIEWS = int(os.getenv("MIN_VIEWS", "20000"))
MIN_UPLOADS = int(os.getenv("MIN_UPLOADS", "20"))
PUBLISHED_WITHIN_DAYS = int(os.getenv("PUBLISHED_WITHIN_DAYS", "30"))
YT_MAX_SEARCHES_PER_AI = int(os.getenv("YT_MAX_SEARCHES_PER_AI", "2"))

UA = {
    "User-Agent": "Mozilla/5.0 (compatible; AINowBot/1.0; +https://github.com/otbwork/ai-now)"
}


TRACKED_AIS = [
    {
        "id": "claude",
        "name": "Claude / Claude Code",
        "provider": "Anthropic",
        "aliases": ["Claude", "Claude Code", "Anthropic", "クロード", "クラウドコード"],
        "officialRss": [],
        "officialLinks": ["https://www.anthropic.com/news", "https://docs.anthropic.com/"],
    },
    {
        "id": "openai",
        "name": "ChatGPT / GPT / Codex",
        "provider": "OpenAI",
        "aliases": ["ChatGPT", "GPT", "OpenAI", "Codex", "Sora", "チャットGPT", "コーデックス"],
        "officialRss": ["https://openai.com/news/rss.xml"],
        "officialLinks": ["https://openai.com/news/", "https://developers.openai.com/"],
    },
    {
        "id": "gemini",
        "name": "Gemini",
        "provider": "Google / DeepMind",
        "aliases": ["Gemini", "Google AI", "DeepMind", "AI Studio", "ジェミニ"],
        "officialRss": ["https://blog.google/technology/ai/rss/"],
        "officialLinks": ["https://blog.google/technology/ai/", "https://ai.google.dev/"],
    },
    {
        "id": "manus",
        "name": "Manus",
        "provider": "Monica / Manus",
        "aliases": ["Manus", "Manus AI", "マナス"],
        "officialRss": [],
        "officialLinks": ["https://manus.im/"],
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "provider": "DeepSeek",
        "aliases": ["DeepSeek", "DeepSeek R1", "DeepSeek V3", "ディープシーク"],
        "officialRss": [],
        "officialLinks": ["https://www.deepseek.com/", "https://api-docs.deepseek.com/"],
    },
    {
        "id": "grok",
        "name": "Grok",
        "provider": "xAI",
        "aliases": ["Grok", "xAI", "Grok Code", "グロック"],
        "officialRss": [],
        "officialLinks": ["https://x.ai/"],
    },
    {
        "id": "llama",
        "name": "Llama",
        "provider": "Meta",
        "aliases": ["Llama", "Meta AI", "Llama 4", "Llama 5", "ラマ"],
        "officialRss": [],
        "officialLinks": ["https://ai.meta.com/blog/"],
    },
    {
        "id": "mistral",
        "name": "Mistral",
        "provider": "Mistral AI",
        "aliases": ["Mistral", "Le Chat", "Mixtral", "Magistral", "ミストラル"],
        "officialRss": [],
        "officialLinks": ["https://mistral.ai/news/"],
    },
    {
        "id": "kimi",
        "name": "Kimi K3",
        "provider": "Moonshot AI",
        "aliases": ["Kimi K3", "Kimi", "Moonshot AI", "Moonshot", "キミ", "ムーンショット"],
        "officialRss": [],
        "officialLinks": ["https://www.moonshot.ai/", "https://kimi.com/"],
    },
]


MAJOR_MEDIA_RSS = [
    {
        "name": "ITmedia AI+",
        "url": "https://rss.itmedia.co.jp/rss/2.0/aiplus.xml",
        "tier": "major",
        "region": "jp",
    },
    {
        "name": "Impress Watch",
        "url": "https://www.watch.impress.co.jp/data/rss/1.0/ipw/feed.rdf",
        "tier": "major",
        "region": "jp",
    },
    {
        "name": "Publickey",
        "url": "https://www.publickey1.jp/atom.xml",
        "tier": "known",
        "region": "jp",
    },
    {
        "name": "The Decoder",
        "url": "https://the-decoder.com/feed/",
        "tier": "major",
        "region": "global",
    },
    {
        "name": "VentureBeat AI",
        "url": "https://venturebeat.com/category/ai/feed/",
        "tier": "major",
        "region": "global",
    },
    {
        "name": "TechCrunch AI",
        "url": "https://techcrunch.com/category/artificial-intelligence/feed/",
        "tier": "major",
        "region": "global",
    },
]


KNOWN_LINKS = {
    "x": [
        {"label": "OpenAI", "url": "https://x.com/OpenAI", "tier": "known"},
        {"label": "Anthropic", "url": "https://x.com/AnthropicAI", "tier": "known"},
        {"label": "Google AI", "url": "https://x.com/GoogleAI", "tier": "known"},
        {"label": "DeepMind", "url": "https://x.com/GoogleDeepMind", "tier": "known"},
        {"label": "xAI", "url": "https://x.com/xai", "tier": "known"},
        {"label": "Manus", "url": "https://x.com/ManusAI_HQ", "tier": "known"},
    ],
    "tiktok": [
        {"label": "OpenAI", "url": "https://www.tiktok.com/@openai", "tier": "known"},
        {"label": "Google", "url": "https://www.tiktok.com/@google", "tier": "known"},
    ],
}


OPTIONAL_RSS = [
    # Add Nitter or other RSS mirrors here if you have a stable endpoint.
    # Example: {"name": "OpenAI via Nitter", "url": "https://nitter.example/OpenAI/rss", "tier": "known"}
]


OFFICIAL_DOMAINS = {
    "anthropic.com",
    "claude.com",
    "docs.anthropic.com",
    "platform.claude.com",
    "openai.com",
    "chatgpt.com",
    "developers.openai.com",
    "platform.openai.com",
    "google.com",
    "blog.google",
    "deepmind.google",
    "ai.google.dev",
    "manus.im",
    "deepseek.com",
    "api-docs.deepseek.com",
    "x.ai",
    "meta.com",
    "ai.meta.com",
    "mistral.ai",
    "moonshot.ai",
    "moonshot.cn",
    "kimi.com",
    "kimi.moonshot.cn",
}

MAJOR_DOMAINS = {
    "the-decoder.com",
    "venturebeat.com",
    "techcrunch.com",
    "theverge.com",
    "wired.com",
    "arstechnica.com",
    "mit.edu",
    "technologyreview.com",
    "zdnet.com",
    "cnet.com",
    "reuters.com",
    "bloomberg.com",
}

KNOWN_DOMAINS = {
    "itmedia.co.jp",
    "impress.co.jp",
    "publickey1.jp",
    "zenn.dev",
    "qiita.com",
    "note.com",
    "medium.com",
    "towardsdatascience.com",
    "huggingface.co",
    "github.com",
}

LOW_TRUST_HINTS = ("matome", "2ch", "5ch", "まとめ", "blogspot", "livedoor.blog")

TIER_RANK = {"official": 4, "creator": 3, "major": 2, "known": 1, "unknown": 0}
TIER_LABEL_JA = {
    "official": "公式",
    "creator": "実績発信者",
    "major": "大手メディア",
    "known": "既知ソース",
    "unknown": "未確認",
}

TYPE_LABELS = {
    "release": "新機能・リリース",
    "tips": "使い方Tips",
    "compare": "比較",
    "news": "ニュース",
    "video": "動画",
}

TYPE_HINTS = {
    "release": [
        "release",
        "launch",
        "introducing",
        "new model",
        "new feature",
        "available",
        "rollout",
        "version",
        "リリース",
        "公開",
        "新機能",
        "新モデル",
        "アップデート",
        "提供開始",
    ],
    "tips": [
        "how to",
        "tutorial",
        "guide",
        "tips",
        "workflow",
        "prompt",
        "使い方",
        "活用",
        "入門",
        "チュートリアル",
        "プロンプト",
    ],
    "compare": [
        "compare",
        "comparison",
        "vs",
        "benchmark",
        "best ai",
        "比較",
        "ベンチマーク",
        "どっち",
    ],
}

DIFFICULTY_HINTS = {
    "beginner": ["beginner", "intro", "getting started", "入門", "初心者", "はじめて"],
    "advanced": ["advanced", "deep dive", "architecture", "benchmark", "eval", "上級", "検証", "徹底"],
}

JAPAN_SOURCE_HINTS = (
    ".jp",
    "日本",
    "日経",
    "ITmedia",
    "Impress",
    "ASCII",
    "GIGAZINE",
    "Publickey",
    "Qiita",
    "Zenn",
    "note",
    "窓の杜",
    "ケータイ Watch",
    "PC Watch",
    "INTERNET Watch",
)

AGGREGATOR_DOMAINS = {
    "news.google.com",
    "news.yahoo.co.jp",
    "yahoo.co.jp",
}

TITLE_NOISE_PATTERNS = [
    r"\s*-\s*(ITmedia|Yahoo!ニュース|Impress Watch|PC Watch|INTERNET Watch|ケータイ Watch|窓の杜|Publickey|ASCII\.jp|CNET Japan)\s*$",
    r"\s*[（(]\d+/\d+\s*ページ[）)]\s*$",
    r"\s*[（(]画像[）)]\s*$",
    r"\s*[（(][^)）]{0,40}(ITmedia NEWS|Impress Watch|PC Watch|ネットショップ担当者フォーラム)[^)）]*[）)]\s*$",
]

TOPIC_STOPWORDS = {
    "ai",
    "news",
    "ニュース",
    "画像",
    "ページ",
    "発表",
    "公開",
    "提供",
    "開始",
    "可能",
    "利用",
    "対応",
    "日本",
    "日本語",
    "itmedia",
    "yahoo",
    "impress",
}

ACTION_HINTS = (
    "延長",
    "無料",
    "公開",
    "提供",
    "開始",
    "対応",
    "連携",
    "拡大",
    "アップデート",
    "新機能",
    "料金",
    "発売",
    "発表",
    "活用",
    "使い方",
)


ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def clean_text(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def clean_title(title: str) -> str:
    title = clean_text(title)
    changed = True
    while changed:
        changed = False
        for pat in TITLE_NOISE_PATTERNS:
            new_title = re.sub(pat, "", title, flags=re.I).strip()
            if new_title != title:
                title = new_title
                changed = True
    return title


def canonical_url(url: str) -> str:
    url = unwrap_google_news_url(url)
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/+$", "", parsed.path)
    return f"{host}{path}".lower()


def topic_text(title: str) -> str:
    title = clean_title(title).lower()
    title = re.sub(r"https?://\S+", "", title)
    title = re.sub(r"[「」『』【】（）()\[\]{}:：,、。.!！?？/|｜]", " ", title)
    title = re.sub(r"\s+", " ", title).strip()
    return title


def topic_tokens(title: str) -> set[str]:
    tokens = set(re.findall(r"[ぁ-んァ-ヶ一-龠A-Za-z0-9]{2,}", topic_text(title)))
    return {t for t in tokens if t not in TOPIC_STOPWORDS}


def latin_model_tokens(title: str) -> set[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9.+-]*|[0-9]+(?:\.[0-9]+)?", topic_text(title))
    return {t.lower() for t in tokens if t.lower() not in TOPIC_STOPWORDS and len(t) > 1}


def char_bigrams(text: str) -> set[str]:
    compact = re.sub(r"\s+", "", topic_text(text))
    if len(compact) < 2:
        return set()
    return {compact[i : i + 2] for i in range(len(compact) - 1)}


def shared_action_hint(a: str, b: str) -> bool:
    return any(h in a and h in b for h in ACTION_HINTS)


def title_similarity(a: str, b: str) -> float:
    ta = topic_text(a)
    tb = topic_text(b)
    if not ta or not tb:
        return 0.0
    seq = SequenceMatcher(None, ta, tb).ratio()
    aw = topic_tokens(a)
    bw = topic_tokens(b)
    token_score = len(aw & bw) / max(min(len(aw), len(bw)), 1)
    ab = char_bigrams(a)
    bb = char_bigrams(b)
    bigram_score = len(ab & bb) / max(min(len(ab), len(bb)), 1)
    return max(seq, token_score, bigram_score)


def published_day(item: dict) -> dt.date | None:
    raw = item.get("publishedAt", "")
    try:
        return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except Exception:
        return None


def _title_variants(item: dict) -> list[str]:
    """Both the translated title and (when translation happened) the original
    title, so two syndications that were translated slightly differently
    still compare against a common original-language anchor."""
    variants = [v for v in (item.get("title"), item.get("originalTitle")) if v]
    return variants or [""]


def best_title_similarity(a: dict, b: dict) -> float:
    best = 0.0
    for ta in _title_variants(a):
        for tb in _title_variants(b):
            best = max(best, title_similarity(ta, tb))
    return best


def combined_topic_tokens(item: dict) -> set[str]:
    tokens: set[str] = set()
    for t in _title_variants(item):
        tokens |= topic_tokens(t)
    return tokens


def combined_latin_tokens(item: dict) -> set[str]:
    tokens: set[str] = set()
    for t in _title_variants(item):
        tokens |= latin_model_tokens(t)
    return tokens


def is_duplicate_topic(a: dict, b: dict) -> bool:
    if canonical_url(a.get("url", "")) and canonical_url(a.get("url", "")) == canonical_url(b.get("url", "")):
        return True

    a_tags = set(a.get("aiTags") or [])
    b_tags = set(b.get("aiTags") or [])
    if a_tags and b_tags and not (a_tags & b_tags):
        return False

    a_day = published_day(a)
    b_day = published_day(b)
    if a_day and b_day and abs((a_day - b_day).days) > 3:
        return False

    # Compare across translated + original-language variants: two outlets
    # covering the same story often get translated slightly differently,
    # which used to hide obvious duplicates from the pure post-translation
    # comparison.
    sim = best_title_similarity(a, b)
    if sim >= 0.74:
        return True

    aw = combined_topic_tokens(a)
    bw = combined_topic_tokens(b)
    overlap = len(aw & bw)
    min_len = max(min(len(aw), len(bw)), 1)
    if overlap >= 4 and sim >= 0.6:
        return True
    if overlap >= 2 and overlap / min_len >= 0.6 and sim >= 0.55:
        return True

    a_latin = combined_latin_tokens(a)
    b_latin = combined_latin_tokens(b)
    shared_latin = a_latin & b_latin
    same_action = (
        shared_action_hint(a.get("title", ""), b.get("title", ""))
        or shared_action_hint(a.get("originalTitle", ""), b.get("originalTitle", ""))
    )
    if len(shared_latin) >= 2 and same_action and sim >= 0.45:
        return True
    if len(shared_latin) >= 1 and overlap >= 2 and sim >= 0.5:
        return True
    return False


def parse_date(raw: str) -> str:
    if raw:
        try:
            d = parsedate_to_datetime(raw)
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d.astimezone(dt.timezone.utc).isoformat()
        except Exception:
            pass
        try:
            d = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d.astimezone(dt.timezone.utc).isoformat()
        except Exception:
            pass
    return dt.datetime.now(dt.timezone.utc).isoformat()


def http_get(url: str) -> str:
    r = requests.get(url, headers=UA, timeout=25)
    r.raise_for_status()
    return r.text


def http_json(url: str, params: dict) -> dict:
    r = requests.get(url, params=params, headers=UA, timeout=25)
    r.raise_for_status()
    return r.json()


TRANSLATION_CACHE: dict[str, str] = {}


def translate_ja(text: str) -> str:
    """Best-effort free translation. Returns an empty string when translation fails."""
    text = clean_text(text)
    if not text:
        return ""
    if detect_language(text) == "ja":
        return text
    if text in TRANSLATION_CACHE:
        return TRANSLATION_CACHE[text]
    try:
        data = http_json(
            "https://translate.googleapis.com/translate_a/single",
            {
                "client": "gtx",
                "sl": "auto",
                "tl": "ja",
                "dt": "t",
                "q": text[:4500],
            },
        )
        translated = "".join(part[0] for part in data[0] if part and part[0])
        translated = clean_text(translated)
        TRANSLATION_CACHE[text] = translated
        return translated
    except Exception as ex:
        print("translation error:", ex)
        return ""


def _text(el) -> str:
    return el.text.strip() if el is not None and el.text else ""


def parse_rss(xml_text: str) -> list[dict]:
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out

    for item in root.iter("item"):
        out.append(
            {
                "title": _text(item.find("title")),
                "link": _text(item.find("link")),
                "summary": _text(item.find("description")),
                "published": _text(item.find("pubDate")),
                "source": _text(item.find("source")),
                "thumbnail": "",
            }
        )

    for entry in root.iter(f"{ATOM}entry"):
        link = ""
        for lnk in entry.findall(f"{ATOM}link"):
            if lnk.get("rel", "alternate") == "alternate" or not link:
                link = lnk.get("href", "")
        thumb = ""
        media_thumb = entry.find(f"{MEDIA}thumbnail")
        if media_thumb is not None:
            thumb = media_thumb.get("url", "")
        out.append(
            {
                "title": _text(entry.find(f"{ATOM}title")),
                "link": link,
                "summary": _text(entry.find(f"{MEDIA}group/{MEDIA}description"))
                or _text(entry.find(f"{ATOM}summary")),
                "published": _text(entry.find(f"{ATOM}published"))
                or _text(entry.find(f"{ATOM}updated")),
                "source": _text(entry.find(f"{ATOM}author/{ATOM}name")),
                "thumbnail": thumb,
            }
        )
    return out


def domain_of(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def base_domain(host: str) -> str:
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "or", "ne", "go", "ac"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def unwrap_google_news_url(url: str) -> str:
    try:
        q = parse_qs(urlparse(url).query)
        if "url" in q:
            return unquote(q["url"][0])
    except Exception:
        pass
    return url


def compile_alias(alias: str) -> re.Pattern:
    escaped = re.escape(alias)
    if re.fullmatch(r"[A-Za-z0-9 .+-]+", alias):
        # Avoid matching "gpt" inside longer alphanumeric strings.
        escaped = escaped.replace(r"\ ", r"\s+")
        return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.I)
    return re.compile(rf"(?<![ァ-ヶー一-龠A-Za-z0-9]){escaped}(?![ァ-ヶー一-龠A-Za-z0-9])", re.I)


for ai in TRACKED_AIS:
    ai["_patterns"] = [compile_alias(a) for a in ai["aliases"]]


def tag_ais(title: str, summary: str = "", source: str = "") -> list[str]:
    hay = f"{title} {summary} {source}"
    tags = []
    for ai in TRACKED_AIS:
        if any(p.search(hay) for p in ai["_patterns"]):
            tags.append(ai["id"])
    return tags


def detect_type(title: str, summary: str = "", default: str = "news") -> str:
    text = f"{title} {summary}".lower()
    for typ, hints in TYPE_HINTS.items():
        if any(h.lower() in text for h in hints):
            return typ
    return default


def detect_language(title: str, summary: str = "") -> str:
    text = f"{title} {summary}"
    ja = len(re.findall(r"[ぁ-んァ-ヶ一-龠]", text))
    en = len(re.findall(r"[A-Za-z]", text))
    if ja and ja >= en * 0.2:
        return "ja"
    return "en"


def source_region(url: str, source: str = "", title: str = "", summary: str = "") -> str:
    host = domain_of(url)
    hay = f"{host} {source} {title} {summary}"
    if detect_language(title, summary) == "ja":
        return "jp"
    if any(h.lower() in hay.lower() for h in JAPAN_SOURCE_HINTS):
        return "jp"
    return "global"


def detect_difficulty(title: str, summary: str = "") -> str:
    text = f"{title} {summary}".lower()
    for level, hints in DIFFICULTY_HINTS.items():
        if any(h in text for h in hints):
            return level
    return "general"


def classify_tier(url: str, source_kind: str = "news", configured_tier: str | None = None) -> str:
    if configured_tier:
        return configured_tier
    if source_kind == "official":
        return "official"
    if source_kind == "creator":
        return "creator"
    host = domain_of(url)
    bd = base_domain(host)
    if host in OFFICIAL_DOMAINS or bd in OFFICIAL_DOMAINS:
        return "official"
    if bd in MAJOR_DOMAINS or host in MAJOR_DOMAINS:
        return "major"
    if bd in KNOWN_DOMAINS or host in KNOWN_DOMAINS:
        return "known"
    if any(h in host for h in LOW_TRUST_HINTS):
        return "unknown"
    return "unknown"


def credibility(item: dict) -> dict:
    tier = item.get("tier", "unknown")
    base = {"official": 96, "creator": 82, "major": 74, "known": 58, "unknown": 38}[tier]
    if item.get("sourceRegion") == "jp":
        base += 6
    if item.get("type") == "release" and tier == "official":
        base = 100
    if item.get("engagementScore") and tier == "creator":
        base = min(92, base + int(item["engagementScore"] / 20))
    warning = None
    if tier == "unknown":
        warning = "未確認ソースです。重要な内容は公式情報で確認してください"
    return {"score": max(0, min(100, base)), "tier": tier, "tierLabel": TIER_LABEL_JA[tier], "warning": warning}


def normalize_item(item: dict) -> dict | None:
    if not item.get("url") or not item.get("title"):
        return None
    original_title = clean_title(item.get("title", ""))
    original_summary = clean_text(item.get("summary", ""))[:260]
    original_language = detect_language(original_title, original_summary)
    if TRANSLATE_TO_JA and original_language != "ja":
        translated_title = translate_ja(original_title)
        translated_summary = translate_ja(original_summary) if original_summary else ""
        if not translated_title and SKIP_UNTRANSLATED_ENGLISH:
            return None
        item["originalTitle"] = original_title
        if original_summary:
            item["originalSummary"] = original_summary
        item["title"] = translated_title or original_title
        item["summary"] = translated_summary or ""
        item["translated"] = bool(translated_title)
    else:
        item["title"] = original_title
        item["summary"] = original_summary
        item["translated"] = False
    item["publishedAt"] = parse_date(item.get("publishedAt", ""))
    item["title"] = clean_title(item.get("title", ""))
    item["aiTags"] = item.get("aiTags") or tag_ais(item["title"], item["summary"], item.get("source", ""))
    item["type"] = item.get("type") or detect_type(item["title"], item["summary"])
    item["language"] = "ja"
    item["sourceLanguage"] = original_language
    item["sourceRegion"] = item.get("sourceRegion") or source_region(item["url"], item.get("source", ""), original_title, original_summary)
    item["difficulty"] = item.get("difficulty") or detect_difficulty(item["title"], item["summary"])
    item["credibility"] = credibility(item)
    item["id"] = hashlib.sha1(item["url"].encode("utf-8")).hexdigest()[:12]
    item.pop("tier", None)
    return item


def fetch_official_rss() -> list[dict]:
    items = []
    for ai in TRACKED_AIS:
        for rss_url in ai.get("officialRss", []):
            try:
                entries = parse_rss(http_get(rss_url))
            except Exception as ex:
                print("official rss error:", ai["id"], rss_url, ex)
                continue
            for e in entries[:MAX_OFFICIAL_PER_FEED]:
                link = e.get("link", "")
                items.append(
                    {
                        "type": detect_type(e.get("title", ""), e.get("summary", ""), "release"),
                        "title": e.get("title", ""),
                        "summary": e.get("summary", ""),
                        "url": link,
                        "source": f"{ai['provider']} Official",
                        "sourceUrl": rss_url,
                        "publishedAt": e.get("published", ""),
                        "thumbnail": e.get("thumbnail") or "",
                        "aiTags": [ai["id"]],
                        "tier": "official",
                    }
                )
    return items


def fetch_google_news() -> list[dict]:
    items = []
    queries = []
    for ai in TRACKED_AIS:
        main = ai["name"].split("/")[0].strip()
        queries.append(f'"{main}" AI 使い方 OR 活用 OR 新機能 OR アップデート')
        queries.append(f'"{ai["provider"]}" AI 日本語 OR 使い方 OR 料金 OR 比較')
        queries.append(f'"{main}" site:itmedia.co.jp OR site:impress.co.jp OR site:publickey1.jp OR site:zenn.dev OR site:qiita.com')
        queries.append(f'"{main}" AI new feature OR tutorial')
    seen_queries = []
    for q in queries:
        if q not in seen_queries:
            seen_queries.append(q)

    for query in seen_queries:
        rss = "https://news.google.com/rss/search?q=" + quote(query) + "&hl=ja&gl=JP&ceid=JP:ja"
        try:
            entries = parse_rss(http_get(rss))
        except Exception as ex:
            print("google news error:", query, ex)
            continue
        for e in entries[:MAX_NEWS_PER_QUERY]:
            link = unwrap_google_news_url(e.get("link", ""))
            title = clean_text(e.get("title", ""))
            source = e.get("source", "")
            if not source and " - " in title:
                title, source = title.rsplit(" - ", 1)
            tags = tag_ais(title, e.get("summary", ""), source)
            if not tags:
                continue
            items.append(
                {
                    "type": detect_type(title, e.get("summary", "")),
                    "title": title,
                    "summary": e.get("summary", ""),
                    "url": link,
                    "source": source or domain_of(link),
                    "publishedAt": e.get("published", ""),
                    "aiTags": tags,
                    "sourceRegion": source_region(link, source, title, e.get("summary", "")),
                    "tier": classify_tier(link),
                }
            )
    return items


def fetch_major_media() -> list[dict]:
    items = []
    for src in MAJOR_MEDIA_RSS:
        try:
            entries = parse_rss(http_get(src["url"]))
        except Exception as ex:
            print("major media error:", src["name"], ex)
            continue
        for e in entries[:MAX_NEWS_PER_QUERY]:
            tags = tag_ais(e.get("title", ""), e.get("summary", ""), src["name"])
            if not tags:
                continue
            items.append(
                {
                    "type": detect_type(e.get("title", ""), e.get("summary", "")),
                    "title": e.get("title", ""),
                    "summary": e.get("summary", ""),
                    "url": e.get("link", ""),
                    "source": src["name"],
                    "sourceUrl": src["url"],
                    "publishedAt": e.get("published", ""),
                    "aiTags": tags,
                    "sourceRegion": src.get("region") or source_region(e.get("link", ""), src["name"], e.get("title", ""), e.get("summary", "")),
                    "tier": src.get("tier", "major"),
                }
            )
    return items


def fetch_optional_rss() -> list[dict]:
    items = []
    for src in OPTIONAL_RSS:
        try:
            entries = parse_rss(http_get(src["url"]))
        except Exception as ex:
            print("optional rss error:", src["name"], ex)
            continue
        for e in entries[:MAX_NEWS_PER_QUERY]:
            tags = tag_ais(e.get("title", ""), e.get("summary", ""), src["name"])
            if not tags:
                continue
            items.append(
                {
                    "type": detect_type(e.get("title", ""), e.get("summary", "")),
                    "title": e.get("title", ""),
                    "summary": e.get("summary", ""),
                    "url": e.get("link", ""),
                    "source": src["name"],
                    "sourceUrl": src["url"],
                    "publishedAt": e.get("published", ""),
                    "aiTags": tags,
                    "tier": src.get("tier", "known"),
                }
            )
    return items


def yt_search_queries(ai: dict) -> list[str]:
    base = ai["aliases"][0]
    return [
        f"{base} AI 使い方 日本語",
        f"{base} 新機能 解説",
        f"{base} 活用 仕事効率化",
        f"{base} AI tutorial tips",
    ][:YT_MAX_SEARCHES_PER_AI]


def iso_days_ago(days: int) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).isoformat().replace("+00:00", "Z")


def yt_video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def yt_thumb(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


def engagement_score(views: int, likes: int, subscribers: int) -> int:
    raw = (views / max(MIN_VIEWS, 1)) * 45 + (likes / max(views, 1)) * 2500 + (subscribers / max(MIN_SUBSCRIBERS, 1)) * 25
    return int(max(0, min(100, raw)))


def fetch_youtube_discovery() -> tuple[list[dict], list[dict]]:
    if not YT_API_KEY:
        print("YT_API_KEY not set; skipping YouTube creator discovery")
        return [], []

    video_ids = []
    video_ai = {}
    for ai in TRACKED_AIS:
        for q in yt_search_queries(ai):
            try:
                data = http_json(
                    "https://www.googleapis.com/youtube/v3/search",
                    {
                        "part": "snippet",
                        "type": "video",
                        "order": "date",
                        "maxResults": 12,
                        "q": q,
                        "regionCode": "JP",
                        "relevanceLanguage": "ja",
                        "publishedAfter": iso_days_ago(PUBLISHED_WITHIN_DAYS),
                        "key": YT_API_KEY,
                    },
                )
            except Exception as ex:
                print("youtube search error:", q, ex)
                continue
            for row in data.get("items", []):
                vid = row.get("id", {}).get("videoId")
                if vid and vid not in video_ids:
                    video_ids.append(vid)
                    video_ai[vid] = {ai["id"]}
                elif vid:
                    video_ai[vid].add(ai["id"])

    if not video_ids:
        return [], []

    videos = []
    for i in range(0, len(video_ids), 50):
        ids = video_ids[i : i + 50]
        data = http_json(
            "https://www.googleapis.com/youtube/v3/videos",
            {"part": "snippet,statistics", "id": ",".join(ids), "key": YT_API_KEY},
        )
        videos.extend(data.get("items", []))

    channel_ids = sorted({v.get("snippet", {}).get("channelId", "") for v in videos if v.get("snippet", {}).get("channelId")})
    channels_by_id = {}
    for i in range(0, len(channel_ids), 50):
        ids = channel_ids[i : i + 50]
        data = http_json(
            "https://www.googleapis.com/youtube/v3/channels",
            {"part": "snippet,statistics", "id": ",".join(ids), "key": YT_API_KEY},
        )
        for ch in data.get("items", []):
            channels_by_id[ch["id"]] = ch

    items = []
    creators = {}
    for v in videos:
        sn = v.get("snippet", {})
        st = v.get("statistics", {})
        ch = channels_by_id.get(sn.get("channelId", ""), {})
        ch_st = ch.get("statistics", {})
        views = int(st.get("viewCount", 0) or 0)
        likes = int(st.get("likeCount", 0) or 0)
        subscribers = int(ch_st.get("subscriberCount", 0) or 0)
        uploads = int(ch_st.get("videoCount", 0) or 0)
        if subscribers < MIN_SUBSCRIBERS or views < MIN_VIEWS or uploads < MIN_UPLOADS:
            continue
        vid = v["id"]
        ai_tags = sorted(video_ai.get(vid, set()))
        if not ai_tags:
            ai_tags = tag_ais(sn.get("title", ""), sn.get("description", ""), sn.get("channelTitle", ""))
        score = engagement_score(views, likes, subscribers)
        region = source_region(yt_video_url(vid), sn.get("channelTitle", ""), sn.get("title", ""), sn.get("description", ""))
        if JAPAN_PRIORITY and region != "jp":
            continue
        channel_url = f"https://www.youtube.com/channel/{sn.get('channelId')}"
        creators[sn.get("channelId")] = {
            "id": sn.get("channelId"),
            "name": sn.get("channelTitle", "YouTube Creator"),
            "url": channel_url,
            "subscriberCount": subscribers,
            "videoCount": uploads,
            "tier": "creator",
            "sourceRegion": region,
            "aiTags": sorted(set(creators.get(sn.get("channelId"), {}).get("aiTags", [])) | set(ai_tags)),
        }
        items.append(
            {
                "type": "video",
                "title": sn.get("title", ""),
                "summary": sn.get("description", "")[:260],
                "url": yt_video_url(vid),
                "thumbnail": yt_thumb(vid),
                "source": sn.get("channelTitle", "YouTube"),
                "sourceId": sn.get("channelId", ""),
                "sourceUrl": channel_url,
                "publishedAt": sn.get("publishedAt", ""),
                "aiTags": ai_tags,
                "tier": "creator",
                "sourceRegion": region,
                "metrics": {
                    "views": views,
                    "likes": likes,
                    "subscriberCount": subscribers,
                    "videoCount": uploads,
                },
                "engagementScore": score,
            }
        )

    items.sort(key=lambda x: (x.get("engagementScore", 0), x.get("publishedAt", "")), reverse=True)
    return items[:MAX_YOUTUBE_ITEMS], sorted(creators.values(), key=lambda c: c["subscriberCount"], reverse=True)


def dedupe(items: list[dict]) -> list[dict]:
    seen = {}
    for it in items:
        url_key = canonical_url(it.get("url", ""))
        title_key = re.sub(r"\W+", "", topic_text(it.get("title", "")))[:54]
        key = url_key or title_key
        if not key:
            continue
        if key not in seen:
            seen[key] = it
            continue
        old = seen[key]
        if should_replace_duplicate(old, it):
            seen[key] = it
    return list(seen.values())


def duplicate_rank(item: dict) -> tuple:
    tier = item.get("tier") or item.get("credibility", {}).get("tier", "unknown")
    host = domain_of(item.get("url", ""))
    is_aggregator = host in AGGREGATOR_DOMAINS or base_domain(host) in AGGREGATOR_DOMAINS
    summary_len = len(item.get("summary", ""))
    return (
        TIER_RANK.get(tier, 0),
        1 if item.get("sourceRegion") == "jp" else 0,
        1 if item.get("sourceLanguage") == "ja" or detect_language(item.get("title", ""), item.get("summary", "")) == "ja" else 0,
        0 if is_aggregator else 1,
        1 if item.get("thumbnail") else 0,
        min(summary_len, 260),
        item.get("publishedAt", ""),
    )


def should_replace_duplicate(old: dict, new: dict) -> bool:
    return duplicate_rank(new) > duplicate_rank(old)


def merge_duplicate_metadata(target: dict, duplicate: dict) -> None:
    related = target.setdefault("relatedSources", [])
    entry = {
        "source": duplicate.get("source", ""),
        "url": duplicate.get("url", ""),
        "title": duplicate.get("title", ""),
    }
    if entry["url"] and all(r.get("url") != entry["url"] for r in related):
        related.append(entry)
    target["aiTags"] = sorted(set(target.get("aiTags") or []) | set(duplicate.get("aiTags") or []))
    if duplicate.get("type") == "release" and target.get("type") != "release":
        target["type"] = "release"
    if duplicate.get("engagementScore", 0) > target.get("engagementScore", 0):
        target["engagementScore"] = duplicate["engagementScore"]
    if duplicate.get("metrics") and not target.get("metrics"):
        target["metrics"] = duplicate["metrics"]


def dedupe_topics(items: list[dict]) -> list[dict]:
    chosen: list[dict] = []
    for item in items:
        match_index = None
        for idx, existing in enumerate(chosen):
            if is_duplicate_topic(existing, item):
                match_index = idx
                break
        if match_index is None:
            chosen.append(item)
            continue

        existing = chosen[match_index]
        if should_replace_duplicate(existing, item):
            merge_duplicate_metadata(item, existing)
            chosen[match_index] = item
        else:
            merge_duplicate_metadata(existing, item)

    for item in chosen:
        if item.get("relatedSources"):
            item["relatedSources"] = item["relatedSources"][:5]
            item["duplicateCount"] = len(item["relatedSources"])
        else:
            item.pop("relatedSources", None)
            item.pop("duplicateCount", None)
    return chosen


def cross_reference(items: list[dict]) -> None:
    for it in items:
        words = set(re.findall(r"[ぁ-んァ-ヶ一-龠A-Za-z0-9]{3,}", it.get("title", "")))
        it["_words"] = words
    for i, a in enumerate(items):
        corroborations = 0
        for j, b in enumerate(items):
            if i == j:
                continue
            if a.get("aiTags") and b.get("aiTags") and not (set(a["aiTags"]) & set(b["aiTags"])):
                continue
            if len(a["_words"] & b["_words"]) >= 3:
                corroborations += 1
        a["corroborations"] = corroborations


def build() -> None:
    load_dotenv()
    global YT_API_KEY
    YT_API_KEY = os.getenv("YT_API_KEY", "").strip()

    raw = []
    creators = []
    for label, fn in [
        ("official", fetch_official_rss),
        ("google_news", fetch_google_news),
        ("major_media", fetch_major_media),
        ("optional_rss", fetch_optional_rss),
    ]:
        try:
            got = fn()
            print(f"{label}: {len(got)}")
            raw.extend(got)
        except Exception as ex:
            print(f"{label} error:", ex)

    try:
        yt_items, creators = fetch_youtube_discovery()
        print(f"youtube creator items: {len(yt_items)}")
        raw.extend(yt_items)
    except Exception as ex:
        print("youtube discovery error:", ex)

    normalized = []
    for it in dedupe(raw):
        n = normalize_item(it)
        if n:
            normalized.append(n)
    before_topic_dedupe = len(normalized)
    normalized = dedupe_topics(normalized)
    print(f"topic dedupe: {before_topic_dedupe} -> {len(normalized)}")

    cross_reference(normalized)
    for it in normalized:
        cred = it["credibility"]
        if it.get("corroborations", 0):
            cred["score"] = min(100, cred["score"] + min(10, it["corroborations"] * 3))
            if cred.get("warning") and it["corroborations"] >= 2:
                cred["warning"] = None
        it.pop("_words", None)
        it.pop("corroborations", None)
        if not it.get("thumbnail"):
            it.pop("thumbnail", None)

    normalized.sort(
        key=lambda x: (
            1 if x.get("sourceRegion") == "jp" else 0,
            1 if x.get("sourceLanguage") == "ja" else 0,
            x.get("publishedAt", ""),
            x.get("engagementScore", 0),
            x.get("credibility", {}).get("score", 0),
        ),
        reverse=True,
    )
    normalized = normalized[:MAX_ITEMS]

    if not normalized and OUT_PATH.exists():
        print("collected 0 items; keeping existing feed.json")
        return

    payload = {
        "site": "AI NOW",
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "count": len(normalized),
        "sample": False,
        "collector": {
            "youtube": "enabled" if YT_API_KEY else "disabled",
            "minSubscribers": MIN_SUBSCRIBERS,
            "minViews": MIN_VIEWS,
            "minUploads": MIN_UPLOADS,
            "publishedWithinDays": PUBLISHED_WITHIN_DAYS,
        },
        "ais": [
            {k: v for k, v in ai.items() if not k.startswith("_")}
            for ai in TRACKED_AIS
        ],
        "creators": creators,
        "knownLinks": KNOWN_LINKS,
        "items": normalized,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(normalized)} items -> {OUT_PATH}")


if __name__ == "__main__":
    try:
        build()
    except KeyboardInterrupt:
        sys.exit(130)
