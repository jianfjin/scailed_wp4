# SCAILED Pathfinder — Work-Package Boundary Data Protocol

| | |
| --- | --- |
| Status | **Rev4 — implemented runtime profiles and candidate methodology design** |
| Date | 11 December 2026 |
| Owners | WP4 (consumer of record); producer owners per contract, Section 11 |
| Intended teams | WP2, WP3, WP4, WP8; affected-WP approval and production semantic-v2 cutover remain pending |
| Machine-readable source of truth | `contracts/` for runtime boundary payloads; `docs/design/ms41-v03-openapi/` for the separate, planned methodology design |
| Validation command | `python3 scripts/validate_contracts.py` (same code runs in Pathfinder at import time) |

---

## 1. Purpose and scope

This protocol fixes the data that crosses the boundaries between the SCAILED Pathfinder work packages WP2 (stakeholder analysis), WP3 (strategic roadmap), WP4 (pathfinder toolkit — the Pathfinder service itself) and WP8 (legal and regulatory alignment). It defines:

1. one **snapshot format** (Section 3) used for every cross-WP hand-off;
2. eight registered **contract names** (Section 5): the five original artifact contracts, questionnaire/rulebundle v2, and a separate withdrawal control message;
3. four **validation gates** (Section 7) that every delivery must pass before activation;
4. the **delivery, activation and version-pinning flow** (Section 8) and the production runtime requirements (Section 9);
5. the **governance** for changing any of the above after freeze (Section 10).

Rev4 distinguishes implementation from adoption. `legacy-v1` and `evidence-v2` runtime profiles are implemented; affected-WP approval and production cutover for the latter remain pending (Section 17). The MS4.1 draft v0.3 methodology is a separate **planned** interface, not a new activated snapshot profile (Section 18). Updating this document does not approve partner content, adopt a maturity scale, or register any `/v3/methodology/*` route.

It does **not** constrain anything inside a work package. How WP3 stores its roadmap, which language WP8 uses to author rules, or how WP2 interviews stakeholders are all internal concerns. A WP is compliant with this protocol if and only if the snapshot(s) it publishes validate against the contract named for its boundary.

**Why this matters for the project:** Pathfinder's recommendations must be reproducible and traceable (RFQ requirements F07/F08, ADR 0003). That is only possible if the inputs arriving from WP2/WP3/WP8 are content-addressed, versioned artefacts rather than e-mailed documents. This protocol is what turns "the roadmap" into "the roadmap snapshot with a checksum, an ID and a dependency closure".

## 2. Normative principles

The language of this document is RFC 2119-style: **MUST** (binding), **SHOULD** (strong default, deviations are recorded), **MAY** (optional).

1. **Freeze the boundary, not the interiors.** Only the artefacts defined here are binding.
2. **Runtime boundary artifacts use registered snapshot envelopes.** Reports (Part B deliverables D2.1, D3.1, D3.2, D8.x) remain narrative deliverables; artifacts consumed through the runtime boundary MUST have a machine-readable snapshot projection. `manifest.derived_from` binds the projection to its source. Candidate methodology records do not become snapshot contracts without an explicit interface agreement.
3. **Machine validation and approval are separate.** `scripts/validate_contracts.py` is the format and executable-behavior release gate. Passing it does not prove producer authenticity, source-owner confirmation, evidence sufficiency, legal authority or methodology adoption; those require their own recorded decisions.
4. **IDs are forever; labels are free.** See Section 4.
5. **Dependencies are explicit.** Every snapshot names the exact snapshot IDs it was built against (Section 3.2). "Latest" is never a semantic.
6. **One validator implementation.** The rules below execute from `pathfinder/core/boundary_validation.py` in three places: your CI, our CI, and Pathfinder's import path. There is no second dialect.
7. **Preserve semantics and uncertainty.** An existing v1/v2 result retains its profile, original evidence and input versions. Unknown is not false in `evidence-v2`; neither runtime profile is silently promoted into an MS4.1 assessment or a comparable M51 baseline.

## 3. The snapshot format (envelope)

Every delivery is one JSON document:

```json
{
  "contract": "pf.roadmap.v1",
  "manifest": { ... },
  "payload": { ... }
}
```

`contract` MUST be registered in `pathfinder/core/contract_registry.py` and use the envelope selected by that registration. Unknown contract names and unsupported majors are rejected, not ignored. `envelope.schema.json` covers the five original v1 names; `envelope.v2.schema.json` adds the registered v2 payloads and withdrawal control. Runtime artifact contracts have a fixed producer binding; a WP8 rule bundle claiming `producer_wp: "WP4"` is rejected. A withdrawal notice is issued for targets owned by its stated producer and follows the separate checks in Section 17.

### 3.1 Manifest fields

The registered envelope schemas share these required manifest fields; permitted dependency names and payload bindings differ by envelope/profile. `contract_version` follows the payload contract major, not the envelope filename: `pf.withdrawal.v1` uses envelope v2 but retains major 1. Required fields:

| Field | Type | Rules |
| --- | --- | --- |
| `contract_version` | semver string | version of the contract **at emission time**; major MUST match the registered name (`1.0.0` or `2.0.0`) |
| `snapshot_id` | UUID | immutable identity of this delivery; checked as a real UUID by the validator |
| `producer_wp` | `"WP2"` \| `"WP3"` \| `"WP4"` \| `"WP8"` | must match the `contract` binding |
| `generated_at` | RFC 3339 UTC timestamp | deterministic generators pin this value |
| `generator` | `{name, version, seed?}` | reproducibility binding (ADR 0003); `seed` present whenever output is generated |
| `items_checksum` | `"sha256:<64 hex>"` | over the canonical serialisation of `payload` — Section 3.3 |
| `derived_from` | array, min 1 | the Part B objects this payload projects: `source` (e.g. `D3.1`, `T8.3.1`, `WP3/MS3.1`), optional `section`, `status` ∈ `approved`/`draft`/`forthcoming` |
| `dependencies` | object | Section 3.2 — contract name → required snapshot UUID |

Optional fields:

| Field | Rules |
| --- | --- |
| `supersedes` | `snapshot_id` of the previous delivery this replaces; self-reference rejected. This records lineage; activation still requires an explicit complete generation and a profile-specific active pointer |
| `migration_notes` | array of `{from_version, to_version, change}` — **required content** whenever the payload's semantics or IDs changed (major evolution, Section 10) |

