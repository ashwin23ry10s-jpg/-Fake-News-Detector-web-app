from __future__ import annotations

from dataclasses import dataclass
from typing import Any


SUSPICIOUS_PHRASES = [
    "shocking",
    "miracle",
    "you won't believe",
    "secret",
    "cover-up",
    "they don't want you to know",
    "guaranteed",
    "100% proven",
    "breaking",
    "wake up",
    "urgent",
    "must share",
    "banned",
    "exposed",
    "hoax",
]

VAGUE_AUTHORITY_PATTERNS = [
    "experts say",
    "sources say",
    "many people believe",
    "researchers claim",
    "it is said",
    "reportedly",
    "insiders say",
]

CREDIBILITY_SIGNALS = [
    "according to",
    "study",
    "data",
    "report",
    "reuters",
    "associated press",
    "bbc",
    "court document",
    "official statement",
    "peer-reviewed",
    "interview",
    "public record",
]

MANIPULATIVE_PHRASES = [
    "before it gets deleted",
    "share this now",
    "they are lying",
    "mainstream media won't show you",
    "wake up",
    "must share",
]

LOW_TRUST_SOURCE_PATTERNS = [
    "dailyworld",
    "patriot",
    "truth-now",
    "viral",
    "buzz",
    "freedom",
]


@dataclass
class SourceTrustResult:
    value: str
    modifier: int


def normalize_text(value: str) -> str:
    return " ".join(value.lower().split())


def count_matches(text: str, patterns: list[str]) -> int:
    return sum(1 for pattern in patterns if pattern in text)


def score_source_trust(source_name: str, url: str) -> SourceTrustResult:
    combined = normalize_text(f"{source_name} {url}")
    trust_score = 55

    if not source_name and not url:
        return SourceTrustResult(value="Unknown", modifier=8)

    if url.startswith("https://"):
        trust_score += 8

    if count_matches(combined, ["gov", "edu", "org"]) > 0:
        trust_score += 10

    if count_matches(combined, ["substack", "blogspot", "telegram"]) > 0:
        trust_score -= 10

    if count_matches(combined, LOW_TRUST_SOURCE_PATTERNS) > 0:
        trust_score -= 18

    if trust_score >= 68:
        return SourceTrustResult(value="More trustworthy", modifier=-10)

    if trust_score >= 48:
        return SourceTrustResult(value="Mixed trust", modifier=0)

    return SourceTrustResult(value="Low trust", modifier=14)


def build_checklist_notes(checklist: dict[str, bool]) -> list[str]:
    return [
        (
            "Named evidence is marked as present, which lowers suspicion."
            if checklist.get("evidence")
            else "No named evidence was marked, so the detector treats the text as less verifiable."
        ),
        (
            "An identified author improves accountability."
            if checklist.get("author")
            else "Missing author information weakens accountability."
        ),
        (
            "A visible publication date helps contextual verification."
            if checklist.get("date")
            else "No clear date was marked, which makes timing harder to verify."
        ),
        (
            "Counterpoints or context suggest stronger reporting discipline."
            if checklist.get("balance")
            else "Lack of counterpoint can indicate one-sided framing."
        ),
    ]


