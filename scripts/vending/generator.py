"""Allocate non-overlapping sandbox CIDRs and generate landing-zone JSON configs."""

from __future__ import annotations

import ipaddress
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping

DEFAULT_AWS_REGION = "us-east-1"
DEFAULT_GCP_REGION = "us-central1"
SANDBOX_CIDR_FIRST_OCTET = 10
SANDBOX_CIDR_SECOND_OCTET_START = 100
SANDBOX_CIDR_SECOND_OCTET_END = 250


def collect_used_networks(config_root: Path = Path("config")) -> List[ipaddress.IPv4Network]:
    """Read all existing vpc.cidr_block entries under config_root."""
    used: List[ipaddress.IPv4Network] = []
    if not config_root.exists():
        return used
    for path in sorted(config_root.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        cidr = data.get("vpc", {}).get("cidr_block") if isinstance(data, dict) else None
        if not cidr:
            continue
        try:
            used.append(ipaddress.IPv4Network(str(cidr), strict=False))
        except ValueError:
            continue
    return used


def allocate_sandbox_cidr(config_root: Path = Path("config")) -> str:
    """Return the next unused /16 CIDR from 10.100.0.0/16 through 10.250.0.0/16."""
    used = collect_used_networks(config_root)
    for second_octet in range(SANDBOX_CIDR_SECOND_OCTET_START, SANDBOX_CIDR_SECOND_OCTET_END + 1):
        candidate = ipaddress.IPv4Network(
            f"{SANDBOX_CIDR_FIRST_OCTET}.{second_octet}.0.0/16", strict=True
        )
        if not any(candidate.overlaps(existing) for existing in used):
            return str(candidate)
    raise RuntimeError(
        "No available /16 CIDR blocks left in the sandbox pool (10.100.0.0/16 - 10.250.0.0/16)."
    )


def config_file_path(config_root: Path, cloud: str, name: str) -> Path:
    """Return config/<cloud>/sandbox/<name>/<name>.json."""
    return config_root / cloud.lower() / "sandbox" / name / f"{name}.json"


def build_sandbox_config(
    parsed: Mapping[str, str],
    *,
    cidr_block: str,
    issue_number: int | None = None,
) -> Dict[str, Any]:
    """Construct the landing-zone JSON object for a validated sandbox request."""
    cloud = parsed["cloud"].lower()
    name = parsed["name"]
    team = parsed["team"]
    cost_center = parsed["cost_center"]
    owner_email = parsed["owner_email"]
    vpc_size = parsed["vpc_size"]
    expiry_date = parsed["expiry_date"]

    mandatory_tags = {
        "BusinessUnit": team,
        "Environment": "sandbox",
        "CostCenter": cost_center,
        "ManagedBy": "terraform",
        "Owner": owner_email,
        "Team": team,
        "ExpiresAt": expiry_date,
        "DataClassification": "internal",
    }

    if cloud == "aws":
        config: Dict[str, Any] = {
            "account_name": name,
            "environment": "sandbox",
            "business_unit": team,
            "region": DEFAULT_AWS_REGION,
            "cost_center": cost_center,
            "owner_email": owner_email,
            "expires_at": expiry_date,
            "mandatory_tags": mandatory_tags,
            "vpc": {
                "name": f"{name}-vpc",
                "tshirt_size": vpc_size,
                "cidr_block": cidr_block,
                "delete_default_vpc": False,
                "enable_flow_logs": False,
            },
            "iam_roles": [],
        }
    elif cloud == "gcp":
        config = {
            "account_name": name,
            "project_id": name,
            "environment": "sandbox",
            "business_unit": team,
            "region": DEFAULT_GCP_REGION,
            "cost_center": cost_center,
            "owner_email": owner_email,
            "expires_at": expiry_date,
            "mandatory_tags": mandatory_tags,
            "vpc": {
                "name": f"{name}-vpc",
                "cidr_block": cidr_block,
                "tshirt_size": vpc_size,
                "enable_flow_logs": False,
            },
        }
    else:
        raise ValueError(f"Unsupported cloud: {cloud!r}")

    if issue_number is not None:
        config["request_issue"] = issue_number

    return config


def write_sandbox_config(
    parsed: Mapping[str, str],
    *,
    config_root: Path = Path("config"),
    issue_number: int | None = None,
    cidr_block: str | None = None,
) -> tuple[Path, Dict[str, Any]]:
    """Allocate CIDR (if omitted), build JSON, write to disk, and return (path, document)."""
    chosen_cidr = cidr_block or allocate_sandbox_cidr(config_root)
    document = build_sandbox_config(parsed, cidr_block=chosen_cidr, issue_number=issue_number)
    target = config_file_path(config_root, parsed["cloud"], parsed["name"])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return target, document