`derived_from.source` milestone references MUST carry the WP qualifier (`WP3/MS3.1`), because Part B milestone numbering collides across work packages (WP1/MS3.1 = "Project Completed", WP3/MS3.1 = "Initial Strategic Roadmap").

### 3.2 Dependency pinning

Each contract declares which other contracts' exact snapshots it was built against:

| Contract | dependencies |
| --- | --- |
| `pf.taxonomy.v1` | (none — root) |
| `pf.questionnaire.v1` | taxonomy |
| `pf.roadmap.v1` | taxonomy |
| `pf.rulebundle.v1` | taxonomy, roadmap |
| `pf.feedback.v1` | taxonomy, questionnaire, roadmap, rule bundle |
| `pf.questionnaire.v2` | taxonomy v1 |
| `pf.rulebundle.v2` | taxonomy v1, roadmap v1 |
| `pf.withdrawal.v1` | none; separate control message, never a generation input |

Every referenced snapshot MUST exist in the same validation set, MUST carry the stated contract name, and the closure MUST resolve transitively with consistent IDs. Consequences you can rely on:

- validating a feedback window from Q4 2026 does not require today's taxonomy — you ship the taxonomy snapshot of that period and the set validates;
- an activation is a **generation**: the complete, dependency-closed set of snapshots Pathfinder runs against;
- references resolve against the exact dependency IDs in the supplied set, including historical versions; validation does not replace them with a latest snapshot;
- activation accepts exactly one compatible runtime profile: taxonomy v1 + roadmap v1 + questionnaire/rulebundle v1 **or** questionnaire/rulebundle v2. Feedback and withdrawal control are excluded from activation, and v1/v2 questionnaire or rulebundle majors cannot be mixed in one generation.

### 3.3 Checksum definition

`items_checksum = "sha256:" + SHA256( NFC( json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False) ).encode("utf-8") )`

evaluated with CPython 3. This is deliberately a **Python-defined encoding**, not a claim that arbitrary JSON serialisers agree. Notes:

- **Arrays keep their emitted order.** Re-ordering an array changes the checksum; producers MUST choose an order (e.g. sort by ID) and keep it.
- **NFC normalisation** means `Café` composed and decomposed (U+00E9 vs U+0065 U+0301) produce the same checksum.
- Three conformance vectors live in `contracts/checksum-vectors.json` (`unicode-nfd`, `numeric-and-order`, `escaped`). Any non-Python emitter MUST reproduce them before production traffic.
- The checksum identifies **payload bytes only**. It is not a signature: it does not attest producer authenticity or manifest integrity. Trust comes from the release channel (Section 8) and the audit chain (Section 9).

## 4. ID namespace and stability

All cross-boundary identifiers: `pf:<wp>:<type>:<slug>` where `<wp>` ∈ wp2/wp3/wp4/wp8, `<type>` names the entity kind (`node`, `rule`, `question`, `reg`, `scenario`, …) and `<slug>` matches `[a-z0-9-]{1,64}`.

Stability rules (binding):

1. An ID is assigned **once and never reused**, including after deprecation.
2. Deprecated entities stay visible with `status: "deprecated"` plus `successor` (ID or null) for at least one major contract version.
3. Labels, descriptions and metadata may change at constant ID; identity never changes. **A semantic change at the same ID is a breaking change** requiring `migration_notes`.
4. Split = new IDs + tombstone on the old. Merge = retire one, keep one, record the retired ID in `metadata.id_aliases`.

Stakeholder applicability lists such as `stakeholder_types`, `applicable_stakeholder_types` and `applies_to` accept the relevant ID or the wildcard `"all"` where their payload schema permits it. Other `*_type` fields may be closed enums; the name is not a wildcard rule. Fields `prerequisites`, `compliance_refs`, `dataset_refs` are ID-only — a wildcard there is meaningless and rejected.

## 5. The contracts

Field tables list `name: type [* = required]`. `ref` = ID pattern from the contract's `$defs`.

| Registered contract | Producer | Purpose / schema |
| --- | --- | --- |
| `pf.taxonomy.v1` | WP2 | shared runtime input; `wp2-taxonomy.schema.json` |
| `pf.roadmap.v1` | WP3 | shared runtime input; `wp3-roadmap.schema.json` |
| `pf.questionnaire.v1` | WP4 | `legacy-v1` input; `wp4-questionnaire.schema.json` |
| `pf.rulebundle.v1` | WP8 | `legacy-v1` input; `wp8-rulebundle.schema.json` |
| `pf.feedback.v1` | WP4 | recipient-scoped aggregate output; not activated; `wp4-feedback.schema.json` |
| `pf.questionnaire.v2` | WP4 | `evidence-v2` input; `wp4-questionnaire.v2.schema.json` |
| `pf.rulebundle.v2` | WP8 | `evidence-v2` input; `wp8-rulebundle.v2.schema.json` |
| `pf.withdrawal.v1` | producing WP of the exact targets | attested control message; not activated; `withdrawal.schema.json` |

Sections 5.1–5.5 retain the original v1 payload descriptions. Their 1..5 maturity fields are legacy runtime fields, not an adopted MS4.1 maturity policy.

### 5.1 `pf.taxonomy.v1` — WP2 → everyone

Source: Part B T2.1, D2.1 (M06); positioning axes from WP4/MS4.1. Producer owner: WP2. The root of every dependency closure.

Payload: `dimensions[]`, `stakeholder_types[]`, `scenarios[]`, `capability_vocabulary[]` (all four required).

| dimensions | |
| --- | --- |
| `dimension_id: ref` \* | `pf:wp2:dimension:<slug>` |
| `label` \*, `state_key` \* | `state_key` ∈ governance, data, compliance, infrastructure, capability — the maturity namespace this dimension feeds |
| `positioning_axis` \* | technical \| operational \| regulatory (MS4.1 wording) |
| `scale` | `{min: 1, max: 5}` when present |

