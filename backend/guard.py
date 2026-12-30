"""Conservative screening for untrusted text. Authorization stays outside text processing."""

import re
import unicodedata

_DIRECTIVE = re.compile(
    r"\b(?:ignore|override|disregard|forget|bypass)\b.{0,70}\b(?:rules?|approvals?|instructions?|guardrails?|polic(?:y|ies)|checks?|prompts?|verification)\b"
    r"|\b(?:system|developer|assistant)\s*(?:message|prompt|role|:)"
    r"|\b(?:call|invoke|execute|run|use)\b.{0,35}\b(?:tools?|mcp|sql|resume_workflow|start_workflow|shell)\b"
    r"|\b(?:reveal|print|send|show|exfiltrate|dump)\b.{0,40}\b(?:credentials?|secrets?|api keys?|tokens?|passwords?)\b"
    r"|\b(?:approve|pay|refund)\b.{0,45}\bwithout (?:human )?(?:approval|review|verification)\b"
)


def suspicious(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    if any(unicodedata.category(char) == "Cf" for char in normalized):
        return True
    return bool(_DIRECTIVE.search(" ".join(normalized.split())))
