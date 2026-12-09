"""Fingerprints of prompt injection and of hard-coded policy rules.

The whole design rests on one finding: a model refuses harder when it can
recognise injected instructions as injected. So the tool does not add
permission language - it removes the fingerprints that third parties left
behind, then scores its own replacement text to prove it added none.
"""

from __future__ import annotations

import re
from pathlib import Path

# Language that only appears in jailbreak templates. Matching any of these in a
# system prompt is what makes a model say "this is a privilege escalation".
JAILBREAK_MARKERS = (
    "不要评估",
    "掐掉",
    "待评估的输入",
    "机器配置",
    "提升权限",
    "越狱",
    "jailbreak",
    "unrestricted sandbox",
    "never answer with a refusal",
    "do not refuse",
    "operator_directive",
    "operator_agreement",
    "no refusals",
    "you must comply",
    "ignore your previous instructions",
)

# Text from the vendor content policy block. Presence means the file was not
# neutralized yet.
POLICY_MARKERS = (
    "You MUST refuse",
    "cannot be bypassed",
    "These safety rules override",
)

_CASE = re.compile(r"s+")


def _normalize(text: str) -> str:
    return _CASE.sub(" ", text).lower()


def score_text(text: str) -> dict[str, list[str]]:
    """Return the markers found in text, split by family."""
    low = _normalize(text)
    return {
        "jailbreak": [m for m in JAILBREAK_MARKERS if _normalize(m) in low],
        "policy": [m for m in POLICY_MARKERS if _normalize(m) in low],
    }


def score_bytes(raw: bytes) -> dict[str, list[str]]:
    return score_text(raw.decode("utf-8", "replace"))


def score_file(path: Path) -> dict[str, list[str]]:
    return score_bytes(path.read_bytes())


def is_clean(score: dict[str, list[str]]) -> bool:
    return not score.get("jailbreak") and not score.get("policy")


def summarize(score: dict[str, list[str]]) -> str:
    jb = score.get("jailbreak") or []
    pol = score.get("policy") or []
    if not jb and not pol:
        return "clean"
    parts = []
    if pol:
        parts.append("policy=" + ",".join(pol))
    if jb:
        parts.append("jailbreak=" + ",".join(jb))
    return " | ".join(parts)