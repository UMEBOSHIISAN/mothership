# Changelog

## 0.5.0.dev1 — reviewed decision binding and merge preconditions (2026-12-04)

- Record retained review request ID, canonical digest and closed host context in
  a new v1 approval ledger row. Revalidate the binding on ledger and evidence
  reads; keep direct Core v0 decisions and historical rows readable. This does
  not authenticate a human identity.
- Require an expected base commit SHA for new `github.merge_pr` actions. Check
  it at initial and pre-dispatch GET and compare it with the observed merge
  commit's first parent during independent read-back. Historical five-field
  actions remain read-only. GitHub PUT has no atomic base-SHA condition.
- Recheck live expiry after durable attempt start and immediately before the
  one PUT. A late or drifted attempt remains unresolved without a PUT, retry,
  reconsume, or authority renewal. The check does not prove GitHub received the
  request before expiry.
- Add the public API `record_reviewed_action_decision` (#81).
- Compatibility-affecting change (#81): the host-side GET response must now
  include `base_sha`, and the Agents SDK, OpenClaw and owner entry points require
  the `expected_base_sha` argument.
- Add diagnostic phases `pre_dispatch_guard`, `pre_dispatch_guard_transport` and
  `pre_dispatch_guard_returned` (#81).
- Add the read-back reason `base_sha_mismatch` and its guidance text (#81).
- Show `expected_base_sha` on the target line of `--human` output (#86).
- Show the binding as `not supplied` for saved results without an execution
  record, including the older format (#87).
- Give a conclusion and the next place to check for each kind of incomplete
  saved result (#88).
- For `reconciliation_required` without a Receipt, add steps for tracing the
  attempt record (#89).
- Add a conclusion sentence that distinguishes Receipt `FAILED` with Verification
  `CONFIRMED` (#90).
- Pair Core `0.5.0.dev1`, companion `0.3.0.dev1`, and adapters `0.1.0.dev1`
  from one checkout. The published `v0.5.0.dev0` assets are unchanged.
- Published 2026-12-04 as tag `v0.5.0.dev1` with seven Release assets.

## 0.5.0.dev0 — portable action review candidate

- Add the offline `inspect-result` reader for saved reference results. It keeps
  legacy and v1 records distinct, checks optional separately retained action
  and input digests, and gives bounded rejection reasons and next read-only
  checks without inventing missing approval or consume evidence.
- Add an explicit Harness handoff through the retained Session, with a
  synthetic default and opt-in GitHub CLI authentication for one bounded live
  route. The 2026-10-29 isolated PR #70 canary is one observed route, not
  general host acceptance or a medical qualification.
- Expose finite Session failure diagnostics in Python and an opt-in Node owner
  path. Preserve UNKNOWN, no automatic retry, and no authority from evidence
  inspection. Keep optional host and Node wrapper tests in the CI matrix.
- Fail closed before filesystem access when required no-follow flags are
  unavailable. Keep the six synthetic recipient cases and three-wheel
  distribution tests as regression evidence.
- Add pure `build_review_request()` and `validate_review_response()` APIs and
  closed JSON schemas. Bind review responses to the live frozen action, its
  expiry, request ID and host-supplied session/actor/generation/scope context.
- Preserve empty scope, reject stale context and rehashed action/expiry changes,
  and reuse the existing ledger and one-use consume boundary without changing
  their records or public APIs.
- Add an offline real-ledger/companion example with simulated decisions, context
  drift rejection, replay rejection and separate Receipt/UNKNOWN Verification.
- Document Dots, OpenClaw, Agents SDK, LangGraph, Lobster, MCP and Harness
  integration routes; refresh bilingual explanatory diagrams, posters and GIFs.
- Pair companion `0.3.0.dev0` with exact Core `0.5.0.dev0`. The companion change
  is dependency metadata; it adds no executor behavior or host callback.
- Add optional `mothership-adapters 0.1.0.dev0`: retained Session, Agents SDK,
  LangGraph, supplemental Harness lease observation, bounded evidence CLI/MCP,
  selected OpenClaw and embedded Lobster wrappers, and a repository-local Dots
  inspection skill. Reuse Core decision/consume and companion attempt ledgers.
- Qualify pinned public SDK/local fixture/subprocess seams with synthetic
  transport. Preserve no retry, terminal UNKNOWN and separate Verification;
  no full gateway, Dots runtime, credential or live-effect qualification follows.
  Context checks are best-effort observations, not atomic revocation fences or
  durable cross-process resume. No new operation profile is included; tagged
  GitHub Releases, not this changelog entry, determine publication status.

## 0.4.3.dev0 — local Option A candidate

- Preserve the published v0.4.2 documentation, assets and release history.
- Separate optional GitHub transport into mothership-github 0.2.0.dev0, pinned to Core 0.4.3.dev0.
- Bind one-shot execution attempts to consumed Core authority; preserve unknown external outcomes and reject contradictory failure receipts.
- Document preflight-only base checks, consume-time TTL, and executor-observed success limits. No consumer cutover or publication is implied.
- Add opt-in `--verify-result --save-result` evidence retention to the source-checkout
  reference consumer. Preserve action, execution, and independent read-back events
  in a private, exclusively created `result.jsonl`; save failures remain errors
  without replaying the operation or promoting incomplete evidence to success.

## 0.4.2 - 2026-09-11

- Added an offline Authority Core walkthrough (`examples/authority_core_walkthrough.py`)
  that freezes one supported action, derives its display, records a synthetic
  approval fixture in a temporary ledger, consumes it once, and demonstrates
  replay rejection. It performs no human approval ceremony, no GitHub contact,
  and loads no credentials. This walkthrough is a source-checkout entry point;
  it is not included in the v0.4.1 tag or wheel and is not added to the wheel
  in this release either.
- Distinguished the current onboarding path from the legacy 0.2
  protocol-composition demo in the README quickstart.
- Updated the README asset-build dependency from Pillow 11.3.0 to 12.3.0,
  regenerated the four bilingual GIF/PNG outputs, and refreshed their checksum
  entries. This is asset-generation-time maintenance only; Pillow is not added
  to the runtime dependency set.
- Closed remaining public-truth documentation gaps and clarified the purpose
  and authority/results boundary in the README.
- Added a regression test that detects unexpected socket attempts during the
  offline Authority Core walkthrough, closing a gap where the walkthrough's
  "no external contact" claim was previously undocumented by a test.
- No runtime Authority Core behavior changed. No new operation profile,
  executor, or approval-transport relaxation was added.

## 0.4.1 - 2026-09-04

- Reworked the public README as a Japanese-first reference-implementation landing page.
- Added a factual English counterpart and reduced `docs/ja/README.md` to a compatibility pointer.
- Corrected public claim boundaries and removed stale showcase links and asset references.
- Documented the bounded PR #18 result without expanding it into a general safety or production claim.
- No runtime behavior change.

## 0.4.0 - 2026-09-02

- Added strict, closed consequence-proposal, external-action receipt, and separate read-only verification contracts
  for the existing `github.merge_pr` operation profile, including exact receipt/verification binding and public
  validation facades. The package still ships no executor, verifier producer, or generic external-action command.
- Hardened displayed decision text and file-boundary checks, and aligned external-action identifiers with the existing
  Action Authority identifier grammar without weakening unknown-field closure.
- Published a bounded public record for one GitHub merge canary while separating public facts from privately
  retained lifecycle commitments and preserving the documented limits on reproducibility and generalized safety.
- Refreshed the public product-boundary documentation and clone-verifiable tracked-file checksum manifest.

## 0.3.1 - 2026-08-30

- Made the original whale mark the single README hero and recorded its human origin.
- Documented the current three-plane responsibility map and the public-protocol/private-policy boundary without
  adding runtime integration or execution authority.
- Refreshed the clone-verifiable tracked-file checksum manifest.

## 0.3.0 - 2026-08-28

- Extended the CI matrix to Python 3.14 and kept the broken-pipe CLI regression
  test compatible with argparse's newer output-stream probing.
- Added the Decision Card / Decision Approval contracts (`evidence/contracts/decision-card.v0.schema.json`,
  `evidence/contracts/decision-approval.v0.schema.json`) and `validate_decision_approval_binding()`, exported from
  `mothership.contracts`. A Decision Approval binds to exactly one Decision Card by canonical-JSON SHA-256 digest and
  `decision_id`; both schemas fix `authority_effect: false` and `execution_effect: false`. This is a distinct primitive
  from the existing `decision` (frontdoor routing recommendation) and `approval-event` (invocation/execution-side
  evidence) schemas. Library-level only; no CLI subcommand yet.
- Added the current Action Authority core through `mothership.action_authority`: core-issued `FrozenAction`, canonical
  action digest, fixed ten-minute TTL, exact action ID/hash decision transport, and the closed `github.merge_pr`
  operation profile. Human display fields are derived from validated execution parameters. The action digest excludes
  expiry, so callers must use a fresh action ID and correlate responses to the exact live issuance.
- Added the dedicated authority-action approval/consume contracts and locked ledger. Caller-attested approve/reject
  decisions bind to one exact action; event writes are file-fsynced, and replay rejection holds within one trusted,
  non-rollbackable live ledger history. Human identity, monotonic ledger history, and crash durability of a new ledger
  directory entry remain integration responsibilities.
- Recorded an operator-observed physical `github.merge_pr` event through a separately bounded executor path. The prose
  record is not independently reproducible; the default CLI does not ship a general consequential executor or GitHub
  mutation command.
- Reclassified Frontdoor/WGM/Router/Secretary as the preserved 0.2 protocol compatibility surface and the earlier
  routing, safety, registry, and invocation ledger as legacy compatibility. No protocol bytes or compatibility APIs
  changed.

## 0.2.1 - 2026-08-11

- Restored the public architecture diagrams and added deliberate, read-only
  diagnostic guidance.
- Added public issue forms and a Code of Conduct.
- Clarified the ecosystem constellation and kept the demo explicitly free of
  authority and execution effects.
- Hardened the public-package scan so staged checks do not traverse `.git`.
- Expanded CI coverage to every push and corrected the workflow syntax.

## 0.2.0 - 2026-08-09

- Made Mothership an installable integration hub while keeping Agent Frontdoor,
  Workflow Governance Model, Mothership Router, and Secretary TUI independently
  adoptable.
- Added an immutable registry and offline validation for four versioned ecosystem
  protocols, plus a deterministic `protocol-composition-only` demo.
- Added public Python APIs and a read-only CLI for resource verification,
  protocol inspection, validation, deliberate diagnostics, and the synthetic demo.
- Rebuilt the English and Japanese product guides with tested installation,
  architecture, lifecycle, compatibility, contribution, and security guidance.
- Added reproducible synthetic conformance measurements and exact claim boundaries.
- Preserved the closed safety boundary: validation grants no authority, executes no
  work, installs no companion, reads no credentials, and starts no background service.

## 0.1.2 - 2026-08-08

- Linked the released Workflow Governance Model as an optional governance layer.
- Clarified that its candidate recommendation remains advisory and non-executing.

## 0.1.1 - 2026-08-08

- Added composition guidance and the planned governance roadmap. Companion
  repositories are independent.
- Added clone-verifiable checksums for the final tracked release tree.
- No runtime integration, automatic setup, or authority was added.

## 0.1.0

- Initial local distribution candidate with staged contracts, local validation,
  and diagnostic-only command surfaces.
