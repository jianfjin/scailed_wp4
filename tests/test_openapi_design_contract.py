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
    from scripts.build_openapi import build_design
    return build_design()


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


def walk(value):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def check_example_links(examples):
    records = { (r['value']['case_id'], r['value']['kind'], r['value']['record_id'], r['value']['revision']): r['value']
                for r in examples['records'] if 'case_id' in r['value'] }
    versions = {('catalogue', load('catalogue.json')['catalogue']['catalogue_version']),
                ('profile_set', load('catalogue.json')['profile_set']['profile_set_version'])}
    canonical = load('catalogue.json')
    policy = canonical['catalogue']['decision_policy']
    catalogue_reviews = {(r['value']['catalogue_version'], r['value']['review_id'])
                         for r in examples['records'] if r['model'] == 'MethodologyV3CatalogueReviewRecord'}
    for value in walk(examples):
        if not isinstance(value, dict):
            continue
        if {'kind', 'record_id', 'case_id', 'revision'} <= value.keys() and 'data' not in value:
            target = records[(value['case_id'], value['kind'], value['record_id'], value['revision'])]
            if 'result_id' in value:
                assert value['result_id'] == target['data']['result_id']
                assert value['profile_id'] == target['data']['profile_id']
        if {'catalogue_version','domains','criteria'} <= value.keys():
            assert value == canonical['catalogue']
        if {'profile_set_version','functional_profiles','activity_profiles'} <= value.keys():
            assert value == canonical['profile_set']
        if value.get('kind') in {'catalogue', 'profile_set'} and 'version' in value:
            assert (value['kind'], value['version']) in versions
        if {'policy_id', 'version', 'content_hash', 'catalogue_version'} <= value.keys():
            assert (value['policy_id'], value['version'], value['content_hash']) == (policy['policy_id'], policy['version'], policy['content_hash'])
        if set(value) == {'catalogue_version', 'review_id'}:
            assert (value['catalogue_version'], value['review_id']) in catalogue_reviews
    for operation in examples['operations'].values():
        owner = operation.get('parameters', {}).get('case_id')
        if owner is not None:
            payloads = [entry['value'] for entry in operation['responses'].values()]
            if 'request' in operation:
                payloads.append(operation['request']['value'])
            assert all(value['case_id'] == owner for payload in payloads for value in walk(payload)
                       if isinstance(value, dict) and 'case_id' in value)
    for record in examples['records']:
        owner = record['value'].get('case_id')
        if record['model'] == 'MethodologyV3ReviewRecord':
            data = record['value']['data']
            if data['review_kind'] in {'assignment_acceptance','action_acceptance'} and data['review_status'] == 'completed':
                target = data['target']
                subject = records[(target['case_id'],target['kind'],target['record_id'],target['revision'])]['data']
                recipient = 'person_id' if data['review_kind'] == 'assignment_acceptance' else 'proposed_owner'
                assert data['performed_by'] == subject[recipient]
        if owner and record['model'] == 'MethodologyV3ObservationRecord':
            data = record['value']['data']
            link = data['indicator_ref']
            indicator = records[(link['case_id'],link['kind'],link['record_id'],link['revision'])]['data']
            assert data['definition_version'] == indicator['definition_version']
            assert data['unit'] == indicator['unit']
        if owner:
            assert all(ref['case_id'] == owner for ref in walk(record['value']['data'])
                       if isinstance(ref, dict) and {'kind','record_id','revision','case_id'} <= ref.keys())


def test_examples_cover_every_body_and_json_success_with_valid_instances():
    from jsonschema import FormatChecker
    examples = load('examples.json')
    spec = fragment_spec()
    def validate(schema, value):
        Draft202012Validator({**schema, 'components': spec['components']}, format_checker=FormatChecker()).validate(value)
    for item in examples['records'] + list(examples['scenarios'].values()):
        validate({'$ref': '#/components/schemas/' + item['model']}, item['value'])
    for path, methods in load('overlay.json')['paths'].items():
        for method, operation in methods.items():
            example = examples['operations'][method.upper() + ' ' + path]
            if 'requestBody' in operation:
                validate(operation['requestBody']['content']['application/json']['schema'], example['request']['value'])
            for status, response in operation['responses'].items():
                if status.startswith('2'):
                    validate(response['content']['application/json']['schema'], example['responses'][status]['value'])
    check_example_links(examples)


