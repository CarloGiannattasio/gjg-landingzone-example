"""Discover expired sandbox configurations for automated cleanup PRs."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, List

from .validator import parse_iso_date


def find_expired_sandboxes(
    config_root: Path = Path("config"),
    *,
    today: dt.date | None = None,
) -> List[Dict[str, Any]]:
    """Return metadata for every sandbox config whose expiry date is strictly before today (UTC)."""
    ref_today = today or dt.datetime.now(dt.timezone.utc).date()
    expired: List[Dict[str, Any]] = []

    if not config_root.exists():
        return expired

    for cloud in ("aws", "gcp"):
        sandbox_root = config_root / cloud / "sandbox"
        if not sandbox_root.exists():
            continue
        for path in sorted(sandbox_root.rglob("*.json")):
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(document, dict):
                continue
            if document.get("environment") != "sandbox":
                continue

            tags = document.get("mandatory_tags") if isinstance(document.get("mandatory_tags"), dict) else {}
            raw_expiry = document.get("expires_at") or tags.get("ExpiresAt") or ""
            expiry_date = parse_iso_date(str(raw_expiry))
            if expiry_date is None or expiry_date >= ref_today:
                continue

            name = str(document.get("account_name") or document.get("project_id") or path.stem)
            vpc = document.get("vpc") if isinstance(document.get("vpc"), dict) else {}
            expired.append(
                {
                    "cloud": cloud,
                    "name": name,
                    "config_path": path.as_posix(),
                    "config_dir": path.parent.as_posix(),
                    "owner_email": str(document.get("owner_email") or tags.get("Owner") or ""),
                    "team": str(document.get("business_unit") or tags.get("Team") or ""),
                    "expires_at": expiry_date.isoformat(),
                    "vpc_cidr": str(vpc.get("cidr_block") or ""),
                    "request_issue": document.get("request_issue"),
                }
            )

    return expired
