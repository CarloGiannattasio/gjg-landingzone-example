#!/usr/bin/env python3
"""Command-line entrypoints for self-service sandbox vending GitHub Actions workflows."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Dict, List

# Allow running both as `python3 -m scripts.vending.cli` and `python3 scripts/vending/cli.py`.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.vending.expiry import find_expired_sandboxes
from scripts.vending.generator import write_sandbox_config
from scripts.vending.parser import parse_issue_body
from scripts.vending.validator import parse_iso_date, validate_config_tree, validate_request

# Preserve the existing example config ordering so PR plan tables stay stable.
EXAMPLE_AWS_ORDER = [
    "config/aws/example/example-prod/example-prod.json",
    "config/aws/example/example-nonprod/example-nonprod.json",
    "config/aws/example/example-preprod/example-preprod.json",
]
EXAMPLE_GCP_ORDER = [
    "config/gcp/example/example-prod/example-prod.json",
]


def discover_configs(config_root: Path = Path("config")) -> Dict[str, object]:
    """Discover all AWS and GCP config paths relative to root/ for matrix workflows."""
    def _ordered_paths(cloud: str, preferred: List[str]) -> List[Path]:
        cloud_dir = config_root / cloud
        if not cloud_dir.exists():
            return []
        all_files = sorted(cloud_dir.rglob("*.json"))
        by_rel = {p.as_posix(): p for p in all_files}
        ordered: List[Path] = []
        for pref in preferred:
            # Match relative to config_root parent if config_root == Path("config")
            pref_path = config_root.parent / pref if config_root.name == "config" else Path(pref)
            key = pref_path.as_posix()
            if key in by_rel:
                ordered.append(by_rel.pop(key))
        ordered.extend(sorted(by_rel.values()))
        return ordered

    aws_files = _ordered_paths("aws", EXAMPLE_AWS_ORDER)
    gcp_files = _ordered_paths("gcp", EXAMPLE_GCP_ORDER)

    def _to_root_rel(path: Path) -> str:
        rel = path.relative_to(config_root)
        return f"../config/{rel.as_posix()}"

    return {
        "aws_paths": [_to_root_rel(p) for p in aws_files],
        "gcp_paths": [_to_root_rel(p) for p in gcp_files],
        "aws_accounts": ",".join(p.stem for p in aws_files),
        "gcp_accounts": ",".join(p.stem for p in gcp_files),
    }


def cmd_process_request(args: argparse.Namespace) -> int:
    body = Path(args.issue_body_file).read_text(encoding="utf-8")
    today = parse_iso_date(args.today) if args.today else None
    if args.today and today is None:
        print(f"Invalid --today date: {args.today}", file=sys.stderr)
        return 2

    parsed = parse_issue_body(body)
    config_root = Path(args.config_root)
    errors = validate_request(parsed, config_root=config_root, today=today)

    result: Dict[str, object] = {
        "valid": len(errors) == 0,
        "errors": errors,
        "parsed": parsed,
    }

    if not errors and args.write:
        path, document = write_sandbox_config(
            parsed,
            config_root=config_root,
            issue_number=args.issue_number,
        )
        result["config_path"] = path.as_posix()
        result["config"] = document
        result["branch_name"] = f"vending/{parsed['cloud']}-{parsed['name']}-issue-{args.issue_number}"

    payload = json.dumps(result, indent=2)
    if args.output_json:
        Path(args.output_json).write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if result["valid"] else 1


def cmd_validate_configs(args: argparse.Namespace) -> int:
    config_root = Path(args.config_root)
    results = validate_config_tree(config_root)
    if not results:
        print(f"No files matched {config_root.as_posix()}/**/*.json.", file=sys.stderr)
        return 1

    failed = False
    for path_str, errors in results.items():
        if errors:
            failed = True
            for err in errors:
                print(err, file=sys.stderr)
        else:
            print(f"{path_str}: ok")
    return 1 if failed else 0


def cmd_discover_configs(args: argparse.Namespace) -> int:
    info = discover_configs(Path(args.config_root))
    print(json.dumps(info, indent=2))
    return 0


def cmd_find_expired(args: argparse.Namespace) -> int:
    today: dt.date | None = None
    if args.today:
        today = parse_iso_date(args.today)
        if today is None:
            print(f"Invalid --today date: {args.today}", file=sys.stderr)
            return 2
    expired = find_expired_sandboxes(Path(args.config_root), today=today)
    print(json.dumps(expired, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Sandbox account vending CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_req = sub.add_parser("process-request", help="Parse, validate, and optionally generate a sandbox config")
    p_req.add_argument("--issue-body-file", required=True, help="Path to file containing the GitHub issue body")
    p_req.add_argument("--issue-number", type=int, default=None, help="GitHub issue number")
    p_req.add_argument("--config-root", default="config", help="Root directory for config JSON files")
    p_req.add_argument("--today", default=None, help="Override UTC today (YYYY-MM-DD) for testing")
    p_req.add_argument("--write", action="store_true", help="Write the generated JSON config on success")
    p_req.add_argument("--output-json", default=None, help="Write structured result JSON to this path")
    p_req.set_defaults(func=cmd_process_request)

    p_val = sub.add_parser("validate-configs", help="Validate all config/**/*.json files")
    p_val.add_argument("--config-root", default="config", help="Root directory for config JSON files")
    p_val.set_defaults(func=cmd_validate_configs)

    p_disc = sub.add_parser("discover-configs", help="Discover AWS and GCP configs for CI matrices")
    p_disc.add_argument("--config-root", default="config", help="Root directory for config JSON files")
    p_disc.set_defaults(func=cmd_discover_configs)

    p_exp = sub.add_parser("find-expired", help="Find sandbox configs past their expiry date")
    p_exp.add_argument("--config-root", default="config", help="Root directory for config JSON files")
    p_exp.add_argument("--today", default=None, help="Override UTC today (YYYY-MM-DD) for testing")
    p_exp.set_defaults(func=cmd_find_expired)

    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