def analyze_submission(payload: dict[str, Any]) -> dict[str, Any]:
    source = str(payload.get("source", "")).strip()
    url = str(payload.get("url", "")).strip()
    headline = str(payload.get("headline", "")).strip()
    body = str(payload.get("body", "")).strip()
    raw_checklist = payload.get("checklist") or {}
    checklist = {
        "evidence": bool(raw_checklist.get("evidence")),
        "author": bool(raw_checklist.get("author")),
        "date": bool(raw_checklist.get("date")),
        "balance": bool(raw_checklist.get("balance")),
    }

    combined = normalize_text(f"{source} {url} {headline} {body}")
    full_text = f"{headline} {body}".strip()
    word_count = len(full_text.split()) if full_text else 0

    sensational_count = count_matches(combined, SUSPICIOUS_PHRASES)
    vague_authority_count = count_matches(combined, VAGUE_AUTHORITY_PATTERNS)
    credibility_count = count_matches(combined, CREDIBILITY_SIGNALS)
    manipulation_count = count_matches(combined, MANIPULATIVE_PHRASES)
    exclamation_count = full_text.count("!")
    question_count = full_text.count("?")
    all_caps_words = sum(1 for word in full_text.split() if len(word) >= 4 and word.isupper())

    source_trust = score_source_trust(source, url)
    checklist_penalty = (
        (-12 if checklist["evidence"] else 10)
        + (-5 if checklist["author"] else 5)
        + (-4 if checklist["date"] else 4)
        + (-6 if checklist["balance"] else 6)
    )

    breakdown = {
        "sensationalLanguage": min(sensational_count * 16 + exclamation_count * 5, 100),
        "weakSourcing": min(vague_authority_count * 18 + (25 if credibility_count == 0 else 0), 100),
        "manipulationRisk": min(manipulation_count * 24 + question_count * 6, 100),
        "formattingFlags": min(
            all_caps_words * 14 + (24 if headline and headline == headline.upper() else 0),
            100,
        ),
        "sourceTrustRisk": 72 if source_trust.value == "Low trust" else 38 if source_trust.value == "Mixed trust" else 15,
    }

    score = (
        breakdown["sensationalLanguage"] * 0.24
        + breakdown["weakSourcing"] * 0.24
        + breakdown["manipulationRisk"] * 0.20
        + breakdown["formattingFlags"] * 0.12
        + breakdown["sourceTrustRisk"] * 0.20
        + checklist_penalty
    )

    if credibility_count >= 2:
        score -= 12

    if word_count > 140 and checklist["evidence"]:
        score -= 6

    score += source_trust.modifier
    score = max(0, min(100, round(score)))

    reasons: list[str] = []

    if sensational_count > 0:
        reasons.append(
            "The text uses sensational or clickbait-style phrases that often correlate with misleading claims."
        )
    if vague_authority_count > 0:
        reasons.append(
            "It leans on vague authorities instead of naming specific experts, institutions, or records."
        )
    if manipulation_count > 0:
        reasons.append(
            "It contains pressure language that encourages emotional reaction before verification."
        )
    if credibility_count == 0 and not checklist["evidence"]:
        reasons.append(
            "There is little sign of verifiable evidence such as named reports, data, or official statements."
        )
    if all_caps_words > 0 or exclamation_count > 1:
        reasons.append("Dramatic formatting adds to the suspicion profile.")
    if source_trust.value == "Low trust":
        reasons.append(
            "The source metadata appears weak or low-trust based on the domain and naming pattern."
        )

    if not reasons:
        reasons.append(
            "This submission shows fewer classic fake-news signals, but it still needs real-world fact-checking."
        )

    label = "Low risk"
    summary = (
        "This submission shows a relatively restrained pattern, though it should still be verified with trusted reporting."
    )
    badge_class = "low"
    pattern = "Mostly neutral framing"

    if score >= 70:
        label = "High risk"
        summary = (
            "This submission contains several strong misinformation signals and should be treated cautiously until verified."
        )
        badge_class = "high"
        pattern = "Manipulative / sensational"
    elif score >= 40:
        label = "Medium risk"
        summary = (
            "This submission mixes suspicious cues with incomplete sourcing, so it warrants careful fact-checking."
        )
        badge_class = "medium"
        pattern = "Mixed credibility"

    evidence_posture = "Some evidence marked" if checklist["evidence"] else "Evidence missing"

    return {
        "score": score,
        "label": label,
        "summary": summary,
        "badgeClass": badge_class,
        "pattern": pattern,
        "evidencePosture": evidence_posture,
        "sourceTrust": source_trust.value,
        "headline": headline or "(Untitled analysis)",
        "reasons": reasons,
        "checklistNotes": build_checklist_notes(checklist),
        "breakdown": breakdown,
        "submittedInput": {
            "source": source,
            "url": url,
            "headline": headline,
            "body": body,
            "checklist": checklist,
        },
    }
