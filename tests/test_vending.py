"""Unit tests for the self-service sandbox account vending engine."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.vending.cli import discover_configs, main as cli_main
from scripts.vending.expiry import find_expired_sandboxes
from scripts.vending.generator import allocate_sandbox_cidr, write_sandbox_config
from scripts.vending.parser import normalize_vpc_size, parse_issue_body
from scripts.vending.validator import (
    validate_config_document,
    validate_config_tree,
    validate_request,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
TODAY = dt.date(2026, 6, 1)


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


# --- Parser tests ---


def test_parse_aws_issue_fixture():
    payload = load_fixture("sample_issue_aws.json")
    parsed = parse_issue_body(payload["issue"]["body"])
    assert parsed == {
        "cloud": "aws",
        "name": "payments-dev",
        "owner_email": "alice@example.com",
        "team": "payments",
        "cost_center": "CC-2040",
        "environment": "sandbox",
        "vpc_size": "Small",
        "expiry_date": "2026-06-20",
    }


def test_parse_gcp_issue_fixture():
    payload = load_fixture("sample_issue_gcp.json")
    parsed = parse_issue_body(payload["issue"]["body"])
    assert parsed["cloud"] == "gcp"
    assert parsed["name"] == "analytics-lab"
    assert parsed["vpc_size"] == "Medium"
    assert parsed["team"] == "data-platform"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("S", "Small"),
        ("small", "Small"),
        ("S (Small: 1 AZ, 1 NAT)", "Small"),
        ("M", "Medium"),
        ("M (Medium: 2 AZs, 1 NAT)", "Medium"),
        ("L", "Large"),
        ("L (Large: 3 AZs, 3 NATs)", "Large"),
        ("XL", "XL"),
        ("", ""),
    ],
)
def test_normalize_vpc_size(raw: str, expected: str):
    assert normalize_vpc_size(raw) == expected


def test_parse_handles_crlf_and_no_response():
    body = "### Cloud\r\n\r\nAWS\r\n\r\n### Team\r\n\r\n_No response_\r\n"
    parsed = parse_issue_body(body)
    assert parsed["cloud"] == "aws"
    assert parsed["team"] == ""


# --- Request validation tests ---


def test_validate_aws_and_gcp_requests_pass(tmp_path: Path):
    aws_parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    gcp_parsed = parse_issue_body(load_fixture("sample_issue_gcp.json")["issue"]["body"])
    assert validate_request(aws_parsed, config_root=tmp_path, today=TODAY) == []
    assert validate_request(gcp_parsed, config_root=tmp_path, today=TODAY) == []


def test_validate_invalid_fixture_reports_all_errors(tmp_path: Path):
    parsed = parse_issue_body(load_fixture("sample_issue_invalid.json")["issue"]["body"])
    errors = validate_request(parsed, config_root=tmp_path, today=TODAY)
    assert len(errors) == 8
    joined = "\n".join(errors)
    assert "Cloud" in joined
    assert "Sandbox Name" in joined
    assert "Owner Email" in joined
    assert "Team" in joined
    assert "Cost Center" in joined
    assert "Environment" in joined
    assert "VPC Size" in joined
    assert "30-day" in joined


@pytest.mark.parametrize(
    ("expiry", "expected_snippet"),
    [
        ("2026-06-01", "after today"),
        ("2026-05-31", "after today"),
        ("2026-07-02", "30-day"),
        ("06/15/2026", "YYYY-MM-DD"),
        ("2026-02-30", "YYYY-MM-DD"),
    ],
)
def test_validate_expiry_boundaries(tmp_path: Path, expiry: str, expected_snippet: str):
    parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    parsed["expiry_date"] = expiry
    errors = validate_request(parsed, config_root=tmp_path, today=TODAY)
    assert any(expected_snippet in err for err in errors)


def test_validate_expiry_exactly_30_days_is_allowed(tmp_path: Path):
    parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    parsed["expiry_date"] = (TODAY + dt.timedelta(days=30)).isoformat()
    assert validate_request(parsed, config_root=tmp_path, today=TODAY) == []


def test_validate_rejects_duplicate_sandbox_name(tmp_path: Path):
    parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    write_sandbox_config(parsed, config_root=tmp_path, issue_number=42)
    errors = validate_request(parsed, config_root=tmp_path, today=TODAY)
    assert any("already exists" in err for err in errors)


# --- Generator & CIDR allocation tests ---


def test_cidr_allocator_avoids_existing_networks(tmp_path: Path):
    aws_parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    gcp_parsed = parse_issue_body(load_fixture("sample_issue_gcp.json")["issue"]["body"])

    path1, doc1 = write_sandbox_config(aws_parsed, config_root=tmp_path, issue_number=42)
    path2, doc2 = write_sandbox_config(gcp_parsed, config_root=tmp_path, issue_number=43)

    assert path1 == tmp_path / "aws" / "sandbox" / "payments-dev" / "payments-dev.json"
    assert path2 == tmp_path / "gcp" / "sandbox" / "analytics-lab" / "analytics-lab.json"
    assert doc1["vpc"]["cidr_block"] == "10.100.0.0/16"
    assert doc2["vpc"]["cidr_block"] == "10.101.0.0/16"
    assert doc1["vpc"]["delete_default_vpc"] is False
    assert doc1["iam_roles"] == []
    assert doc1["request_issue"] == 42
    assert doc2["project_id"] == "analytics-lab"
    assert doc2["request_issue"] == 43
    assert allocate_sandbox_cidr(tmp_path) == "10.102.0.0/16"

    # Both generated configs must pass CI contract + naming + tag validation.
    assert validate_config_document(doc1, path=path1) == []
    assert validate_config_document(doc2, path=path2) == []


# --- Config contract & tag policy tests ---


def test_existing_repo_configs_pass_validation():
    results = validate_config_tree(REPO_ROOT / "config")
    assert len(results) >= 4
    for path_str, errors in results.items():
        assert errors == [], f"Unexpected errors in {path_str}: {errors}"


def test_config_validator_fails_when_required_tags_missing(tmp_path: Path):
    parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    path, doc = write_sandbox_config(parsed, config_root=tmp_path, issue_number=42)
    del doc["mandatory_tags"]["Owner"]
    del doc["mandatory_tags"]["Team"]
    errors = validate_config_document(doc, path=path)
    assert any("Owner" in err and "Team" in err for err in errors)


def test_config_validator_does_not_fail_on_past_expiry_date(tmp_path: Path):
    """Expired merged sandboxes are cleaned up by the scheduled workflow, not lint-and-scan."""
    parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    parsed["expiry_date"] = "2020-01-01"
    path, doc = write_sandbox_config(parsed, config_root=tmp_path, issue_number=10)
    assert validate_config_document(doc, path=path) == []


# --- Discovery & expiry tests ---


def test_discover_configs_keeps_example_order_and_appends_sandboxes(tmp_path: Path):
    # Copy real example configs into tmp_path/config
    cfg_root = tmp_path / "config"
    for src in (REPO_ROOT / "config").rglob("*.json"):
        rel = src.relative_to(REPO_ROOT / "config")
        dst = cfg_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    aws_parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    write_sandbox_config(aws_parsed, config_root=cfg_root, issue_number=42)

    info = discover_configs(cfg_root)
    assert info["aws_accounts"] == "example-prod,example-nonprod,example-preprod,payments-dev"
    assert info["gcp_accounts"] == "example-prod"
    assert "../config/aws/sandbox/payments-dev/payments-dev.json" in info["aws_paths"]


def test_find_expired_sandboxes(tmp_path: Path):
    aws_parsed = parse_issue_body(load_fixture("sample_issue_aws.json")["issue"]["body"])
    aws_parsed["expiry_date"] = "2026-05-31"  # Expired relative to 2026-06-01
    write_sandbox_config(aws_parsed, config_root=tmp_path, issue_number=42)

    gcp_parsed = parse_issue_body(load_fixture("sample_issue_gcp.json")["issue"]["body"])
    gcp_parsed["expiry_date"] = "2026-06-01"  # Expires today -> not strictly past yet
    write_sandbox_config(gcp_parsed, config_root=tmp_path, issue_number=43)

    expired = find_expired_sandboxes(tmp_path, today=TODAY)
    assert len(expired) == 1
    assert expired[0]["cloud"] == "aws"
    assert expired[0]["name"] == "payments-dev"
    assert expired[0]["request_issue"] == 42


def test_cli_process_request_end_to_end(tmp_path: Path):
    payload = load_fixture("sample_issue_aws.json")
    body_file = tmp_path / "issue.md"
    body_file.write_text(payload["issue"]["body"], encoding="utf-8")
    out_file = tmp_path / "result.json"
    cfg_root = tmp_path / "config"

    rc = cli_main(
        [
            "process-request",
            "--issue-body-file",
            str(body_file),
            "--issue-number",
            "42",
            "--config-root",
            str(cfg_root),
            "--today",
            TODAY.isoformat(),
            "--write",
            "--output-json",
            str(out_file),
        ]
    )
    assert rc == 0
    result = json.loads(out_file.read_text(encoding="utf-8"))
    assert result["valid"] is True
    assert result["branch_name"] == "vending/aws-payments-dev-issue-42"
    assert Path(result["config_path"]).exists()