@pytest.mark.parametrize('field,value', [('kind','action'), ('revision',99), ('case_id','another-case')])
def test_internal_example_references_cannot_be_pending_or_cross_case(field, value):
    examples = load('examples.json')
    examples['scenarios']['execution_evidence_pending']['value']['data']['input_refs']['scope'][field] = value
    with pytest.raises((KeyError, AssertionError)):
        check_example_links(examples)


def test_constructed_examples_keep_decisions_measurements_and_execution_separate():
    examples = load('examples.json')
    scenarios = examples['scenarios']
    def data(name):
        return scenarios[name]['value']['data']
    assert data('execution_evidence_pending')['criterion_results'][0]['verdict'] == 'UNKNOWN'
    assert data('independent_failure_with_unknown')['criterion_results'][0]['verdict'] == 'NOT_MET'
    assert data('same_condition_conflict')['criterion_results'][0]['verdict'] == 'UNKNOWN'
    assert data('unreviewed_exclusion')['criterion_results'][0]['verdict'] == 'UNKNOWN'
    assert data('reviewed_exclusion')['criterion_results'][0]['verdict'] == 'NOT_APPLICABLE'
    assert data('all_conditions_not_required')['criterion_results'][0]['verdict'] == 'UNKNOWN'
    assert data('met_result')['criterion_results'][0]['verdict'] == 'MET'
    assert data('deployment_hold')['state'] == 'HOLD'
    assert data('ticket_done_without_verified_completion')['state'] == 'SELECTED'
    assert data('ticket_done_without_verified_completion')['completion_review_ref'] is None
    assert data('observed_zero')['measurement']['value'] == 0
    assert data('missing_observation')['measurement']['value'] is None
    assert data('zero_denominator')['measurement']['status'] == 'not_computable'
    assert data('non_comparable_definition')['difference']['value'] is None
    assert data('annex_d_comparison')['difference']['value'] == -10
    assert data('annex_d_comparison')['difference']['unit'] == 'percentage_point'
    assert data('ai_summary_pending_review')['human_review_ref'] is None
    for item in examples['records']:
        if item['model'] == 'MethodologyV3AssessmentRecord':
            assert item['value']['data']['execution']['status'] == 'not_executed'
            assert item['value']['data']['execution']['software_build'] is None
            assert all(v is None for v in item['value']['data']['maturity']['values'].values())


def test_legacy_result_cannot_be_submitted_as_a_methodology_baseline():
    examples = load('examples.json')
    request = copy.deepcopy(next(item['request']['value'] for key, item in examples['operations'].items()
                                 if key.startswith('POST ') and key.endswith('/reassessments')))
    request['previous_result']['profile_id'] = 'legacy-v1'
    with pytest.raises(ValidationError):
        validate_model('ReassessmentSubmission', request)


def test_example_snapshots_do_not_disagree_about_the_same_record_revision():
    examples = load('examples.json')
    records = {(v['case_id'],v['kind'],v['record_id'],v['revision']): v
               for item in examples['records'] if 'case_id' in (v := item['value'])}
    for value in walk(examples):
        if isinstance(value, dict) and {'case_id','kind','record_id','revision','data'} <= value.keys():
            assert value == records[(value['case_id'],value['kind'],value['record_id'],value['revision'])]
    sources = load('source-index.json')['entries']
    for value in walk(examples):
        if isinstance(value, str) and value.startswith('ms41-v03-p'):
            assert value in sources


def test_design_composer_preserves_the_runtime_and_only_appends_planned_contract():
    from scripts.build_openapi import build, build_design
    from pathfinder.api.main import app
    cached = copy.deepcopy(app.openapi())
    routes = list(app.routes)
    runtime = build()
    snapshot = copy.deepcopy(runtime)
    from scripts.openapi_design import compose
    assert compose(runtime) == build_design()
    assert runtime == snapshot
    design = build_design()
    assert app.openapi() == cached
    assert app.routes == routes
    assert runtime == snapshot
    assert design['info']['x-runtime-version'] == runtime['info']['version']
    assert design['info']['version'] == '0.3.0-design'
    for path, methods in runtime['paths'].items():
        expected = copy.deepcopy(methods)
        for method, operation in expected.items():
            if method in {'get','post','put','patch','delete','head','options','trace'}:
                operation['x-implementation-status'] = 'implemented'
        assert design['paths'][path] == expected
    for category, values in runtime['components'].items():
        assert all(design['components'][category][key] == value for key, value in values.items())
    for key in set(runtime) - {'paths','components','info','tags'}:
        assert design[key] == runtime[key]
    assert set(design['paths']) - set(runtime['paths']) == set(load('overlay.json')['paths'])
    assert all(not path.startswith('/v3/methodology') for path in runtime['paths'])
    assert build_design() == design


