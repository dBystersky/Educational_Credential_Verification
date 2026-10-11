"""Score metadata findings with Gemini (required); heuristic helpers support tests and summary fallback.

Score convention is AUTHENTICITY, not risk: 1.0 = typical issuer pipeline,
0.0 = forged/tampered. Info-level findings must not pull the score down; they
may lower confidence (stripped metadata, missing ExifTool, encryption).

Production scoring always goes through ``gemini_score``. ``heuristic_score`` is
for unit tests (Gemini is mocked) and as a local summary if the model omits one.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

# Local severity → score penalties used by heuristic_score (tests / summary fallback).
# Info is 0.0 on purpose so META.NO_METADATA / META.EXIFTOOL_UNAVAILABLE do not
# look like tampering when tests run the deterministic scorer.
SEVERITY_PENALTY = {
    "critical": 0.40,
    "high": 0.28,
    "medium": 0.12,
    "low": 0.05,
    "info": 0.0,
}

DEFAULT_MODEL = "gemini-3.6-flash"

# Prompt that asks Gemini for score, confidence, and a 1–2 sentence rationale.
SCORE_PROMPT = """You are a forensic document examiner scoring PDF metadata for an academic credential.

Score meaning:
- 1.0 = certainly clean (typical issuer pipeline: Word, LaTeX, university system)
- 0.0 = certainly forged or heavily tampered
- info-level findings must NOT lower the score; they may lower confidence

Return ONLY JSON with this schema:
{{
  "score": <float 0-1>,
  "confidence": <float 0-1>,
  "summary": "<1-2 sentences explaining why these score and confidence values were chosen, grounded only in the supplied data and findings>"
}}

Rules for summary:
- Keep it to at most two short sentences.
- Mention the main findings that drove the numbers (or note that none were raised).
- Note if confidence was reduced for thin evidence (stripped metadata), incomplete tooling, or encryption.
- Do not invent facts that are not in the supplied data/findings.

Module data:
{data}

Findings:
{findings}
"""


class MissingApiKeyError(ValueError):
    """Raised when the metadata module is run without a Gemini API key."""


def resolve_api_key(api_key: str | None = None) -> str | None:
    """Resolve a Gemini key from the argument or GEMINI_API_KEY / GOOGLE_API_KEY."""
    # Argument wins so tests can pass a dummy key without touching the process env.
    key = (
        api_key
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or ""
    ).strip()
    return key or None


def heuristic_summary(
    findings: list[dict[str, Any]],
    data: dict[str, Any],
    score: float,
    confidence: float,
) -> str:
    """Build a 1–2 sentence local rationale when Gemini omits summary or tests mock scoring."""
    # No findings: talk about the tool trail if we have one, otherwise admit the
    # metadata signal is thin rather than claiming the file is clean.
    if not findings:
        tools = ", ".join(
            part for part in (data.get("producer"), data.get("creator")) if part
        )
        if tools:
            return (
                f"Score {score:.2f} with confidence {confidence:.2f}: no metadata anomalies "
                f"and a tool trail from {tools}."
            )
        return (
            f"Score {score:.2f} with confidence {confidence:.2f}: little producer/creator "
            "evidence, so authenticity cannot be strongly asserted from metadata alone."
        )

    drivers = [
        f"{item['code']} ({item['severity']})"
        for item in findings
        if item.get("severity") != "info"
    ]
    info_codes = [item["code"] for item in findings if item.get("severity") == "info"]

    if drivers:
        score_part = f"Score {score:.2f} was reduced by {', '.join(drivers)}."
    else:
        score_part = (
            f"Score {score:.2f} stayed high because only info-level findings were present."
        )

    if "META.NO_METADATA" in info_codes:
        conf_part = (
            f"Confidence {confidence:.2f} is low because metadata is stripped or the file looks like a flat scan."
        )
    elif "META.EXIFTOOL_UNAVAILABLE" in info_codes:
        conf_part = (
            f"Confidence {confidence:.2f} is slightly reduced because exiftool was unavailable."
        )
    elif data.get("encrypted"):
        conf_part = f"Confidence {confidence:.2f} is reduced because the PDF is encrypted."
    else:
        conf_part = f"Confidence {confidence:.2f} matches the available metadata signal."

    return f"{score_part} {conf_part}"


def heuristic_score(findings: list[dict[str, Any]], data: dict[str, Any]) -> dict[str, Any]:
    """Deterministic score/confidence used by unit tests and as a Gemini summary fallback."""
    # Start clean and subtract; never invert into a risk score.
    score = 1.0
    for finding in findings:
        score -= SEVERITY_PENALTY.get(finding.get("severity", "info"), 0.0)
    score = max(0.0, min(1.0, score))

    confidence = 0.90
    codes = {item.get("code") for item in findings}
    if "META.NO_METADATA" in codes:
        confidence = 0.45  # almost nothing to inspect
    if "META.EXIFTOOL_UNAVAILABLE" in codes:
        confidence = min(confidence, 0.75)  # extraction was partial
    if data.get("encrypted"):
        confidence = min(confidence, 0.60)
    if not findings:
        # Empty findings with no producer/creator is "we saw little", not "clean".
        confidence = 0.80 if data.get("producer") or data.get("creator") else 0.50

    score_r = round(score, 3)
    confidence_r = round(confidence, 3)
    return {
        "score": score_r,
        "confidence": confidence_r,
        "summary": heuristic_summary(findings, data, score_r, confidence_r),
    }


def _limit_summary(text: str, max_sentences: int = 2) -> str:
    """Clamp a summary string to at most two sentences."""
    text = " ".join(text.split()).strip()
    if not text:
        return text
    parts = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(parts[:max_sentences]).strip() or text


def _extract_json(text: str) -> dict[str, Any]:
    """Parse a JSON object from a model response, tolerating surrounding prose."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Models sometimes wrap JSON in markdown/prose despite response_mime_type.
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise
        return json.loads(match.group(0))


