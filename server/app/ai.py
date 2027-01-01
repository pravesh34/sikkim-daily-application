"""Multi-provider pure-HTTP AI pipeline with strict JSON validation & hallucination guardrails.

Fallback order (only configured providers are tried):
  Groq -> Gemini -> OpenRouter -> NVIDIA

Falls back cleanly to deterministic rule-based extraction whenever AI keys are unset
or all providers fail / cool down. Zero heavy SDK dependencies (uses httpx only).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any

import httpx

from app.config import AppConfig
from app.models import CATEGORIES, DISTRICTS, PRIORITIES, RawItem, StoryAnalysis, default_highlight_words

DEFAULT_CHAIN = (
    ("groq", "llama-3.3-70b-versatile"),
    ("gemini", "gemini-2.0-flash"),
    ("openrouter", "meta-llama/llama-3.3-70b-instruct:free"),
    ("nvidia", "meta/llama-3.1-70b-instruct"),
)

COOLDOWN_SECONDS = 300
NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def is_sikkim_relevant(title: str, excerpt: str, cfg: AppConfig) -> bool:
    if not cfg.required_any:
        return True
    hay = f"{title} {excerpt}".lower()
    return any(term in hay for term in cfg.required_any)


def detect_district(text: str, cfg: AppConfig, default: str = "") -> str:
    low = text.lower()
    for district, terms in cfg.districts.items():
        if any(term in low for term in terms):
            return district
    return default if default in DISTRICTS else "Sikkim"


def detect_category(text: str, cfg: AppConfig, default: str = "") -> str:
    low = text.lower()
    for cat in ("Breaking", "Roads", "Weather", "Notice", "Update"):
        terms = cfg.categories.get(cat) or []
        if any(term in low for term in terms):
            return cat
    return default if default in CATEGORIES else "Update"


def rule_based_analysis(item: RawItem, cfg: AppConfig) -> StoryAnalysis:
    combined = f"{item.title} {item.excerpt}"
    category = detect_category(combined, cfg, item.default_category)
    district = detect_district(combined, cfg, item.default_district)
    headline = re.sub(r"\s+", " ", item.title).strip()
    if len(headline) > 110:
        headline = headline[:107].rstrip(" ,;:-") + "…"
    summary = ""
    if item.excerpt:
        sents = re.split(r"(?<=[.!?])\s+", item.excerpt.strip())
        summary = " ".join(sents[:2]).strip()
        if len(summary) > 190:
            summary = summary[:187].rstrip(" ,;:") + "…"
    priority = "high" if category in {"Breaking", "Roads"} else "medium"
    if category == "Weather" and any(w in combined.lower() for w in ("red warning", "orange warning", "cloudburst")):
        priority = "high"
    unconfirmed = item.trust_tier != "official"
    return StoryAnalysis(
        headline=headline,
        summary=summary,
        category=category,
        district=district,
        priority=priority,
        highlight_words=default_highlight_words(headline),
        unconfirmed=unconfirmed,
        used_ai=False,
        ai_model="rules",
    )


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def validate_ai_analysis(data: dict[str, Any], source_text: str) -> tuple[dict[str, Any] | None, str]:
    """Validate schema AND guard against hallucinated numbers not present in source text."""
    headline = str(data.get("headline") or "").strip()
    summary = str(data.get("summary") or "").strip()
    category = str(data.get("category") or "").strip().title()
    district = str(data.get("district") or "").strip().title()
    priority = str(data.get("priority") or "medium").strip().lower()

    if len(headline) < 10 or len(headline) > 130:
        return None, "headline_length"
    if len(summary) > 220:
        summary = summary[:217].rstrip(" ,;:") + "…"
    if category not in CATEGORIES:
        return None, "invalid_category"
    if district not in DISTRICTS:
        district = "Sikkim"
    if priority not in PRIORITIES:
        priority = "medium"

    # Guardrail: every numeric figure (2+ digits, or decimals) in headline/summary must appear in source
    source_nums = set(NUM_RE.findall(source_text))
    for num in NUM_RE.findall(f"{headline} {summary}"):
        if (len(num) >= 2 or "." in num) and num not in source_nums:
            return None, f"hallucinated_number:{num}"

    hl_words = data.get("highlight_words")
    word_count = len(headline.split())
    if isinstance(hl_words, int) and 0 <= hl_words <= min(5, max(0, word_count - 1)):
        highlight = hl_words
    else:
        highlight = default_highlight_words(headline)

    return {
        "headline": headline,
        "summary": summary,
        "category": category,
        "district": district,
        "priority": priority,
        "highlight_words": highlight,
    }, ""


class AiRouter:
    """Thread-safe multi-provider HTTP router with cooldowns and retry hints."""

    def __init__(self, chain: list[tuple[str, str]] | None = None):
        self._lock = threading.Lock()
        self._cooldowns: dict[str, float] = {}
        self.last_status: list[dict[str, Any]] = []
        self.chain = chain if chain is not None else self._build_chain()

    @staticmethod
    def _build_chain() -> list[tuple[str, str]]:
        override = os.environ.get("AI_MODELS", "").strip()
        if override:
            out: list[tuple[str, str]] = []
            for part in override.split(","):
                if ":" in part:
                    prov, model = part.split(":", 1)
                    prov, model = prov.strip().lower(), model.strip()
                    if prov and model:
                        out.append((prov, model))
            if out:
                return out
        return list(DEFAULT_CHAIN)

    @staticmethod
    def _api_key(provider: str) -> str:
        return {
            "groq": os.environ.get("GROQ_API_KEY", "").strip(),
            "gemini": os.environ.get("GEMINI_API_KEY", "").strip(),
            "openrouter": os.environ.get("OPENROUTER_API_KEY", "").strip(),
            "nvidia": os.environ.get("NVIDIA_API_KEY", "").strip(),
        }.get(provider, "")

    def available_providers(self) -> list[dict[str, Any]]:
        now = time.time()
        out = []
        with self._lock:
            for prov, model in self.chain:
                key_set = bool(self._api_key(prov))
                until = self._cooldowns.get(f"{prov}:{model}", 0.0)
                out.append(
                    {
                        "provider": prov,
                        "model": model,
                        "configured": key_set,
                        "cooldown_seconds": max(0, int(until - now)) if until > now else 0,
                    }
                )
        return out

    def _call_provider(self, client: httpx.Client, provider: str, model: str, system: str, user: str) -> str:
        key = self._api_key(provider)
        if not key:
            raise RuntimeError("unconfigured")

        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            body = {
                "contents": [{"parts": [{"text": f"{system}\n\n{user}"}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }
            resp = client.post(url, json=body, timeout=20.0)
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]

        endpoint = {
            "groq": "https://api.groq.com/openai/v1/chat/completions",
            "openrouter": "https://openrouter.ai/api/v1/chat/completions",
            "nvidia": "https://integrate.api.nvidia.com/v1/chat/completions",
        }[provider]
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        body = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        resp = client.post(endpoint, headers=headers, json=body, timeout=20.0)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def _generate_json(self, client: httpx.Client, system: str, user: str, validator) -> tuple[dict | None, str]:
        now = time.time()
        attempts: list[dict[str, Any]] = []
        for prov, model in self.chain:
            if not self._api_key(prov):
                continue
            tag = f"{prov}:{model}"
            with self._lock:
                if self._cooldowns.get(tag, 0.0) > now:
                    attempts.append({"model": tag, "status": "cooldown"})
                    continue
            prompt = user
            for tries in range(2):
                try:
                    raw = self._call_provider(client, prov, model, system, prompt)
                    parsed = _extract_json_object(raw)
                    if not parsed:
                        err = "not_json"
                    else:
                        valid, err = validator(parsed)
                        if valid is not None:
                            attempts.append({"model": tag, "status": "ok"})
                            self.last_status = attempts
                            return valid, tag
                    if tries == 0:
                        prompt = f"{user}\n\nFix error ({err}). Return ONLY valid JSON matching the schema."
                        continue
                    attempts.append({"model": tag, "status": f"rejected:{err}"})
                except Exception as exc:
                    with self._lock:
                        self._cooldowns[tag] = time.time() + COOLDOWN_SECONDS
                    attempts.append({"model": tag, "status": f"error:{type(exc).__name__}"})
                    break
        self.last_status = attempts
        return None, ""

    def analyze_story(self, client: httpx.Client, item: RawItem, cfg: AppConfig) -> StoryAnalysis:
        baseline = rule_based_analysis(item, cfg)
        if not cfg.enable_ai or not any(self._api_key(p) for p, _ in self.chain):
            return baseline

        source_text = f"{item.title}\n{item.excerpt}".strip()
        system = (
            "You are the news editor for The Sikkim Daily. "
            "Rewrite strictly from the provided source text without inventing facts, dates, or numbers. "
            "Return ONLY a JSON object with keys: "
            "headline (crisp, max 12 words, no clickbait), "
            "summary (1-2 short factual sentences, max 180 chars), "
            "category (one of Breaking, Roads, Weather, Notice, Update), "
            "district (one of Gangtok, Mangan, Namchi, Gyalshing, Pakyong, Soreng, Sikkim), "
            "priority (high, medium, or low), "
            "highlight_words (integer 2-4 opening words to highlight in yellow)."
        )
        user = f"Source: {item.source_name} ({item.trust_tier})\nText:\n{source_text}"
        valid, tag = self._generate_json(
            client, system, user, lambda d: validate_ai_analysis(d, source_text)
        )
        if not valid:
            return baseline
        return StoryAnalysis(
            headline=valid["headline"],
            summary=valid["summary"],
            category=valid["category"],
            district=valid["district"],
            priority=valid["priority"],
            highlight_words=valid["highlight_words"],
            unconfirmed=baseline.unconfirmed,
            used_ai=True,
            ai_model=tag,
        )

    def check_duplicate(
        self, client: httpx.Client, candidate_title: str, existing_story: dict, cfg: AppConfig
    ) -> str:
        """Ask AI whether two similar stories are the same event, an update, or distinct."""
        if not cfg.enable_ai or not cfg.ai_dedup_check or not any(self._api_key(p) for p, _ in self.chain):
            return "same"
        system = (
            'Compare two Sikkim news headlines. Return ONLY JSON: {"relation":"same"|"update"|"different"}. '
            '"same" = duplicate report of the same event; "update" = new development in the same event; '
            '"different" = unrelated events.'
        )
        user = f"Existing: {existing_story.get('headline', '')}\nNew: {candidate_title}"

        def _val(d: dict[str, Any]):
            rel = str(d.get("relation") or "").lower().strip()
            return ({"relation": rel}, "") if rel in {"same", "update", "different"} else (None, "bad_relation")

        res, _ = self._generate_json(client, system, user, _val)
        return res["relation"] if res else "same"