@pytest.mark.parametrize('collision', ['path','schema','operation_id','external_ref','unresolved_ref'])
def test_design_composer_rejects_collisions_and_invalid_references(collision):
    from scripts.build_openapi import build
    from scripts.openapi_design import compose
    runtime = build()
    fragment = load('overlay.json')
    path, methods = next(iter(fragment['paths'].items()))
    if collision == 'path': runtime['paths'][path] = methods
    elif collision == 'schema':
        name, schema = next(iter(fragment['components']['schemas'].items()))
        runtime['components']['schemas'][name] = schema
    elif collision == 'operation_id':
        runtime['paths']['/health']['get']['operationId'] = methods['get']['operationId']
    else:
        runtime['components']['schemas']['BadReference'] = {'$ref':
            'https://example.invalid/schema.json' if collision=='external_ref' else '#/components/schemas/DoesNotExist'}
    with pytest.raises(ValueError):
        compose(runtime)


def test_export_checks_require_both_files_and_yaml_dependency(tmp_path, monkeypatch):
    import sys
    from scripts import build_openapi
    monkeypatch.setattr(build_openapi, 'OUT_JSON', tmp_path/'spec.json')
    monkeypatch.setattr(build_openapi, 'OUT_YAML', tmp_path/'spec.yaml')
    build_openapi.main()
    build_openapi.main(check=True)
    build_openapi.OUT_YAML.unlink()
    with pytest.raises(SystemExit):
        build_openapi.main(check=True)
    monkeypatch.setitem(sys.modules, 'yaml', None)
    with pytest.raises(RuntimeError, match='PyYAML'):
        build_openapi.main()


def test_swagger_check_reuses_opaque_vendors_without_assets_or_network(tmp_path, monkeypatch):
    from scripts import build_swagger_ui as swagger
    spec = {'info': {'description': '</script><script>window.injected=true</script>\u2028\u2029'}}
    rendered = swagger.render(spec, 'window.SwaggerUIBundle = function() {};', 'body { color: black; }')
    assert '</script><script>window.injected' not in rendered
    embedded, _ = json.JSONDecoder().raw_decode(rendered.rsplit('const SPEC = ',1)[1])
    assert embedded == spec
    output, source = tmp_path/'swagger.html', tmp_path/'spec.json'
    output.write_text(rendered)
    source.write_text(json.dumps(spec))
    monkeypatch.setattr(swagger, 'OUT', output)
    monkeypatch.setattr(swagger, 'SPEC', source)
    monkeypatch.setattr(swagger, 'assets', lambda *_: pytest.fail('check must not acquire assets'))
    swagger.main(check=True)
    assert 'supportedSubmitMethods: []' in rendered
    assert 'tryItOutEnabled: false' in rendered
    assert 'showExtensions: true' in rendered
    assert 'validatorUrl: null' in rendered
    for changed in [rendered.replace('Complete Design · Read-only','Interactive'),
                    rendered.replace('const SPEC = ', 'const SPEC = {"tampered":true}; const OTHER = '),
                    rendered.replace('supportedSubmitMethods: []','supportedSubmitMethods: ["post"]'),
                    rendered.replace('BEGIN SWAGGER_UI_VENDOR_JS','MISSING SWAGGER_UI_VENDOR_JS'),
                    rendered + '/* BEGIN SWAGGER_UI_VENDOR_CSS */']:
        output.write_text(changed)
        with pytest.raises((SystemExit, ValueError)):
            swagger.main(check=True)
    output.unlink()
    with pytest.raises(SystemExit):
        swagger.main(check=True)


