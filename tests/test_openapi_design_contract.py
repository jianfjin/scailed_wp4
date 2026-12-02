"""Checks for the static MS4.1 design; these do not execute a methodology engine."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/design/ms41-v03-openapi"


def load(name):
    return json.loads((DESIGN / name).read_text())


def test_catalogue_preserves_all_questions_and_domain_assignments():
    data = load("catalogue.json")["catalogue"]
    sources = load("source-index.json")["entries"]
    assert [d["domain_id"] for d in data["domains"]] == [f"M51-D{i:02}" for i in range(1, 11)]
    assert [c["criterion_id"] for c in data["criteria"]] == [f"M51-C{i:03}" for i in range(1, 31)]
    for i, card in enumerate(data["criteria"]):
        assert card["domain_id"] == f"M51-D{i // 3 + 1:02}"
        assert card["question"] == sources[card["question_source_ref"]]["excerpt"]
        assert card["minimum_evidence"] == sources[card["evidence_source_ref"]]["excerpt"]
        assert card["adoption_status"] == "candidate"
    assert data["criteria"][0]["question"] == "What problem is this assessment intended to address?"
    assert data["criteria"][13]["question"] == "Are data formats and meanings preserved after exchange?"


def test_profiles_preserve_both_proposed_sets_and_overlapping_crosswalk():
    data = load("catalogue.json")["profile_set"]
    assert [p["profile_id"] for p in data["functional_profiles"]] == [f"WP4-SP-{i:03}" for i in range(1, 9)]
    assert [p["profile_id"] for p in data["activity_profiles"]] == [f"WP4-P{i:02}" for i in range(1, 8)]
    overlap = next(x for x in data["crosswalk"] if x["functional_profile_id"] == "WP4-SP-002")
    assert overlap["activity_profile_ids"] == ["WP4-P02", "WP4-P03", "WP4-P04"]
    assert data["wp2_confirmation_status"] == "pending"


def test_unlocated_conditions_and_external_sources_stay_pending():
    data = load("catalogue.json")["catalogue"]
    for card in data["criteria"]:
        assert card["upstream_reconciliation_status"] == "pending"
        assert card["acceptance_criteria"] is None
        if card["criterion_id"] == "M51-C014":
            assert [x["condition_id"] for x in card["conditions"]] == [f"M51-C014-A{i:02}" for i in range(1, 4)]
            assert card["conditions_status"] == "partial"
        else:
            assert card["conditions"] == []
            assert card["conditions_status"] == "pending"
    assert data["maturity_policy"] == {"adoption_status": "pending", "scale": None, "aggregation": None}
    assert data["adoption_status"] == "candidate"


def test_frozen_source_index_has_reproducible_policy_identity():
    index = load("source-index.json")
    assert index["document"]["sha256"] == "4b16d041a134d975106581589a58b0070335af8d7c365971776a17283cbc3ca6"
    assert index["document"]["version"] == "0.3"
    assert all(v["status"] == "matched_draft" and v["excerpt"] for v in index["entries"].values())
    policy = copy.deepcopy(load("catalogue.json")["catalogue"]["decision_policy"])
    digest = policy.pop("content_hash")
    assert hashlib.sha256(json.dumps(policy, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest() == digest
    assert all(ref in index["entries"] for ref in policy["source_refs"])
