# Mothership GitHub companion

Version 0.3.0.dev1 requires Core 0.5.0.dev1 exactly. It is published in the
`v0.5.0.dev1` prerelease (2026-12-04); it is not a live-operation proof. The published dev0 pair is
a separate historical revision.

To try the current runtime, use the [pinned candidate installation](../../docs/host-adapters.md#try-the-current-candidate).
It installs Core, this companion and the optional adapters from one exact checkout.
Installing Core alone does not install this optional companion; a default main
clone also does not select an unmerged candidate. Historical portable-review
setup remains in the [action-review guide](../../docs/action-review.md#install-the-source-candidate).

HTTP observation and bounded merge execution live here; Core owns the closed
FrozenAction and authority ledger. All credentials are explicit constructor
inputs. No environment credential discovery, retry or daemon is provided.

`mothership-github` supports `observe-pr`, `github-decision-card` and
`github-candidate-window`. The latter two preserve the Core observation CLI
arguments. The merge executor is a Python API requiring a Core-issued action,
authority/receipt ledger paths, an approval event ID and an explicit transport;
there is no mutation CLI.

Attempt rows use `github-execution-attempt.v1` and are distinct from the public
external receipt/Verification contracts. Unclear mutation results and receipt
write failures do not create replay authority. See the root candidate document
for failure windows, ledger trust assumptions and cutover constraints.

Unknown mutation facts remain null; a failure classification does not prove an
unmerged PR. Rejection bodies are bounded and checked on both normal and
HTTPError paths. Unreadable or contradictory responses require reconciliation.
Receipt success is an executor observation, not independent verification.
An opt-in [receipt adapter](../../examples/github_receipt_adapter.md) projects
validated attempt pairs into Core's existing external-action receipt contract.
It preserves uncertainty and does not establish durable consume or executor
authenticity. The offline example demonstrates binding with synthetic records;
the executor does not invoke the adapter automatically.

The opt-in `verify_merge_pr()` producer performs an independent bounded read-back
for a Core-issued `FrozenAction` and a validated Receipt. It uses at most two
public tokenless GETs: the pull request and its Git Database merge commit. It
retains only sanitized projections, UTC request boundaries, fixed reason codes,
and canonical evidence references. Invalid or contradictory observations stay
`UNKNOWN`; a valid but wrong head, base, or merge topology is `MISMATCH`.
`SUCCESS` on the Receipt never selects the Verification status. The producer
does not consume authority, write a ledger, invoke an executor, retry, poll, or
prove the API or human method that caused a merge. See the [offline read-back
example](../../examples/github_readback_verification.md).

An injected opener is explicit synthetic/host-attested provenance for offline
use. The default path does not discover credentials and sends no Authorization
header. A two-request read-back is a bounded snapshot rather than an atomic
external observation. For a new six-field action, the merge commit's first
parent is compared with the frozen base commit SHA. Historical five-field
records remain readable without retroactive base binding.
The verifier requires the live Core-issued `FrozenAction` in the same process;
persisted JSON cannot reconstruct its binding. Read-back remains available
after consume expiry because it does not consume or renew authority. The caller
retains the bundle and judges freshness; the `transport` label is metadata and
cannot authenticate transport by itself.

For a persisted bundle, use the separate
`verify_recorded_merge_pr(action, receipt, *, opener=None)` entry point. It
accepts a validated detached action mapping and its externally supplied,
action-bound Receipt as caller-attested records, validates their digests, and
shares the same bounded observer. It does not restore or reissue a
`FrozenAction`, grant authority, consume a ledger, call an executor, or alter a
session. The strict `verify_merge_pr()` contract above remains unchanged and
continues to require the live Core-issued action.
The detached action and Receipt must be exact plain JSON and each is checked
before snapshotting against 24 levels, 8,192 nodes, 1,024 entries per
container, 65,536 UTF-8 bytes per string, and 262,144 canonical UTF-8 bytes.
An observed commit that lists its own SHA as a parent remains `UNKNOWN` with
the fixed `self_parent_sha` reason; duplicate parents retain the existing
`duplicate_parent_sha` reason.

The adapters package connects this producer through the explicit
`mothership-evidence readback` command. The command rejects incomplete input or
a bundle that already contains a Verification before any GET, then emits a new
bundle on stdout and the complete sanitized evidence as one JSON sidecar on
stderr. Keep the source bundle unchanged, require exit status `0`, and verify
that the sidecar's canonical hash matches the new Verification's
`evidence_refs`. `inspect --human`, export, and MCP remain offline; the readback
command is the only separately named network-capable route. The returned
Verification summary contains an allowlisted fixed reason and bounded
explanation for escaped human display, while its caller-attested and
source-unverified qualification remains explicit. Successful stderr is the
sidecar data stream, not an error log; keep stdout and stderr separate and
discard both outputs on any nonzero exit, including partial output.

Example retention command:

```sh
mothership-evidence readback < original.json > verified.json 2> readback-evidence.json
```

The Python helper
`mothership_adapters.readback.readback_evidence(bundle, *, opener=None)` returns
`{"bundle": ..., "evidence": ...}` so a caller can retain that complete
sidecar. A successful read-back uses at most two public tokenless GETs and has
no credentials, retry, polling, authority, executor, ledger, or external-effect
behavior.
The 10-minute TTL is checked before consume and immediately before PUT dispatch.
Expected base branch and commit SHA are checked at initial and pre-PUT GET.
GitHub's PUT has no atomic base condition, so an intervening change can still
race with the request; read-back can detect a resulting first-parent mismatch.
See [candidate limits](../../docs/option-a-candidate.md) before choosing a consumer.

## One-PR reference consumer

From a source checkout, the [human-operated reference consumer](../../examples/github_merge_reference.md)
accepts an exact action-bound decision and executes once. Add `--verify-result`
to build a Receipt and perform independent public tokenless read-back in the same
process. Execution and verification remain separate; UNKNOWN does not trigger a
retry. The consumer is not an installed mutation CLI.

Its `--save-result` file can be handed to another person or AI for offline
`mothership-evidence inspect-result --human` reading through the optional adapters.
See the [retained synthetic recipient cases](../../examples/saved-results/README.en.md).
The file does not supply full approval/consume records; reading it neither
creates those records nor authenticates its origin or current external state.

## Installed-wheel verification

The companion distribution tests build Core, companion and optional adapters
wheels from one copied source snapshot using the existing root test extra.
They install the local artifacts into temporary virtual environments with
`--no-index --no-deps` and run `pip check`. Core-only and Core/companion checks
remain separate; the three-wheel checks exercise the installed evidence reader
outside the source checkout, without editable installs or `PYTHONPATH`.
They cover the six retained inputs, v1 action binding and expected-digest checking;
an intentionally incomplete test wheel must fail rather than import source files.
Import locations and metadata are checked, and the installed pair reruns the
pipeline, read-back and process-boundary suites. These synthetic tests do not
perform a live GitHub action, qualify a live host or supply human acceptance.

From the source checkout, with the root `.[test]` extra already installed:

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s packages/mothership-github/tests -p test_distribution.py -v
```

This checks the built development-version artifacts, not a published release.
The ordinary companion CI discovery includes this test module; no additional
workflow or job is required. The current test candidate extends the regression
coverage; historical pinned runtimes do not thereby acquire these new tests.

## Process interruption checks

On POSIX hosts with `fork`, process tests inherit one Core-issued action and
exercise the real executor and local ledgers with a fake transport. A child
exits abruptly after consume, after the start record, or after a simulated
effect but before finish. Authority must remain spent, and absent or start-only
attempt records must not become a terminal Receipt; explicit replay probes must
add no effect. A separate
two-process race must produce one consume and one simulated effect.

These checks cover selected process-exit boundaries within the documented
issuance lineage. They do not restore a FrozenAction after a cold restart,
simulate machine power loss or interrupted writes, or prove exactly-once effects
at GitHub. No recovery, retry, or new authority mechanism is added.
