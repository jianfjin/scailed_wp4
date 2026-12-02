"""Checks for the static MS4.1 design; these do not execute a methodology engine."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError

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


def fragment_spec():
    spec = json.loads((ROOT / "docs/18_pathfinder_openapi.json").read_text())
    fragment = load("overlay.json")
    spec["paths"].update(fragment["paths"])
    spec["components"]["schemas"].update(fragment["components"]["schemas"])
    return spec


def validate_model(name, value):
    spec = fragment_spec()
    Draft202012Validator({"$ref": f"#/components/schemas/MethodologyV3{name}",
                          "components": spec["components"]}).validate(value)


def test_fragment_operations_are_planned_typed_and_have_explicit_access():
    fragment = load("overlay.json")
    assert fragment["paths"]
    for path, methods in fragment["paths"].items():
        assert path.startswith("/v3/methodology/")
        for method, operation in methods.items():
            assert operation["x-implementation-status"] == "planned"
            assert operation["summary"].startswith("[PLANNED]")
            assert operation["security"] == [{"BearerAuth": []}]
            assert operation["x-access-requirements"]["mapping_status"] == "pending"
            if method in {"post", "put"}:
                assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
            for status, response in operation["responses"].items():
                if status.startswith("2"):
                    assert response["content"]["application/json"]["schema"]["$ref"].startswith("#/components/schemas/MethodologyV3")
            assert operation["responses"]["422"]["content"]["application/json"]["schema"]["$ref"].endswith("/HTTPValidationError")


def test_fragment_forms_a_valid_openapi_document():
    from openapi_spec_validator import validate
    validate(fragment_spec())


def test_fragment_closes_separate_review_and_historical_read_handoffs():
    spec = load("overlay.json")
    schemas = spec["components"]["schemas"]
    review_kinds = {schemas[x["$ref"].rsplit("/", 1)[1]]["properties"]["review_kind"]["const"]
                    for x in schemas["MethodologyV3ReviewData"]["oneOf"]}
    assert {"action_acceptance", "completion_review", "validation_review", "assessment_review",
            "scope_confirmation", "release_decision", "comparison_review", "knowledge_review"} <= review_kinds
    for resource in ["assignments", "applicability", "evidence", "actions", "indicators", "observations", "knowledge", "feedback"]:
        path = f"/v3/methodology/cases/{{case_id}}/{resource}/{{record_id}}"
        assert any(p["name"] == "revision" for p in spec["paths"][path]["get"]["parameters"])
        request = spec["paths"][path]["put"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        assert "expected_revision" in schemas[request.rsplit("/", 1)[1]]["required"]
    assert schemas["MethodologyV3AssessmentEvaluationRequest"]["additionalProperties"] is False
    assert "verdict" not in schemas["MethodologyV3AssessmentEvaluationRequest"]["properties"]
    assert "positioning_inputs" in schemas["MethodologyV3AssessmentEvaluationRequest"]["required"]


@pytest.mark.parametrize("status,value,missing,not_computable", [
    ("observed", 0, None, None),
    ("missing", None, "No execution observation", None),
    ("not_computable", None, None, "Zero denominator"),
])
def test_observation_value_states_are_disjoint(status, value, missing, not_computable):
    data = {"status": status, "value_kind": "quantitative", "value": value,
            "missing_reason": missing, "not_computable_reason": not_computable,
            "numerator": 0, "denominator": 0 if status == "not_computable" else 20}
    validate_model("ObservationValue", data)
    broken = {**data, "value": None if status == "observed" else 0}
    with pytest.raises(ValidationError):
        validate_model("ObservationValue", broken)


def test_pending_target_and_unadopted_maturity_reject_invented_scores():
    target = {"status": "pending", "value": None, "source": {
        "source_id": None, "source_version": None, "locator": None,
        "status": "pending", "reason": "WP3 target not supplied"}, "approval_ref": None}
    validate_model("FormalTarget", target)
    with pytest.raises(ValidationError):
        validate_model("FormalTarget", {**target, "value": 100})
    maturity = {"status": "unadopted", "scale": None, "aggregation": None,
                "values": dict.fromkeys(["governance", "capability", "infrastructure", "data", "compliance"]),
                "source_ref": "ms41-v03-p520"}
    validate_model("MaturityPosition", maturity)
    maturity["values"]["data"] = 3
    with pytest.raises(ValidationError):
        validate_model("MaturityPosition", maturity)