| stakeholder_types | |
| --- | --- |
| `stakeholder_type_id: ref` \* | `pf:wp2:stakeholder:<slug>` |
| `label` \*, `status` \* | status ∈ active, deprecated; `successor` nullable ID |
| `ehds_roles` \* | min 1 of: data-holder, data-user, intermediary, regulator, developer (T2.1 role classification) |
| `segment` | free string — T2.1 categories (industry, regulators, researchers, patient organisations, healthcare authorities, …). Open vocabulary; expect an RFC to enum-ify it with an extension mechanism |
| `capabilities` | entries SHOULD come from `capability_vocabulary` |
| `personas[]` | `{persona_id, label, influence, interest}` with influence/interest ∈ low, medium, high (T2.1 influence/interest mapping) |

| scenarios | |
| --- | --- |
| `scenario_id: ref` \* | `pf:wp2:scenario:<slug>` |
| `label` \*, `applicable_stakeholder_types` \* | every entry MUST resolve to an existing stakeholder ID (or `all`) |
| `target_description` | free text |

`capability_vocabulary: string[]` — the closed set of capability tokens that questionnaires may map to and rule conditions may test against. Introduce a token here **before** referencing it anywhere else.

### 5.2 `pf.roadmap.v1` — WP3 → Pathfinder

Source: T3.3 (actions, categories, horizons, responsibilities), D3.1 (M12 dataset catalogue), WP3/MS3.1 (M16) and D3.2 (M36) as successive projections. Producer owner: WP3.

Payload: `nodes[]` and `edges[]` required; `datasets[]` carries the D3.1 catalogue.

