"""Shared validation rules for sandbox vending requests and repo JSON configs."""

from __future__ import annotations

import datetime as dt
import ipaddress
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

ALLOWED_CLOUDS = ("aws", "gcp")
ALLOWED_ENVIRONMENTS = ("prod", "nonprod", "preprod", "sandbox")
ALLOWED_TSHIRT_SIZES = ("Small", "Medium", "Large")
MAX_EXPIRY_DAYS = 30

# 3-30 chars, lowercase letters/digits/hyphens, start with letter, end with alnum.
# Valid for both AWS tags/VPC names and GCP network/subnet/project identifiers.
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,28}[a-z0-9]$")
TEAM_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,29}$")
COST_CENTER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,31}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

REQUIRED_CONFIG_KEYS = (
    "environment",
    "business_unit",
    "region",
    "cost_center",
    "mandatory_tags",
    "vpc",
)

REQUIRED_BASE_TAGS = (
    "BusinessUnit",
    "Environment",
    "CostCenter",
    "ManagedBy",
    "Owner",
    "DataClassification",
)

REQUIRED_SANDBOX_TAGS = (
    "Team",
    "ExpiresAt",
)


def parse_iso_date(value: str) -> dt.date | None:
    """Parse strict YYYY-MM-DD dates; return None if invalid."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return None
    try:
        return dt.date.fromisoformat(value.strip())
    except ValueError:
        return None


def validate_request(
    parsed: Mapping[str, str],
    *,
    config_root: Path = Path("config"),
    today: dt.date | None = None,
) -> List[str]:
    """Validate a parsed sandbox issue request. Returns a list of human-readable errors."""
    errors: List[str] = []
    ref_today = today or dt.datetime.now(dt.timezone.utc).date()

    cloud = (parsed.get("cloud") or "").strip().lower()
    if cloud not in ALLOWED_CLOUDS:
        errors.append(
            f"Cloud must be one of {', '.join(c.upper() for c in ALLOWED_CLOUDS)} "
            f"(got {parsed.get('cloud')!r})."
        )

    name = (parsed.get("name") or "").strip()
    if not NAME_PATTERN.fullmatch(name):
        errors.append(
            "Sandbox Name must be 3-30 characters of lowercase letters, digits, and hyphens, "
            "starting with a letter and ending with a letter or digit "
            f"(got {name!r})."
        )

    owner_email = (parsed.get("owner_email") or "").strip()
    if not EMAIL_PATTERN.fullmatch(owner_email):
        errors.append(f"Owner Email must be a valid email address (got {owner_email!r}).")

    team = (parsed.get("team") or "").strip()
    if not TEAM_PATTERN.fullmatch(team):
        errors.append(
            "Team must be 2-30 characters of lowercase letters, digits, and hyphens, "
            f"starting with a letter (got {team!r})."
        )

    cost_center = (parsed.get("cost_center") or "").strip()
    if not COST_CENTER_PATTERN.fullmatch(cost_center):
        errors.append(
            "Cost Center must be 2-32 alphanumeric characters (hyphens/underscores allowed, "
            f"e.g. CC-1000; got {cost_center!r})."
        )

    environment = (parsed.get("environment") or "").strip().lower()
    if environment != "sandbox":
        errors.append(
            f"Environment must be 'sandbox' for self-service requests (got {environment!r})."
        )

    vpc_size = (parsed.get("vpc_size") or "").strip()
    if vpc_size not in ALLOWED_TSHIRT_SIZES:
        errors.append(
            "VPC Size must be one of Small (S), Medium (M), or Large (L) "
            f"(got {vpc_size!r})."
        )

    expiry_raw = (parsed.get("expiry_date") or "").strip()
    expiry_date = parse_iso_date(expiry_raw)
    if expiry_date is None:
        errors.append(f"Expiry Date must be a valid YYYY-MM-DD date (got {expiry_raw!r}).")
    else:
        max_date = ref_today + dt.timedelta(days=MAX_EXPIRY_DAYS)
        if expiry_date <= ref_today:
            errors.append(
                f"Expiry Date ({expiry_date.isoformat()}) must be after today "
                f"({ref_today.isoformat()} UTC)."
            )
        elif expiry_date > max_date:
            errors.append(
                f"Expiry Date ({expiry_date.isoformat()}) exceeds the {MAX_EXPIRY_DAYS}-day "
                f"limit (latest allowed: {max_date.isoformat()})."
            )

    if cloud in ALLOWED_CLOUDS and NAME_PATTERN.fullmatch(name):
        target = config_root / cloud / "sandbox" / name / f"{name}.json"
        if target.exists():
            errors.append(
                f"A {cloud.upper()} sandbox named '{name}' already exists at {target.as_posix()}."
            )

    return errors


def validate_config_document(document: Any, *, path: Path | None = None) -> List[str]:
    """Validate one config/**/*.json document against contract, naming, and tag policies."""
    prefix = f"{path.as_posix()}: " if path is not None else ""
    if not isinstance(document, dict):
        return [f"{prefix}expected a JSON object"]

    errors: List[str] = []

    missing_keys = [key for key in REQUIRED_CONFIG_KEYS if key not in document]
    has_identity = "account_name" in document or "project_id" in document
    if not has_identity:
        missing_keys.append("account_name or project_id")
    if missing_keys:
        errors.append(f"{prefix}missing required keys: {', '.join(missing_keys)}")

    identity = document.get("account_name") or document.get("project_id") or ""
    if isinstance(identity, str) and identity:
        if not NAME_PATTERN.fullmatch(identity):
            errors.append(
                f"{prefix}account_name/project_id {identity!r} violates naming rule "
                "(3-30 lowercase alphanumeric/hyphen chars, starting with a letter)"
            )
    elif has_identity:
        errors.append(f"{prefix}account_name/project_id must be a non-empty string")

    environment = document.get("environment")
    if environment is not None and environment not in ALLOWED_ENVIRONMENTS:
        errors.append(
            f"{prefix}environment must be one of {', '.join(ALLOWED_ENVIRONMENTS)} "
            f"(got {environment!r})"
        )

    vpc = document.get("vpc")
    if isinstance(vpc, dict):
        vpc_name = vpc.get("name", "")
        if not isinstance(vpc_name, str) or not NAME_PATTERN.fullmatch(vpc_name):
            errors.append(f"{prefix}vpc.name {vpc_name!r} violates naming rule")
        tshirt_size = vpc.get("tshirt_size")
        if tshirt_size not in ALLOWED_TSHIRT_SIZES:
            errors.append(
                f"{prefix}vpc.tshirt_size must be one of {', '.join(ALLOWED_TSHIRT_SIZES)} "
                f"(got {tshirt_size!r})"
            )
        cidr = vpc.get("cidr_block")
        try:
            network = ipaddress.IPv4Network(str(cidr), strict=True)
            if network.prefixlen > 24:
                errors.append(
                    f"{prefix}vpc.cidr_block {cidr!r} must be /24 or larger for subnetting"
                )
        except (ValueError, TypeError):
            errors.append(f"{prefix}vpc.cidr_block {cidr!r} is not a valid IPv4 CIDR")
    elif "vpc" in document:
        errors.append(f"{prefix}vpc must be a JSON object")

    tags = document.get("mandatory_tags")
    if not isinstance(tags, dict):
        if "mandatory_tags" in document:
            errors.append(f"{prefix}mandatory_tags must be a JSON object")
    else:
        required_tags: Sequence[str] = REQUIRED_BASE_TAGS
        if environment == "sandbox":
            required_tags = REQUIRED_BASE_TAGS + REQUIRED_SANDBOX_TAGS

        missing_tags = [
            tag
            for tag in required_tags
            if not isinstance(tags.get(tag), str) or not tags.get(tag, "").strip()
        ]
        if missing_tags:
            errors.append(
                f"{prefix}mandatory_tags missing required tag(s): {', '.join(missing_tags)}"
            )

        if environment == "sandbox":
            expires_tag = tags.get("ExpiresAt", "")
            if isinstance(expires_tag, str) and expires_tag.strip():
                if parse_iso_date(expires_tag) is None:
                    errors.append(
                        f"{prefix}mandatory_tags.ExpiresAt must be a valid YYYY-MM-DD date "
                        f"(got {expires_tag!r})"
                    )
            top_expires = document.get("expires_at")
            if top_expires is not None:
                if parse_iso_date(str(top_expires)) is None:
                    errors.append(
                        f"{prefix}expires_at must be a valid YYYY-MM-DD date (got {top_expires!r})"
                    )
                elif expires_tag and str(top_expires).strip() != str(expires_tag).strip():
                    errors.append(
                        f"{prefix}expires_at ({top_expires!r}) must match "
                        f"mandatory_tags.ExpiresAt ({expires_tag!r})"
                    )

    return errors


def validate_config_tree(config_root: Path = Path("config")) -> Dict[str, List[str]]:
    """Validate every JSON file under config_root. Returns a mapping of path -> errors."""
    files = sorted(config_root.rglob("*.json"))
    results: Dict[str, List[str]] = {}
    for path in files:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            results[path.as_posix()] = [f"{path.as_posix()}: invalid JSON ({exc})"]
            continue
        results[path.as_posix()] = validate_config_document(document, path=path)
    return results