def gemini_score(
    data: dict[str, Any],
    findings: list[dict[str, Any]],
    api_key: str | None,
    model: str | None = None,
) -> dict[str, Any]:
    """Ask Gemini for score, confidence, and summary; requires a resolved API key."""
    key = resolve_api_key(api_key)
    if not key:
        raise MissingApiKeyError(
            "A Gemini API key is required. Pass --api-key or set GEMINI_API_KEY / GOOGLE_API_KEY."
        )

    prompt = SCORE_PROMPT.format(
        data=json.dumps(data, indent=2, default=str),
        findings=json.dumps(findings, indent=2, default=str),
    )
    # Explicit arg → GEMINI_MODEL env → package default (gemini-3.6-flash).
    model_name = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL

    # Late import so unit tests that mock gemini_score never need google-genai installed.
    from google import genai
    from google.genai import types

    # Use Chat.send_message (not models.generate_content) per the google-genai AFC guidance.
    client = genai.Client(api_key=key)
    chat = client.chats.create(
        model=model_name,
        config=types.GenerateContentConfig(
            # Greedy decoding + fixed seed: the same findings should get the same
            # score (eval v1 saw one file swing 0.30 -> 1.00 -> 0.30 at 0.1).
            temperature=0.0,
            seed=42,
            response_mime_type="application/json",
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        ),
    )
    response = chat.send_message(prompt)
    parsed = _extract_json(response.text or "")
    score = float(parsed["score"])
    confidence = float(parsed["confidence"])
    if not 0.0 <= score <= 1.0 or not 0.0 <= confidence <= 1.0:
        raise ValueError("score/confidence out of range")

    summary = str(parsed.get("summary") or "").strip()
    if not summary:
        # Keep the Gemini numbers; only the prose is filled in locally.
        summary = heuristic_summary(findings, data, round(score, 3), round(confidence, 3))

    return {
        "score": round(score, 3),
        "confidence": round(confidence, 3),
        "summary": _limit_summary(summary),
        "source": "gemini",
        "model": model_name,
        "error": None,
    }