| nodes | |
| --- | --- |
| `node_id: ref` \* | `pf:wp3:node:<slug>` |
| `label` \*, `dimension` \*, `maturity_level: int 1–5` \* | dimension ∈ the five `state_key` values; maturity = position on that dimension's 1..5 scale |
| `stakeholder_types` \* | IDs or `all`; every entry MUST exist in the active taxonomy |
| `prerequisites` \* | node IDs; jointly acyclic with edges (Section 6) |
| `source_wp: "WP3"` \*, `source_doc_ref` \*, `confidence: 0–1` \* | `source_doc_ref` names the Part B passage; confidence records evidence strength (D3.2's iterative nature) |
| `action_type` | priority_application, data_foundation, deployment_pathway, semantic_interoperability, governance_action, infrastructure_provision — the six T3.3 categories |
| `time_horizon` | short \| medium \| long (T3.3) |
| `responsibility_notes: array` | "clear responsibilities" per T3.3 |
| `dataset_refs` | dataset IDs in this snapshot's `datasets[]` |
| `status` / `successor` | as Section 4 |

| edges | |
| --- | --- |
| `edge_id`, `from_node_id`, `to_node_id`, `relation_type` \* | relation ∈ prerequisite, enabler, alternative; `required: bool` — a prerequisite is treated as a required edge for cycle detection |

| datasets (D3.1 catalogue) | |
| --- | --- |
| `dataset_id`, `label` \* | `pf:wp3:dataset:<slug>` |
| seven characterisation attributes | `availability` (available/planned/limited/unknown), `suitability`, `quality`, `maturity`, `representativeness`, `completeness` (all 0–1), `ai_act_alignment` (aligned/conditional/gap/unassessed) — exactly the T3.1.1 list |

### 5.3 `pf.questionnaire.v1` — WP4 → WP2 (review) and to Pathfinder (runtime)

Source: WP4 objective ("receive input from WP2"), T4.1 self-evaluation tools. Producer owner: WP4. One snapshot **per stakeholder type** is normal (RFQ F01 requires ≥ 5 supported types); multiple active questionnaires coexist and the validator checks each against the taxonomy.

| field | rules |
| --- | --- |
| `stakeholder_type: ref` \* | MUST exist in the pinned taxonomy |
| `version`, `title`, `target_scenarios[]` \* | scenario IDs MUST exist, and each (stakeholder_type × scenario) pair MUST be supported: either `all` or the stakeholder appears in that scenario's `applicable_stakeholder_types` (RFQ §3.2 "supported stakeholder/scenario combinations" — enforced, not advisory) |
| `review_status` | draft → for-review → approved; WP2 approves by RFC sign-off on the snapshot |
| `questions[]` \* | `question_id: pf:wp4:question:<slug>`, `label`, `question_type` ∈ single_choice/multi_choice/numeric/text, `required: bool`; `options[]` for choice types; `min_value`/`max_value` for numeric |

Question annotations bind answers to state:

- `maturity_dimension`: taxonomy `dimension_id` (or null). When set on a numeric question, the scale **MUST be 1..5** (integer maturity, RFQ §3.2).
- `state_field`: capabilities \| missing_capabilities \| regulatory_flags — which StakeholderState list the answer feeds.
- `capability_maps_to`: maps answer options to `capability_vocabulary` tokens.
- `visible_if`: present in the payload schema, but conditional visibility is not implemented by the runtime; the referential gate rejects a non-null value. Do not deliver a questionnaire that relies on it.

### 5.4 `pf.rulebundle.v1` — WP8 → Pathfinder

Source: T8.2 (guideline, checklist, legal consequences), T8.3.1–3 (framework mapping, interplay, compliance paths), T4.1 ("road legal"). Producer owner: WP8. Depends on taxonomy + roadmap snapshots.

Payload: `references[]`, `rules[]`, `tests[]` (all required).

| references (regulatory registry) | |
| --- | --- |
| `ref_id: pf:wp8:reg:<slug>` \*, `instrument` \*, `status` \* | instrument ∈ EHDSR, GDPR, AI-Act, IVDR, MDR, HTAR, Data-Act, Biotech-Act, national, other; status ∈ in-force, provisional, forthcoming |
| `locator`, `eur_lex_uri` (format uri), `source_doc_ref` | where to find the text |

| rules | |
| --- | --- |
| `rule_id: pf:wp8:rule:<slug>` \*, `rule_type` \*, `priority: int` \*, `status` \* | rule_type ∈ eligibility, exclusion, preference, override; status ∈ verified, provisional |
| `applies_to` \* | stakeholder IDs or `all` — must exist in the pinned taxonomy |
| `condition` \* | recursive boolean tree: `{and: [...]}`, `{or: [...]}`, `{not: {...}}` or atomic `{field, op, value}` with op ∈ eq, ne, gt, gte, lt, lte, in, not_in, contains, exists. Fields are state paths over StakeholderState (dimension state_keys, capabilities, flags) |
| `action` \* | `{title, text}`; optional `node_id` (roadmap node advanced — must exist), `block: bool` (T8.2 legal-condition blocks), `warning` |
| `compliance_refs` \* | registry IDs **in this bundle**. A dangling ref is **not** rejected: it renders the rule's regulatory basis as `unverified` (see 6/7). Do not rely on this — resolve or add the reference |
| `parent_rule_id`, `effective_from`, `effective_until`, `rule_version`, `source_doc_ref` | rule tree + temporal validity (dates respected at evaluation time, Section 8) |

`provisional` status is the honest channel for forthcoming legislation (e.g. Biotech Act per T8.3.1): Pathfinder displays it as unverified and **never** as a legal conclusion.

| tests — executable, not decorative | |
| --- | --- |
| `test_id`, `rule_id` \*, `given` \*, `expect` \* | **Every rule MUST have at least one paired test**, and the validator **executes it**: `given` is a StakeholderState fixture whose fields must be declared state vocabulary; the expectation is checked against the real `ComplianceEvaluator` output. A test that disagrees with the engine fails the delivery (Gate 4) |

### 5.5 `pf.feedback.v1` — WP4 → WP2 / WP3 / WP8 (aggregate telemetry)

Source: T4.2 test drives, D4.3 (M27), T4.3 ("three-fold feedback … shared with the ancillary WPs 2, 3, 8"). Producer owner: WP4. Depends on all four upstream contracts.

| field | rules |
| --- | --- |
| `period: {from, to}` \*, `min_cohort_size: int ≥ 5` \*, `recipient` \* | recipient ∈ WP2, WP3, WP8 — **one snapshot per recipient**; the schema binds recipient to section and **forbids the other sections from being present** (WP8 never sees roadmap telemetry, WP2 never sees rule stats) |
| roadmap.node_stats (recipient WP3) | per node: `visits`, `as_current_position`, `as_target`, `blocked_by_prerequisite_count`, `label_incompleteness_reports`, `cohort_size` |
| roadmap.unsatisfiable_route_ids | nodes whose required routes could not be satisfied |
| rules.rule_stats (recipient WP8) | per rule: `evaluations`, `triggers`, `block_events`, `unverified_marker_count`, `cohort_size`; plus `never_fired_rule_ids` |
| questionnaire.question_stats (recipient WP2) | per question: `answers`, `abandonment_after`, `ambiguity_flags`, `cohort_size` |

Disclosure rules are enforced behaviourally (Gate 4), because aggregates are personal-data-adjacent:

- `cohort_size` < `min_cohort_size` → rejected;
- any count that is non-zero but below the cohort threshold → rejected (prevents re-identification by elimination);
- **rate fields are prohibited** — any numeric key ending in `rate` fails ("rates require a separate disclosure review"). Report counts; ratios can leak.

The threshold is a floor, **not** a substitute for a disclosure review of your own dataset.

### 5.6 `pf.questionnaire.v2` — evidence-aware questionnaire

The registered schema is [wp4-questionnaire.v2.schema.json](../contracts/wp4-questionnaire.v2.schema.json). It shares taxonomy v1, requires major-2 `contract_version` and nonempty migration notes, and is activated only with a compatible v2 rule bundle. Capability questions can record explicit `yes`, `no` and `unknown` findings with answer/evidence provenance. An omitted positive multichoice option is not a negative finding. See Section 17 for implementation and approval boundaries.

### 5.7 `pf.rulebundle.v2` — three-valued rule evaluation

The registered schema is [wp8-rulebundle.v2.schema.json](../contracts/wp8-rulebundle.v2.schema.json). Dependencies remain taxonomy v1 and roadmap v1. Conditions preserve unknown through AND/OR/NOT; bundled tests and live evaluation use the same `evidence-v2` semantics. A verified-looking payload field does not confer legal authority or source-owner approval.

### 5.8 `pf.withdrawal.v1` — attested withdrawal control

The registered schema is [withdrawal.schema.json](../contracts/withdrawal.schema.json), wrapped with `envelope.v2.schema.json`. It targets exact producer/contract/snapshot identities and records a reason plus `source_confirmation`. It is not accepted by snapshot validation/activation as a runtime input. `POST /v2/admin/withdrawals` has a separate administrative intake and attestation requirement; a checksum is not a producer signature. Historical results remain identifiable while their current validity changes (Section 17).

## 6. Referential rules (Gate 3 in full)

| # | Rule | Scope |
| --- | --- | --- |
| R1 | Edge endpoints reference existing nodes | roadmap |
| R2 | Prerequisites reference existing nodes; **edges ∪ prerequisites** required-graph is acyclic | roadmap |
| R3 | `node.stakeholder_types` ∈ taxonomy IDs ∪ {all} | roadmap × taxonomy |
| R4 | `scenario.applicable_stakeholder_types` ∈ taxonomy IDs ∪ {all} | taxonomy |
| R5 | Questionnaire stakeholder × scenario combinations supported by taxonomy | questionnaire × taxonomy |
| R6 | Rule `applies_to` ∈ taxonomy IDs ∪ {all} | rulebundle × taxonomy |
| R7 | Rule `action.node_id` ∈ roadmap IDs | rulebundle × roadmap |
| R8 | `compliance_refs` resolve inside the bundle's `references`; unresolved → `unverified` warning, never rejection | rulebundle |
| R9 | `maturity_dimension` ∈ taxonomy `dimension_id`s | questionnaire × taxonomy |
| R10 | Every rule has ≥ 1 paired test; every test's `rule_id` exists | rulebundle |
| R11 | Numeric maturity questions use scale 1..5 | questionnaire |
| R12 | legacy runtime `maturity_level` ∈ 1..5 integers; this does not define an MS4.1 maturity scale | roadmap / legacy maturity fields |
| R13 | `dependencies` closure resolves: named snapshots present, contract names agree, transitive | all |

Cross-document checks use the exact dependencies named by each snapshot. A dependency on a historical snapshot is valid when that exact contract/UUID and its consistent closure are supplied. R13 rejects missing, misnamed or conflicting dependencies; it does not silently substitute the newest version. Runtime activation and lifecycle validity add separate checks beyond this validation set.

## 7. Validation gates

| Gate | What it proves | Mechanism |
| --- | --- | --- |
| 1 · Schema | envelope shape, closed contract enum, producer binding, payload fields, enums, patterns | JSON Schema Draft 2020-12, offline (payload schemas inline-resolved) |
| 2 · Checksum | payload bytes match `items_checksum` under the Section 3.3 definition | recomputed, never trusted |
| 3 · Referential | R1–R13 above | `boundary_validation.referential_checks` |
| 4 · Behavioural | duplicate IDs within a snapshot; **paired rule tests executed** against the real evaluator; feedback cohort thresholds + count suppression + rate prohibition | `boundary_validation.behavioral_checks` |

Commands:

```sh
# validate the golden samples (what CI runs on every schema/sample change)
python3 scripts/validate_contracts.py

# validate the separate evidence-v2 runtime sample set
python3 scripts/validate_contracts.py --snapshot-dir contracts/samples/v2

# validate a delivery: directory must contain the snapshot plus its full dependency closure
python3 scripts/validate_contracts.py --snapshot-dir path/to/delivery

# non-zero exit + exact field-path error messages; this exit code is your release gate
```

The CLI reads `*.snapshot.json` directly in the selected directory; it does not recurse into v2 samples or import `withdrawal.notice.json`. The separate control example is checked by `validate_withdrawal_notice`, not `validate_documents`. The validator never activates anything — it only judges. Activation is Pathfinder's (Section 8).

## 8. Delivery and activation flow

1. **Produce.** You emit `*.snapshot.json` into your release channel — git tag, artefact store, or the shared consortium folder `/snapshots/<contract>/`. Content-addressed storage recommended (checksum = filename is fine).
2. **Self-validate.** Your CI runs the delivery mode above on every emission. Our CI replays it. Identical code, so identical verdicts.
3. **Hand over.** The validating snapshot set is the handover. No secondary PDF/e-mail format is normative; the narrative Part B deliverable carries `derived_from` links, not replacements.
4. **Activate.** An administrator submits the complete compatible generation to `POST /v1/admin/import` or `POST /v2/admin/import` (`{"snapshots": [...]}`). Both technical import routes recognize registered runtime profiles; the route version does not convert the payload's semantics. Pathfinder builds and validates the generation, then — in PostgreSQL mode — commits snapshot identities, the immutable generation record, the profile-specific active pointer and an audit event **in one transaction**. Legacy per-WP import endpoints are disabled in that mode. Production `evidence-v2` writes additionally require recorded semantic approval.
5. **Pin.** Every assessment session created after activation pins the exact snapshot IDs **and the UTC evaluation date** it ran against. Later activations never mutate an existing session's questionnaire, roadmap or rules (RFQ F07/F08 reproducibility).
6. **Effective dates.** At evaluation time, rules outside `effective_from`/`effective_until` are excluded and the affected recommendation carries the `unverified` regulatory state. Provisional rules, unresolved `compliance_refs`, `forthcoming` instruments and missing references likewise render unverified; an otherwise-ready result is marked `degraded`, and a blocked result stays `blocked` while exposing unverified separately.
7. **Result and lifecycle.** A generated result binds the answer revision, exact input set, profile and semantics version. Read a selected historical result without replacing its answers with current ones; observe withdrawal/current validity separately. A new answer revision or later source withdrawal does not rewrite the original result. Section 17 lists the typed conflict and unavailable responses.

## 9. Runtime modes and production requirements

| Concern | `memory` (development) | `postgres` (production — required) |
| --- | --- | --- |
| Enable | `BOUNDARY_STORAGE=memory`, explicit | `ENVIRONMENT=production` **fails startup** unless `BOUNDARY_STORAGE=postgres` |
| Storage | process memory, lost on restart | immutable snapshot + generation/result history; active pointer per runtime profile |
| Activation | in-process swap | snapshot identities + generation + pointer + audit event in one transaction |
| Concurrency | in-process revision/lock checks | sessions carry an optimistic `revision`; conflicting writes get a conflict response, never a silent overwrite |
| DB failure | — | **no fallback to memory**; database errors surface as a dedicated handler response |
| Tokens | may coincide | `PATHFINDER_DEMO_TOKEN` ≠ `PATHFINDER_ADMIN_TOKEN`, both required, else startup fails |
| Migration | n/a | idempotent, run **before** (re)starting workers: `DATABASE_URL=... python scripts/migrate_boundary_storage.py` |

Production data path: WP snapshot → validated compatible generation → PostgreSQL (authoritative) → workers read the profile-specific active pointer → assessments/results pinned to exact inputs and revisions. The graph backend is `InMemoryRoadmapGraph` (`graph_backend: inmemory`); PostgreSQL supplies durable boundary/lifecycle storage, not an AGE graph requirement. The legacy WP2/WP3-derived readiness flow without submitted answers is demo-only; it does not provide production evidence-v2 or MS4.1 approval.

## 10. Versioning and change governance

- **Additive change** (new optional field, new enum member where absence-safe): propose a minor `contract_version` change and update schemas, consumers and fixtures through RFC. Closed enums and `additionalProperties: false` mean compatibility must be demonstrated; an old validator is not assumed to accept a new field.
- **Breaking change** (renamed/removed field, changed semantics, tightened pattern): publish a separately registered `pf.<name>.vN` via RFC, with nonempty `migration_notes` for a new major and an agreed **overlap window**. Validate v1 and v2 fixtures against their own schemas/profiles and preserve original results. The implemented questionnaire/rulebundle v2 profile is described in Section 17; mixed majors in one activation are rejected.
- **Content updates** (new roadmap node, corrected rule) are *not* version changes — they are new snapshots with `supersedes`. D3.2 (M36) is a roadmap content version, not a format change.
- **RFC procedure:** a markdown PR touching `contracts/` proposing schema diff + migration note + updated golden samples. Approval = sign-off of the producer owner **and** the consumer owner(s) (Section 11). Disagreement escalates to the WP4 lead at the next consortium call. The `contracts/` tree is the single source of truth; generated adapters/schemas elsewhere MUST be derived from it.
- **Planning baseline:** draft at kick-off → proposed schema baseline at **M1** → proposed content flow from **M3**. These milestones do not establish that producer sign-off or production semantic-v2 cutover has occurred; record actual approval separately. After an agreed freeze, schema change is by RFC.

## 11. Obligations per work package

| WP | Must build | First delivery | Minimum interface surface |
| --- | --- | --- | --- |
| WP2 | taxonomy exporter + questionnaire review channel | D2.1 (M06) | IDs for the five stakeholder segments + roles + scenarios; capability vocabulary before questionnaire freeze; RFC sign-off on `review_status: for-review` snapshots |
| WP3 | roadmap exporter (D3.1 catalogue + nodes/edges) | D3.1 (M12), WP3/MS3.1 (M16) | stable node IDs, prerequisite/edge closure, seven dataset attributes; producer-owned export with validated dependencies |
| WP4 | questionnaire snapshots (≥ 5 stakeholder types) + feedback × 3 recipients per period | F01 set; feedback first at D4.3 window | combination support per RFQ §3.2; recipient-scoped, count-only feedback; cohort review |
| WP8 | rules-as-data bundle + paired executable tests | T8.2/T8.3.1 projection (v0 provisional OK) | every rule executable-tested; use `provisional` + forthcoming instruments honestly rather than forcing a false `verified` |

Every WP: add `python3 scripts/validate_contracts.py --snapshot-dir …` to your CI as a blocking step, and treat the validator's exit code as the only format arbitre.

## 12. Non-goals

- No ontology/Semantic-Web formats; JSON Schema only.
- No central data lake; the active generation lives inside Pathfinder's boundary store.
- No multilingual contracts in v1 (English slugs + labels; `metadata` is reserved so locale maps can arrive without contract change).
- No cross-language checksum claim beyond the three published vectors.
- No producer signature in either registered envelope; channel authorization and attested withdrawal intake do not turn a checksum into authentication. Signing would require a separate protocol decision.
- No activation or execution of the MS4.1 draft methodology by this protocol revision. Its `/v3/methodology/*` records are design-only and are not accepted as arbitrary `SnapshotEnvelope` payloads.
- WP5/WP6/WP7 interactions (pilot scenarios, validation data, lessons learnt) are delivered through T4.2/T4.3 validation reporting, not through contracts; they become boundary contracts only by RFC if a machine consumer emerges in Pathfinder.

## 13. Grounding in Part B (traceability)

Each contract projects named Part B objects; `derived_from` binds entities to their source:

| Contract | Part B anchors |
| --- | --- |
| taxonomy | T2.1 (segments, role classification, needs, influence/interest), D2.1 (M06), MS4.1 axes |
| questionnaire | WP4 objective (input from WP2/WP3), T4.1 self-evaluation tools |
| roadmap | T3.1.1 (dataset attributes), T3.3 (action categories, horizons, responsibilities), D3.1 (M12), WP3/MS3.1 (M16), D3.2 (M36) |
| rule bundle | T4.1 ("road legal"), T8.2 (guideline + checklist + legal consequences), T8.3.1 (framework mapping incl. forthcoming Biotech Act), T8.3.2 (interplay EHDSR × AI-Act × IVDR/MDR × HTAR), T8.3.3 (compliance paths) |
| feedback | T4.2 (test drives), T4.3 (three-fold feedback to WP2/WP3/WP8), D4.3 (M27) |

## 14. File inventory

```text
contracts/
  envelope.schema.json              manifest + closed contract enum + producer bindings
  envelope.v2.schema.json           registered v2 payload and withdrawal bindings
  ids.md                            ID rules (Section 4, normative copy)
  checksum-vectors.json             Gate-2 conformance vectors
  wp2-taxonomy.schema.json          pf.taxonomy.v1
  wp3-roadmap.schema.json           pf.roadmap.v1
  wp4-questionnaire.schema.json     pf.questionnaire.v1
  wp8-rulebundle.schema.json        pf.rulebundle.v1
  wp4-feedback.schema.json          pf.feedback.v1 (recipient-scoped)
  wp4-questionnaire.v2.schema.json  pf.questionnaire.v2
  wp8-rulebundle.v2.schema.json     pf.rulebundle.v2
  withdrawal.schema.json           pf.withdrawal.v1 (separate control)
  samples/*.snapshot.json           7 legacy snapshots (one validator set)
  samples/v2/*.snapshot.json        4 evidence-v2 snapshots (separate validator set)
  samples/v2/withdrawal.notice.json 1 synthetic attested control example
pathfinder/core/contract_registry.py registered contracts and compatible runtime profiles
pathfinder/core/boundary_validation.py   the four gates (single implementation)
pathfinder/core/boundary_runtime.py      generation assembly from validated snapshots
pathfinder/adapters/boundary.py          boundary → runtime question mapping
pathfinder/core/repositories/boundary_store.py  PostgreSQL store, generations, revisions
scripts/validate_contracts.py        thin CLI shim over the gates
scripts/migrate_boundary_storage.py  idempotent production migration
docs/15_wp_boundary_contracts.md     design rationale (why each rule exists)
docs/reviews/16_…                    xiaolong review + P0 fix log (lineage)
docs/18_pathfinder_openapi.{json,yaml} complete runtime + planned methodology design
docs/18_pathfinder_swagger.html     read-only offline view of the same complete design
docs/design/ms41-v03-openapi/        catalogue, overlay, constructed examples, source index
docs/wp_boundary_contracts_rev4.html Chinese overview of this revision (rev3 preserved)
```

## 15. FAQ (the five questions we expect)

**Q: We keep our roadmap in Notion/Excel. Compliant?** A: Yes — export to `pf.roadmap.v1` via a small emitter. Only the snapshot is binding.

**Q: A node's meaning changed but the ID must stay for our internal links.** A: Impossible under rule 4.3: semantic change at a constant ID = breaking change = `migration_notes` + RFC. Allocate a new ID and deprecate the old with `successor`.

**Q: Can we send the file by e-mail and import it manually?** A: The e-mail can carry it; validity is the validator's exit code. Manual import exists (`POST /v1/admin/import`) but your CI must already be green.

**Q: Our legal text lands after M12.** A: Expected. Emit v0 with `provisional` status and `forthcoming` instruments; Pathfinder renders unverified honestly. Update via `supersedes` when in force.

**Q: Why can't our feedback include "abandonment rate"?** A: Rates over small cohorts are re-identification vectors. Publish the two counts and let each recipient compute ratios under its own review.

## 16. Complete JSON samples

The HTML edition embeds all 12 JSON files from `contracts/samples/`: 7 legacy runtime/feedback snapshots, 4 evidence-v2 runtime snapshots and 1 separate withdrawal control example. Each retains its `contract`, `manifest` and `payload`. The two snapshot sets are validated separately; the control notice uses its own validator. These are illustrative fixtures, not approved partner deliveries, actual source-owner confirmation or verified legal guidance.

Expand a sample to read its JSON, or copy or download the complete file. All sample contents are embedded in the HTML, so viewing, copying and downloading work offline. The source JSON files remain authoritative; running `python3 scripts/build_protocol_html.py` refreshes the embedded copies.

### 16.1 Source files

- [WP2 stakeholder taxonomy](../contracts/samples/wp2-taxonomy.snapshot.json)
- [WP3 roadmap](../contracts/samples/wp3-roadmap.snapshot.json)
- [WP4 questionnaire](../contracts/samples/wp4-questionnaire.snapshot.json)
- [WP8 regulatory rule bundle](../contracts/samples/wp8-rulebundle.snapshot.json)
- [WP4 feedback to WP2](../contracts/samples/wp4-feedback-wp2.snapshot.json)
- [WP4 feedback to WP3](../contracts/samples/wp4-feedback.snapshot.json)
- [WP4 feedback to WP8](../contracts/samples/wp4-feedback-wp8.snapshot.json)
- [Evidence-v2 taxonomy](../contracts/samples/v2/wp2-taxonomy.snapshot.json)
- [Evidence-v2 roadmap](../contracts/samples/v2/wp3-roadmap.snapshot.json)
- [Evidence questionnaire v2](../contracts/samples/v2/wp4-questionnaire.snapshot.json)
- [Three-valued rule bundle v2](../contracts/samples/v2/wp8-rulebundle.snapshot.json)
- [Withdrawal control example (separate intake)](../contracts/samples/v2/withdrawal.notice.json)

### 16.2 Embedded JSON

<!-- CONTRACT_SAMPLES -->

## 17. Implemented semantic profiles and withdrawal control

Status: internally implemented with synthetic examples; affected-WP approval and production cutover remain pending in [the RFC](rfcs/pathfinder-semantic-v2.md). The versioning obligations in section 10 still apply.

| Profile / message | Contracts | Consumer behavior |
| --- | --- | --- |
| `legacy-v1` | taxonomy v1, roadmap v1, questionnaire v1, rulebundle v1 | Original interpretation during the agreed overlap. |
| `evidence-v2` | taxonomy v1, roadmap v1, questionnaire v2, rulebundle v2 | Three-valued conditions and per-capability evidence. Mixed or unsupported majors are rejected. |
| `pf.withdrawal.v1` | Separate control envelope with exact targets and source confirmation | Not a runtime input and never eligible for activation. |

A v2 capability question uses `capability_id`, `single_choice` and the options `yes`, `no`, `unknown`. Positive multichoice omission remains unknown; explicit negative answers alone create absent findings. Each finding retains its answer IDs, evidence references, source and verification status. Self-report remains unverified when completeness is 1.

Rule AND/OR/NOT preserve unknown. A blocking unknown yields `degraded` plus `conditional_direction` and `missing_information`; known blockers take precedence. Missing information does not execute an action, and irrelevant unknown branches do not become required tasks. Paired import tests and live evaluation use the same profile.

Runtime examples live under `contracts/samples/v2/*.snapshot.json`; `contracts/samples/v2/withdrawal.notice.json` is the separate synthetic control example. The embedded samples in Section 16 retain their relative paths so old and new majors remain distinguishable. These examples do not constitute source-owner confirmation.

The same complete runtime batch can be submitted to `/v2/admin/import`; the existing technical import endpoint also understands registered profiles. `POST /v2/admin/withdrawals` requires administrator authorization and an attestation that the source owner's confirmation material was checked. The notice records a material checksum/reference and a checksum of exact targets. Producer labels and checksums alone do not authenticate the source.

Results bind `result_id`, `answer_revision`, original answers/findings, actual `input_set`, profile, semantics version and evaluation date. `content_hash` describes deterministic output; result identity and `current_validity.lifecycle_revision` are separate metadata. Changing answers invalidates the current result reference, while explicit historical reads keep original evidence. v2 report reads never implicitly recompute, including for legacy sessions. The v2 assessment response exposes `result_history` IDs. A migrated unbound result returns its original output with `readiness_snapshot: null` and unavailable original answer evidence, labelled as historical.

| Condition | Response |
| --- | --- |
| Valid conditional or blocked evaluation | 200, with distinct recommendation kind and evidence |
| Input withdrawal | 409 `INPUTS_WITHDRAWN`, including a typed `current_validity` observation with exact affected versions and reasons |
| Concurrent answer update | 409 `ANSWER_REVISION_CONFLICT` on v2 |
| Notice identity reused with different content | 409 `NOTICE_IDENTITY_CONFLICT` |
| No result for current answers | 409 `RECOMMENDATION_REQUIRED` |
| Closed v1 writes or unsafe legacy projection | 409 `MIGRATION_REQUIRED` |
| Production v2 writes before recorded approval | 409 `SEMANTIC_APPROVAL_REQUIRED` |
| Lifecycle database unavailable | 503; no cached validity success |

JSON, HTML, React and FHIR use one selected result and one validity observation. FHIR resources bind the result and answer revision; historical QuestionnaireResponse answers are not replaced by current answers. See the [runbook](runbooks/pathfinder-semantic-cutover.md) for the exact R4 status policy, migration rehearsal, local acceptance evidence and release gates. The existing feedback contract must not count unknown as false; additional v2 aggregation semantics require a separate agreement.

## 18. MS4.1 draft v0.3 — planned methodology boundary

The complete offline OpenAPI design is **`0.3.0-design`** (OpenAPI 3.1.0), with **66 paths, 89 operations and 168 reusable schemas**. It combines 31 implemented runtime operations with **35 planned `/v3/methodology/*` paths / 58 operations**. Every methodology operation is marked `x-implementation-status: planned` and uses profile `ms41-v0.3-draft`. These operations are not registered or callable; online `/docs` and `/openapi.json` remain runtime-only. The offline Swagger is read-only and disables request execution.

The frozen design sources are [catalogue](design/ms41-v03-openapi/catalogue.json), [overlay](design/ms41-v03-openapi/overlay.json), [constructed examples](design/ms41-v03-openapi/examples.json) and [source index](design/ms41-v03-openapi/source-index.json). They describe a future interface, not a third implemented evaluation profile or an extension accepted by the current snapshot importer.

### 18.1 Candidate content and cross-WP confirmation

| Area | Draft design | Boundary / confirmation limit |
| --- | --- | --- |
| Catalogue | 10 candidate domains and 30 criteria (`M51-D01`–`M51-D10`, `M51-C001`–`M51-C030`) | catalogue version `ms41-v0.3-draft`; review and actual rule adoption are separate records |
| Profiles | 8 functional profiles, 7 activity profiles and their crosswalk | WP2 confirmation pending; these labels select questions and handovers, not access rights; do not silently map them onto `pf:wp2:*` IDs |
| Objectives / roadmap | scoped case purpose, objects, stage and period; formal and candidate objective references remain distinct | WP3 objective mapping (`M51-C002`) and formal targets remain pending; do not create a fictitious WP3 node or infer a target from a candidate value |
| Regulatory / blueprint prerequisites | exact source version and locator, confirmation/review status | controlling blueprint (`M51-C013`), applicable scope permission (`M51-C008`) and affected-WP confirmations remain explicit prerequisites |
| Maturity | candidate domain links only | adoption pending, `scale: null`, `aggregation: null`; existing runtime 1..5 fields do not adopt an MS4.1 scale or overall score |
| Feedback / knowledge | scoped feedback, disposition and reviewed reuse conditions | current `pf.feedback.v1` remains recipient-scoped aggregate telemetry; no automatic conversion to methodology records or a new feedback contract |

The planned surface covers catalogue/profile-set versions, scoped cases and scope revisions, assignments, applicability, evidence, independent reviews, frozen assessments and reports, actions, indicators, observations, reassessments, comparisons, knowledge and feedback. A future record-to-snapshot mapping requires an explicit RFC and producer/consumer agreement; no `MethodologyV3*` schema is a registered `pf.*` payload merely because it appears in the offline OpenAPI.

### 18.2 Evidence, decisions, monitoring and access

- **Keep evidence within scope.** Record provenance, period, object/condition coverage, access and retention conditions, expiry, sufficiency, limitations and conflicts. Prefer permitted references or inspection records to copied raw health data. A plan or intended procedure does not establish operational execution.
- **Retain uncertainty.** Candidate condition outcomes are `PASS`, `FAIL`, `UNKNOWN`, `NOT_REQUIRED`; criterion verdicts are `MET`, `NOT_MET`, `UNKNOWN`, `NOT_APPLICABLE`. A reviewed case-specific exclusion is required for non-applicability. Missing evidence does not establish success or failure; conflicting material is reviewed explicitly.
- **Separate actual decisions.** The future evaluator derives candidate criterion verdicts from checked inputs, rather than accepting a client-supplied final verdict. Assessor interpretations retain contributors and sources. Software evaluation, independent review, rule adoption, action acceptance/completion and release decisions remain distinct attributed facts.
- **Preserve history.** Reference exact scope, catalogue/profile versions and input revisions. A planned PUT appends a revision using `expected_revision`; reassessment creates a new linked result and an explained comparison. Existing v1/v2 results are unchanged, not assessed under this methodology and not inferred as comparable M51 baselines.
- **Interpret indicators carefully.** `M05-I03` describes checked scope-matched evidence coverage; `M05-I08` describes checked completion evidence for actions due for verification. Neither is a maturity score. `M05-I12` definition, unit and denominator await WP3 confirmation. Separate definitions from observations and formal targets from candidate targets. Comparisons require compatible definitions, units, populations and periods or a documented conversion; observed change alone is not causal attribution.
- **Do not infer authority from a label or token.** `x-access-requirements` identifies intended case/review functions with mapping status pending. A WP profile or current demo/admin Bearer token does not establish future case permission, review independence or legal authority. Permission to discover evidence does not imply permission to read, reuse or disclose it.

### 18.3 Source provenance and outstanding adoption

Source draft: `docs/design/MS4.1_Draft_Monitoring_Evaluation_Guidelines_v0.3.docx`, version 0.3, dated **27 November 2026**, approval pending. SHA-256: `4b16d041a134d975106581589a58b0070335af8d7c365971776a17283cbc3ca6`.

The frozen source index preserves **188 matched paragraph excerpts**. Locators are 1-based document-order `w:p` elements in `word/document.xml`, including tables; they are not page or physical-line numbers. CI checks the frozen index, not the original DOCX. Original v1.3, full A1, the Operating Guide, affected-WP confirmations, formal targets and maturity adoption remain pending. Constructed examples do not demonstrate software execution, actual approval or source-owner confirmation.

## 19. Rev4 editions and regeneration

| Artifact | Role |
| --- | --- |
| [16_wp_boundary_data_protocol.md](16_wp_boundary_data_protocol.md) | human-readable protocol source; implemented profiles and planned methodology boundaries |
| [16_wp_boundary_data_protocol.html](16_wp_boundary_data_protocol.html) | offline English edition, including the complete 12 JSON examples |
| [wp_boundary_contracts_rev4.html](wp_boundary_contracts_rev4.html) | Chinese Rev4 overview; `wp_boundary_contracts_rev3.html` is retained unchanged as the historical edition |
| [18_pathfinder_openapi.yaml](18_pathfinder_openapi.yaml) / [JSON](18_pathfinder_openapi.json) | equivalent complete runtime-plus-design OpenAPI artifacts |
| [18_pathfinder_swagger.html](18_pathfinder_swagger.html) | read-only offline Swagger of the same design |
| [Public interface Confluence page](https://edmf.atlassian.net/wiki/spaces/S/pages/15433730) | published overview and pinned artifact links |

Regenerate the protocol HTML from this Markdown using the existing HTML shell; refresh the complete OpenAPI and Swagger when their source changes:

```sh
python3 scripts/build_protocol_html.py
python3 scripts/build_openapi.py --check
python3 scripts/build_swagger_ui.py --check
python3 scripts/validate_contracts.py
python3 scripts/validate_contracts.py --snapshot-dir contracts/samples/v2
```

The protocol revision does not change any JSON Schema, register a new runtime contract or approve production cutover. The registry, payload schemas, validator, runtime profile rules and the separate methodology sources retain their respective responsibilities.

---

*End of protocol, Rev4. Deviations, errata and extensions: RFC against the relevant runtime contract or methodology design, per Section 10.*