@pytest.mark.parametrize('scenario,change', [
    ('all_conditions_not_required', 'met'),
    ('same_condition_conflict', 'met'),
    ('reviewed_exclusion', 'no_review'),
    ('independent_failure_with_unknown', 'unchecked_failure'),
])
def test_invalid_criterion_state_combinations_are_rejected(scenario, change):
    result = copy.deepcopy(load('examples.json')['scenarios'][scenario]['value']['data']['criterion_results'][0])
    if change == 'met':
        result['verdict'] = 'MET'
    elif change == 'no_review':
        result['exclusion_review_ref'] = None
    else:
        result['conditions'][2]['checked'] = False
    with pytest.raises(ValidationError):
        validate_model('CriterionResult', result)


def test_action_selection_and_closure_require_resolved_prerequisites_and_evidence():
    scenarios = load('examples.json')['scenarios']
    action = copy.deepcopy(scenarios['deployment_hold']['value']['data'])
    action['state'] = 'SELECTED'
    with pytest.raises(ValidationError):
        validate_model('ActionData', action)
    selected = copy.deepcopy(scenarios['ticket_done_without_verified_completion']['value']['data'])
    selected['state'] = 'CLOSED'
    with pytest.raises(ValidationError):
        validate_model('ActionData', selected)


def test_internal_json_pointers_can_address_schema_array_members():
    from scripts.build_openapi import build
    from scripts.openapi_design import compose
    runtime = build()
    runtime['components']['schemas']['PointerContainer'] = {'allOf': [{'type':'string'}]}
    runtime['components']['schemas']['PointerAlias'] = {'$ref':'#/components/schemas/PointerContainer/allOf/0'}
    assert compose(runtime)['components']['schemas']['PointerAlias'] == runtime['components']['schemas']['PointerAlias']


@pytest.mark.parametrize('index', ['-1','01','999'])
def test_invalid_schema_array_pointer_indexes_are_rejected(index):
    from scripts.build_openapi import build
    from scripts.openapi_design import compose
    runtime = build()
    runtime['components']['schemas']['PointerContainer'] = {'allOf': [{'type':'string'}]}
    runtime['components']['schemas']['PointerAlias'] = {'$ref':f'#/components/schemas/PointerContainer/allOf/{index}'}
    with pytest.raises(ValueError, match='Unresolved reference'):
        compose(runtime)


@pytest.mark.parametrize('denominator', [0, -1])
def test_invalid_denominator_cannot_be_recorded_as_an_observed_ratio(denominator):
    value = copy.deepcopy(load('examples.json')['scenarios']['observed_zero']['value']['data']['measurement'])
    value['denominator'] = denominator
    with pytest.raises(ValidationError):
        validate_model('ObservationValue', value)


@pytest.mark.parametrize('prerequisite_state', ['pending', 'failed'])
def test_unresolved_necessary_prerequisite_also_holds_a_proposed_action(prerequisite_state):
    value = copy.deepcopy(load('examples.json')['scenarios']['deployment_hold']['value']['data'])
    value['state'] = 'PROPOSED'
    value['prerequisites'][0]['state'] = prerequisite_state
    with pytest.raises(ValidationError):
        validate_model('ActionData', value)


def test_catalogue_and_reassessment_retain_required_decision_metadata():
    for card in load('catalogue.json')['catalogue']['criteria']:
        assert card['stage_scope']['confirmation_status'] == 'pending'
        assert card['stage_scope']['stages'] is None
        assert card['thresholds_status'] == 'pending' and card['local_thresholds'] == []
        assert card['criterion_rules_status'] == 'pending'
        assert card['criterion_rule_sources'][0]['status'] == 'pending'
        assert card['decision_policy_ref']['content_hash'] == load('catalogue.json')['catalogue']['decision_policy']['content_hash']
        assert card['external_requirements'][0]['status'] == 'pending'
        assert card['maintenance']['responsible_person'] is None
        assert card['maintenance']['confirmation_status'] == 'pending'
    examples = load('examples.json')
    for item in examples['records']:
        if item['model'] == 'MethodologyV3ReassessmentRecord':
            assert item['value']['data']['affected_criterion_ids'] == ['M51-C014']
    hold = examples['scenarios']['deployment_hold']['value']['data']
    assert hold['hold_release_requirements']
    hold['hold_release_requirements'] = []
    with pytest.raises(ValidationError):
        validate_model('ActionData', hold)


