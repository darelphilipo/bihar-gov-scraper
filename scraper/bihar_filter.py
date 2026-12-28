"""Strict Bihar-only relevance filter for English and Hindi government documents."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from .models import DocumentRecord

DEFAULT_KEYWORDS_PATH = Path(__file__).resolve().parent.parent / "config" / "bihar_keywords.yaml"


class BiharRelevanceFilter:
    """Scores and filters scraped items so only Bihar-related content is retained.

    Sources whose group is inherently Bihar-only (`bihar_departments`, `bihar_apex`,
    `bihar_districts`) pass automatically while still receiving district tagging and
    matched-term metadata. Central-government sources (`central_gov`) must meet
    `min_score` and pass ambiguous-term checks (e.g., Aurangabad in Maharashtra vs Bihar).
    """

    BIHAR_NATIVE_GROUPS = frozenset({"bihar_departments", "bihar_apex", "bihar_districts"})

    def __init__(self, keywords_path: Path | str = DEFAULT_KEYWORDS_PATH) -> None:
        raw = yaml.safe_load(Path(keywords_path).read_text(encoding="utf-8")) or {}
        self.state_terms_en: list[str] = [t.lower() for t in raw.get("state_terms_en", [])]
        self.state_terms_hi: list[str] = list(raw.get("state_terms_hi", []))
        self.landmarks: list[str] = [t.lower() for t in raw.get("landmarks_and_institutions", [])]
        self.districts: list[dict[str, Any]] = raw.get("districts", [])
        self.negative_ambiguous: dict[str, list[str]] = {
            k.lower(): [v.lower() for v in vals]
            for k, vals in (raw.get("negative_context_for_ambiguous", {}) or {}).items()
        }

        # Precompile ASCII word-boundary patterns for reliable English matching
        self._state_en_patterns = [
            (term, re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", re.IGNORECASE))
            for term in self.state_terms_en
        ]
        self._landmark_patterns = [
            (term, re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", re.IGNORECASE))
            for term in self.landmarks
        ]
        self._district_entries: list[dict[str, Any]] = []
        for entry in self.districts:
            en = entry["en"]
            en_lower = en.lower()
            hi = entry.get("hi", "")
            aliases = entry.get("aliases", [])
            ascii_terms = [en_lower] + [a.lower() for a in aliases if a.isascii()]
            hi_terms = ([hi] if hi else []) + [a for a in aliases if not a.isascii()]
            self._district_entries.append(
                {
                    "name": en,
                    "ambiguous": bool(entry.get("ambiguous", False)),
                    "ascii_patterns": [
                        (t, re.compile(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", re.IGNORECASE))
                        for t in ascii_terms
                    ],
                    "hi_terms": hi_terms,
                }
            )

    def evaluate(
        self,
        title: str,
        summary: str = "",
        body_text: str = "",
        url: str = "",
        source_group: str = "",
        default_district: str = "",
    ) -> tuple[bool, int, list[str], str]:
        """Return (is_bihar_related, score, matched_terms, inferred_district)."""
        combined = " ".join(part for part in (title, summary, body_text, url) if part)
        combined_lower = combined.lower()
        score = 0
        matched: list[str] = []
        seen_terms: set[str] = set()
        inferred_districts: list[str] = []

        def add_match(label: str, weight: int) -> None:
            nonlocal score
            key = label.lower()
            if key not in seen_terms:
                seen_terms.add(key)
                matched.append(label)
                score += weight

        # 1. Strong state-level English cues
        for term, pat in self._state_en_patterns:
            if pat.search(combined):
                weight = 5 if term in {"bihar", "govt of bihar", "government of bihar", "bihar government"} else 4
                add_match(term, weight)

        # 2. Strong state-level Hindi/Devanagari cues
        for term in self.state_terms_hi:
            if term in combined:
                weight = 5 if term in {"बिहार", "बिहार सरकार"} else 4
                add_match(term, weight)

        # 3. Landmarks / institutions / rivers
        for term, pat in self._landmark_patterns:
            if pat.search(combined):
                add_match(term, 3)

        # 4. Bihar districts (38 official districts)
        ambiguous_hits: list[str] = []
        for d in self._district_entries:
            hit = False
            hit_label = ""
            for term, pat in d["ascii_patterns"]:
                if pat.search(combined):
                    hit = True
                    hit_label = term
                    break
            if not hit:
                for hterm in d["hi_terms"]:
                    if hterm in combined:
                        hit = True
                        hit_label = hterm
                        break
            if hit:
                if d["ambiguous"]:
                    neg_terms = self.negative_ambiguous.get(d["name"].lower(), [])
                    if any(neg in combined_lower for neg in neg_terms):
                        continue
                    ambiguous_hits.append(d["name"])
                else:
                    add_match(f"district:{d['name']}", 3)
                    inferred_districts.append(d["name"])

        # Only count ambiguous district names (e.g. Aurangabad) when paired with another Bihar cue
        if ambiguous_hits and score > 0:
            for dname in ambiguous_hits:
                add_match(f"district:{dname}", 2)
                inferred_districts.append(dname)

        district = default_district or (inferred_districts[0] if inferred_districts else "")

        if source_group in self.BIHAR_NATIVE_GROUPS:
            # Bihar-native portals always qualify; give baseline score if no keyword appeared in title
            final_score = max(score, 5)
            return True, final_score, matched or ["bihar-native-portal"], district

        # Strict threshold for central government / pan-India feeds
        is_relevant = score >= 3
        return is_relevant, score, matched, district

    def filter_record(self, record: DocumentRecord, body_text: str = "") -> bool:
        """Annotate a DocumentRecord and return True if it should be kept."""
        keep, score, terms, district = self.evaluate(
            title=record.title,
            summary=record.summary,
            body_text=body_text,
            url=record.url,
            source_group=record.source_group,
            default_district=record.district,
        )
        record.bihar_score = score
        record.matched_terms = terms
        if district and not record.district:
            record.district = district
        return keep
