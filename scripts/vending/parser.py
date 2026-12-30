"""Parse GitHub Issue Form markdown bodies into structured vending requests."""

from __future__ import annotations

import re
from typing import Dict

# Maps lowercase issue-form section headings to normalized field names.
HEADING_TO_FIELD: Dict[str, str] = {
    "cloud": "cloud",
    "sandbox name": "name",
    "name": "name",
    "owner email": "owner_email",
    "team": "team",
    "cost center": "cost_center",
    "environment": "environment",
    "vpc size": "vpc_size",
    "expiry date": "expiry_date",
}

SIZE_ALIASES: Dict[str, str] = {
    "s": "Small",
    "small": "Small",
    "m": "Medium",
    "medium": "Medium",
    "l": "Large",
    "large": "Large",
}

_HEADING_RE = re.compile(r"^###\s+(.+?)\s*$")
_NO_RESPONSE = "_no response_"


def normalize_vpc_size(raw: str) -> str:
    """Normalize shorthand (S/M/L) or dropdown labels to Small, Medium, or Large."""
    cleaned = raw.strip()
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered in SIZE_ALIASES:
        return SIZE_ALIASES[lowered]
    # Handle dropdown options like "S (Small: 1 AZ, 1 NAT)" or "Small (1 AZ)".
    first_token = re.split(r"[\s(:]+", lowered, maxsplit=1)[0]
    if first_token in SIZE_ALIASES:
        return SIZE_ALIASES[first_token]
    return cleaned


def parse_issue_body(body: str) -> Dict[str, str]:
    """Extract issue-form sections from GitHub's rendered markdown body."""
    sections: Dict[str, list[str]] = {}
    current_field: str | None = None

    for raw_line in (body or "").replace("\r\n", "\n").split("\n"):
        match = _HEADING_RE.match(raw_line)
        if match:
            heading = match.group(1).strip().lower()
            current_field = HEADING_TO_FIELD.get(heading)
            if current_field is not None:
                sections.setdefault(current_field, [])
            continue
        if current_field is not None:
            sections[current_field].append(raw_line)

    parsed: Dict[str, str] = {
        "cloud": "",
        "name": "",
        "owner_email": "",
        "team": "",
        "cost_center": "",
        "environment": "",
        "vpc_size": "",
        "expiry_date": "",
    }

    for field, lines in sections.items():
        value = "\n".join(lines).strip()
        if value.lower() == _NO_RESPONSE:
            value = ""
        parsed[field] = value

    parsed["cloud"] = parsed["cloud"].strip().lower()
    parsed["name"] = parsed["name"].strip()
    parsed["owner_email"] = parsed["owner_email"].strip()
    parsed["team"] = parsed["team"].strip()
    parsed["cost_center"] = parsed["cost_center"].strip()
    parsed["environment"] = parsed["environment"].strip().lower()
    parsed["vpc_size"] = normalize_vpc_size(parsed["vpc_size"])
    parsed["expiry_date"] = parsed["expiry_date"].strip()
    return parsed