def test_ticket_completion_does_not_invent_owner_acceptance_and_pointer_presence_is_not_coverage():
    examples = load('examples.json')
    ticket = examples['scenarios']['ticket_done_without_verified_completion']['value']['data']
    assert ticket['owner_acceptance_ref'] is None
    assert ticket['completion_review_ref'] is None
    ticket_record = examples['scenarios']['ticket_done_without_verified_completion']['value']
    assert any(item['model'] == 'MethodologyV3ReviewRecord'
               and item['value']['data']['review_kind'] == 'action_decision'
               and item['value']['data']['target']['record_id'] == ticket_record['record_id']
               for item in examples['records'])
    indicator = next(item['value']['data'] for item in examples['records']
                     if item['model'] == 'MethodologyV3IndicatorRecord' and item['value']['data']['indicator_id'] == 'M05-I03')
    assert indicator['formula'] == '100 * applicable_criteria_with_checked_scope_matching_evidence_pointer / applicable_criteria'


def test_operation_case_parameter_binds_all_case_owned_example_references():
    examples = load('examples.json')
    second_case = 'a-different-case'
    for item in list(examples['records']):
        if 'case_id' in item['value']:
            cloned = copy.deepcopy(item)
            for value in walk(cloned):
                if isinstance(value, dict):
                    if 'case_id' in value:
                        value['case_id'] = second_case
                    if value.get('kind') == 'case' and 'record_id' in value:
                        value['record_id'] = second_case
            examples['records'].append(cloned)
    check_example_links(examples)
    operation = next(item for key, item in examples['operations'].items()
                     if key.startswith('POST ') and key.endswith('/assessments'))
    operation['parameters']['case_id'] = 'a-different-case'
    with pytest.raises(AssertionError):
        check_example_links(examples)


@pytest.mark.parametrize('kind,value,wrong', [('quantitative', 0, 'zero'), ('qualitative', 'ready', 0)])
def test_observed_value_type_matches_the_declared_measurement_kind(kind, value, wrong):
    measurement = {'status':'observed','value_kind':kind,'value':value,'missing_reason':None,
                   'not_computable_reason':None,'numerator':None,'denominator':None}
    validate_model('ObservationValue', measurement)
    with pytest.raises(ValidationError):
        validate_model('ObservationValue', {**measurement,'value':wrong})


def test_example_acceptance_is_recorded_by_the_actual_recipient():
    examples = load('examples.json')
    acceptance = next(item['value']['data'] for item in examples['records']
                      if item['model'] == 'MethodologyV3ReviewRecord'
                      and item['value']['data']['review_kind'] == 'action_acceptance')
    acceptance['performed_by'] = 'another-reviewer'
    with pytest.raises(AssertionError):
        check_example_links(examples)


def test_wp2_confirmation_requires_actual_confirmation_provenance():
    profiles = load('catalogue.json')['profile_set']
    assert profiles['wp2_confirmation_source']['status'] == 'pending'
    assert all(item['confirmation_source']['status'] == 'pending' for item in profiles['crosswalk'])
    claimed = copy.deepcopy(profiles)
    claimed['wp2_confirmation_status'] = 'confirmed'
    with pytest.raises(ValidationError):
        validate_model('ProfileSetRecord', claimed)
    edge = copy.deepcopy(profiles['crosswalk'][0])
    edge['confirmation_status'] = 'confirmed'
    with pytest.raises(ValidationError):
        validate_model('ProfileCrosswalk', edge)


def test_all_not_required_example_keeps_the_criterion_applicable():
    examples = load('examples.json')
    result = examples['scenarios']['all_conditions_not_required']['value']['data']['criterion_results'][0]
    applicability = result['applicability_ref']
    record = next(item['value'] for item in examples['records']
                  if item['model'] == 'MethodologyV3ApplicabilityRecord'
                  and item['value']['record_id'] == applicability['record_id']
                  and item['value']['revision'] == applicability['revision'])
    assert record['data']['state'] == 'applicable'
    assert result['exclusion_review_ref'] is None


def test_uncomputable_measurement_preserves_a_known_zero_or_an_unknown_denominator():
    value = load('examples.json')['scenarios']['zero_denominator']['value']['data']['measurement']
    assert value['denominator'] == 0
    validate_model('ObservationValue', value)
    missing_denominator = {**value,'denominator':None,
                           'not_computable_reason':'The original source did not supply a denominator.'}
    validate_model('ObservationValue', missing_denominator)
