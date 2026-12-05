"""One-shot executors for the closed Core ``github.*`` action profiles."""

from __future__ import annotations

import copy
import pathlib
import re
from collections.abc import Mapping
from typing import Any

from orchestration.lib import action_authority, action_authority_ledger
from orchestration.lib.action_authority import FrozenAction
from orchestration.lib.canonical import canonical_json_sha256

from .transport import (
    ActionExecutionError,
    ActionPreflightError,
    GitHubTransport,
)


_SHA_PATTERN = re.compile(r"[0-9a-f]{40}\Z")
_DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_EVENT_PATTERN = re.compile(r"event-[0-9a-f]{32}\Z")
_MISSING = object()
_RECOGNIZED_CLIENT_FAILURES = frozenset(
    {
        400,
        401,
        403,
        404,
        405,
        406,
        409,
        412,
        413,
        415,
        422,
        428,
        431,
        451,
    }
)


def consume_action(
    ledger_path: pathlib.Path,
    approval_event_id: object,
    action_id: object,
    action_sha256: object,
) -> tuple[dict[str, object], dict[str, object]]:
    """Call Core's public one-shot consume API without a clock override."""

    return action_authority_ledger.consume_action(
        ledger_path, approval_event_id, action_id, action_sha256
    )


def record_attempt_started(
    receipt_path: pathlib.Path,
    authority_path: pathlib.Path,
    consume_event: Mapping[str, object],
    action: Mapping[str, object],
) -> dict[str, object]:
    """Persist a validated attempt start before mutation."""

    from .receipts import record_attempt_started as _record_attempt_started

    return _record_attempt_started(receipt_path, authority_path, consume_event, action)


def record_attempt_finished(
    receipt_path: pathlib.Path,
    started: Mapping[str, object],
    outcome: str,
    observation: Mapping[str, object],
) -> dict[str, object]:
    """Persist the terminal facts for the matching attempt."""

    from .receipts import record_attempt_finished as _record_attempt_finished

    return _record_attempt_finished(receipt_path, started, outcome, observation)


def _as_path(value: object, name: str) -> pathlib.Path:
    if isinstance(value, pathlib.Path):
        return value
    if type(value) is str:
        return pathlib.Path(value)
    raise ActionExecutionError(f"{name} must be a path")


def _validated_action_before_io(frozen_action: FrozenAction) -> tuple[dict[str, object], str]:
    """Validate Core issuance, digest, profile, and expiry before remote I/O."""

    action = action_authority._validated_frozen_action(frozen_action)
    if type(action) is not dict:
        raise ActionExecutionError("Core returned an invalid frozen action")
    try:
        digest = frozen_action.action_sha256
        checked_digest = action_authority.action_sha256(copy.deepcopy(action))
    except Exception:
        raise ActionExecutionError("Core frozen action validation failed") from None
    if type(digest) is not str or not _DIGEST_PATTERN.fullmatch(digest) or checked_digest != digest:
        raise ActionExecutionError("Core frozen action digest is invalid")
    return copy.deepcopy(action), digest


def _validated_consume_event(
    value: object,
    *,
    approval_event_id: str,
    action_id: str,
    action_sha256: str,
) -> dict[str, object]:
    """Validate the exact durable consume row returned by Core."""

    if not isinstance(value, Mapping):
        raise ActionExecutionError("Core consume result did not contain a durable event")
    try:
        candidate = copy.deepcopy(dict(value))
        checked = action_authority_ledger._validated_event(candidate)
    except Exception:
        raise ActionExecutionError("Core consume event is invalid") from None
    if (
        checked.get("schema_version") != "authority-action-consume.v0"
        or checked.get("event_type") != "authority_action_consume"
        or checked.get("approval_event_id") != approval_event_id
        or checked.get("action_id") != action_id
        or checked.get("action_sha256") != action_sha256
        or type(checked.get("event_id")) is not str
        or not _EVENT_PATTERN.fullmatch(checked["event_id"])
    ):
        raise ActionExecutionError("Core consume event is not bound to the requested action")
    return copy.deepcopy(checked)


def _verified_consumed_action(value: object, expected: Mapping[str, object], digest: str) -> dict[str, object]:
    """Revalidate Core's returned action and reject any changed projection."""

    if not isinstance(value, Mapping):
        raise ActionExecutionError("Core consume result did not contain a verified action")
    try:
        checked = action_authority._validated_action(copy.deepcopy(dict(value)))
        checked_digest = action_authority.action_sha256(copy.deepcopy(checked))
    except Exception:
        raise ActionExecutionError("Core returned a malformed consumed action") from None
    if checked_digest != digest or checked != dict(expected):
        raise ActionExecutionError("Core returned an action different from the validated snapshot")
    return copy.deepcopy(checked)


def _validate_preflight(snapshot: object, parameters: Mapping[str, object]) -> None:
    if not isinstance(snapshot, Mapping):
        raise ActionPreflightError("preflight result was malformed")
    state = snapshot.get("state")
    merged = snapshot.get("merged", _MISSING)
    head_sha = snapshot.get("head_sha", _MISSING)
    base_ref = snapshot.get("base_ref", _MISSING)
    base_sha = snapshot.get("base_sha", _MISSING)
    if type(snapshot.get("http_status")) is not int or snapshot["http_status"] != 200:
        raise ActionPreflightError("preflight HTTP status was not successful")
    if state != "open":
        raise ActionPreflightError("pull request is not open")
    if type(merged) is not bool:
        raise ActionPreflightError("preflight merged state was malformed")
    if merged is True:
        raise ActionPreflightError("pull request is already merged")
    if head_sha != parameters["expected_head_sha"]:
        raise ActionPreflightError("pull request head does not match the frozen action")
    if base_ref != parameters["expected_base"]:
        raise ActionPreflightError("pull request base does not match the frozen action")
    if base_sha != parameters["expected_base_sha"]:
        raise ActionPreflightError("pull request base commit does not match the frozen action")


def _normalized_observation(
    value: object,
) -> tuple[str, dict[str, object]]:
    """Convert any transport result into the closed receipt outcome facts."""

    source: Mapping[str, object] = value if isinstance(value, Mapping) else {}
    ambiguous = False

    explicit_ambiguous = source.get("ambiguous", False)
    if type(explicit_ambiguous) is not bool:
        ambiguous = True
    elif explicit_ambiguous:
        ambiguous = True

    redirect_rejected = source.get("redirect_rejected", False)
    if type(redirect_rejected) is not bool:
        ambiguous = True
        redirect_rejected = False

    statuses: list[int] = []
    for key in ("http_status", "status_code"):
        if key not in source:
            continue
        candidate = source[key]
        if type(candidate) is not int or candidate < 0 or candidate > 599 or (
            candidate != 0 and candidate < 100
        ):
            ambiguous = True
            continue
        statuses.append(candidate)
    status = statuses[0] if statuses else 0
    if len(statuses) > 1 and statuses[0] != statuses[1]:
        ambiguous = True

    merged: object = source.get("merged", None)
    if merged is not None and type(merged) is not bool:
        ambiguous = True
        merged = None

    sha_values: list[object] = []
    for key in ("merge_commit_sha", "sha"):
        if key in source:
            sha_values.append(source[key])
    sha: object = sha_values[0] if sha_values else None
    if len(sha_values) > 1 and sha_values[0] != sha_values[1]:
        ambiguous = True
        sha = None
    if sha is not None and (type(sha) is not str or not _SHA_PATTERN.fullmatch(sha)):
        ambiguous = True
        sha = None

    if redirect_rejected and not 300 <= status <= 399:
        ambiguous = True

    if status != 200 and (merged is True or sha is not None):
        ambiguous = True

    observation = {
        "http_status": status,
        "merged": merged if type(merged) is bool else None,
        "merge_commit_sha": sha if type(sha) is str else None,
    }

    # Explicit ambiguity, including a malformed/contradictory alias, always
    # wins before the apparent HTTP/merge fields are considered.
    if ambiguous:
        return "reconciliation_required", observation
    if status == 200 and merged is True and type(sha) is str and _SHA_PATTERN.fullmatch(sha):
        return "success", observation
    if redirect_rejected and 300 <= status <= 399:
        return "failure", observation
    if status in _RECOGNIZED_CLIENT_FAILURES:
        return "failure", observation
    return "reconciliation_required", observation


def _require_operation(action: Mapping[str, object], operation: str) -> dict[str, object]:
    if action.get("operation") != operation:
        raise ActionExecutionError("frozen action operation does not match this executor")
    parameters = action.get("execution_parameters")
    if not isinstance(parameters, Mapping):
        raise ActionExecutionError("frozen action parameters are malformed")
    return action


def _consume_and_start(
    authority_path: pathlib.Path,
    receipt_path: pathlib.Path,
    checked_action: dict[str, object],
    action_digest: str,
    approval_event_id: str,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Consume once and persist the attempt start, as the merge flow does."""

    consumed = consume_action(
        authority_path,
        approval_event_id,
        checked_action["action_id"],
        action_digest,
    )
    if type(consumed) is not tuple or len(consumed) != 2:
        raise ActionExecutionError("Core consume result must be a durable-event/action tuple")
    consume_event = _validated_consume_event(
        consumed[0],
        approval_event_id=approval_event_id,
        action_id=checked_action["action_id"],
        action_sha256=action_digest,
    )
    verified_action = _verified_consumed_action(consumed[1], checked_action, action_digest)
    started = record_attempt_started(
        receipt_path,
        authority_path,
        copy.deepcopy(consume_event),
        copy.deepcopy(verified_action),
    )
    return consume_event, verified_action, started


def _result(
    outcome: str,
    observation: dict[str, object],
    consume_event: dict[str, object],
    verified_action: dict[str, object],
    started: dict[str, object],
    finished: dict[str, object],
    facts: dict[str, object],
) -> dict[str, object]:
    result: dict[str, object] = {
        "status": outcome,
        "outcome": outcome,
        "consume_event": copy.deepcopy(consume_event),
        "consume_receipt": copy.deepcopy(consume_event),
        "verified_action": copy.deepcopy(verified_action),
        "attempt_started": copy.deepcopy(started),
        "started_receipt": copy.deepcopy(started),
        "attempt_finished": copy.deepcopy(finished),
        "finished_receipt": copy.deepcopy(finished),
        "observation": copy.deepcopy(observation),
    }
    result.update(facts)
    return result


def execute_action_merge_pr(
    action_ledger_path: pathlib.Path,
    receipt_ledger_path: pathlib.Path,
    frozen_action: FrozenAction,
    approval_event_id: str,
    transport: GitHubTransport,
) -> dict[str, object]:
    """Execute one validated merge action with one possible PUT.

    Core validation happens before the first transport GET and immediately
    after that GET.  Core's durable consume tuple then becomes the only
    action material passed to the receipt and mutation stages.
    """

    checked_action, action_digest = _validated_action_before_io(frozen_action)
    authority_path = _as_path(action_ledger_path, "action_ledger_path")
    receipt_path = _as_path(receipt_ledger_path, "receipt_ledger_path")
    if not isinstance(approval_event_id, str):
        raise ActionExecutionError("approval_event_id must be a string")
    if not callable(getattr(transport, "get_pull_request", None)) or not callable(
        getattr(transport, "merge_pull_request", None)
    ):
        raise ActionExecutionError("transport does not implement the GitHub transport contract")

    parameters = checked_action["execution_parameters"]
    if not isinstance(parameters, Mapping):
        raise ActionExecutionError("frozen action parameters are malformed")
    if "expected_base_sha" not in parameters:
        raise ActionExecutionError("live merge profile requires expected_base_sha")
    repository = parameters["repository"]
    pull_request = parameters["pull_request"]

    try:
        preflight = transport.get_pull_request(repository, pull_request)
    except ActionPreflightError:
        raise
    except Exception:
        raise ActionPreflightError("preflight transport failed") from None
    _validate_preflight(preflight, parameters)

    # Re-run Core's validator after the potentially slow/mutating GET so an
    # expiry boundary cannot be crossed between the initial check and consume.
    current_action, current_digest = _validated_action_before_io(frozen_action)
    if current_digest != action_digest or current_action != checked_action:
        raise ActionExecutionError("frozen action changed during preflight")

    consumed = consume_action(
        authority_path,
        approval_event_id,
        checked_action["action_id"],
        action_digest,
    )
    if type(consumed) is not tuple or len(consumed) != 2:
        raise ActionExecutionError("Core consume result must be a durable-event/action tuple")
    consume_event = _validated_consume_event(
        consumed[0],
        approval_event_id=approval_event_id,
        action_id=checked_action["action_id"],
        action_sha256=action_digest,
    )
    verified_action = _verified_consumed_action(consumed[1], checked_action, action_digest)

    # This write is intentionally after consume.  A start failure burns the
    # one-shot authority and stops before any PUT; it is never retried here.
    started = record_attempt_started(
        receipt_path,
        authority_path,
        copy.deepcopy(consume_event),
        copy.deepcopy(verified_action),
    )

    mutation_result: object
    try:
        # The durable start may have waited.  Read the selected PR again using
        # the same bounded transport before dispatch.  This narrows, but does
        # not eliminate, GitHub's GET-to-PUT destination race.
        start_action, start_digest = _validated_action_before_io(frozen_action)
        if start_digest != action_digest or start_action != verified_action:
            raise ActionExecutionError("frozen action changed after attempt start")
        latest = transport.get_pull_request(repository, pull_request)
        _validate_preflight(latest, verified_action["execution_parameters"])
        # A durable start can take us past the consume deadline.  Observe the
        # same live action again after the final GET; after consume a
        # rejection leaves an unresolved attempt and must never retry PUT.
        dispatch_action, dispatch_digest = _validated_action_before_io(frozen_action)
        if dispatch_digest != action_digest or dispatch_action != verified_action:
            raise ActionExecutionError("frozen action changed before dispatch")
        mutation_result = transport.merge_pull_request(
            repository=verified_action["execution_parameters"]["repository"],
            pull_request=verified_action["execution_parameters"]["pull_request"],
            expected_head_sha=verified_action["execution_parameters"]["expected_head_sha"],
            merge_method=verified_action["execution_parameters"]["merge_method"],
        )
    except Exception:
        mutation_result = {
            "http_status": 0,
            "merged": None,
            "merge_commit_sha": None,
            "ambiguous": True,
        }

    outcome, observation = _normalized_observation(mutation_result)
    finished = record_attempt_finished(
        receipt_path,
        started,
        outcome,
        observation,
    )

    result: dict[str, object] = {
        "status": outcome,
        "outcome": outcome,
        "consume_event": copy.deepcopy(consume_event),
        "consume_receipt": copy.deepcopy(consume_event),
        "verified_action": copy.deepcopy(verified_action),
        "attempt_started": copy.deepcopy(started),
        "started_receipt": copy.deepcopy(started),
        "attempt_finished": copy.deepcopy(finished),
        "finished_receipt": copy.deepcopy(finished),
        "observation": copy.deepcopy(observation),
        "http_status": observation["http_status"],
        "merged": observation["merged"],
        "merge_commit_sha": observation["merge_commit_sha"],
    }
    return result


def _validate_existing_pr(
    snapshot: object, parameters: Mapping[str, object]
) -> dict[str, object] | None:
    """Validate the idempotency preflight facts for one open PR, or None."""

    if snapshot is None:
        return None
    if not isinstance(snapshot, Mapping):
        raise ActionPreflightError("existing pull request result was malformed")
    number = snapshot.get("number", _MISSING)
    head_sha = snapshot.get("head_sha", _MISSING)
    if type(snapshot.get("http_status")) is not int or snapshot["http_status"] != 200:
        raise ActionPreflightError("existing pull request HTTP status was not successful")
    if snapshot.get("state") != "open":
        raise ActionPreflightError("existing pull request is not open")
    if type(number) is not int or number < 1:
        raise ActionPreflightError("existing pull request number was malformed")
    if snapshot.get("head_ref") != parameters["head_branch"]:
        raise ActionPreflightError("existing pull request head does not match the frozen action")
    if snapshot.get("base_ref") != parameters["base_branch"]:
        raise ActionPreflightError("existing pull request base does not match the frozen action")
    if head_sha != parameters["head_sha"]:
        raise ActionPreflightError(
            "an open pull request already exists for a different head commit"
        )
    return {"number": number, "head_sha": head_sha}


def _normalized_create_observation(
    value: object,
    parameters: Mapping[str, object],
) -> tuple[str, dict[str, object]]:
    """Convert any create transport result into closed receipt outcome facts."""

    source: Mapping[str, object] = value if isinstance(value, Mapping) else {}
    ambiguous = False

    explicit_ambiguous = source.get("ambiguous", False)
    if type(explicit_ambiguous) is not bool:
        ambiguous = True
    elif explicit_ambiguous:
        ambiguous = True

    status = source.get("http_status", 0)
    if type(status) is not int or status < 0 or status > 599 or (status != 0 and status < 100):
        ambiguous = True
        status = 0

    number = source.get("number")
    if number is not None and (type(number) is not int or number < 1):
        ambiguous = True
        number = None

    head_sha = source.get("head_sha")
    if head_sha is not None and (
        type(head_sha) is not str or not _SHA_PATTERN.fullmatch(head_sha)
    ):
        ambiguous = True
        head_sha = None

    if status != 201 and (number is not None or head_sha is not None):
        ambiguous = True

    observation = {
        "http_status": status,
        "pull_request": number,
        "head_sha": head_sha,
        "preexisting": False,
    }
    if ambiguous:
        return "reconciliation_required", observation
    if status == 201 and type(number) is int and head_sha == parameters["head_sha"]:
        return "success", observation
    if status == 201:
        return "reconciliation_required", observation
    if status in _RECOGNIZED_CLIENT_FAILURES:
        return "failure", {
            "http_status": status,
            "pull_request": None,
            "head_sha": None,
            "preexisting": False,
        }
    return "reconciliation_required", observation


def execute_action_create_pr(
    action_ledger_path: pathlib.Path,
    receipt_ledger_path: pathlib.Path,
    frozen_action: FrozenAction,
    approval_event_id: str,
    transport: Any,
    *,
    title: str,
    body: str,
) -> dict[str, object]:
    """Execute one validated create_pr action with at most one POST.

    The frozen action binds only the SHA-256 of the canonical
    ``{"title": ..., "body": ...}`` JSON.  The exact content is supplied at
    execution time and is refused, before any I/O or consume, when its
    digest differs from the bound digest.  An already-open PR for the same
    head and base with the bound head commit is the action's result, not a
    duplicate: it is recorded as a successful preexisting observation.
    """

    checked_action, action_digest = _validated_action_before_io(frozen_action)
    _require_operation(checked_action, "github.create_pr")
    authority_path = _as_path(action_ledger_path, "action_ledger_path")
    receipt_path = _as_path(receipt_ledger_path, "receipt_ledger_path")
    if not isinstance(approval_event_id, str):
        raise ActionExecutionError("approval_event_id must be a string")
    if type(title) is not str or not title or type(body) is not str:
        raise ActionExecutionError("title and body must be exact strings")
    parameters = checked_action["execution_parameters"]
    if canonical_json_sha256({"title": title, "body": body}) != parameters["title_body_sha256"]:
        raise ActionExecutionError("content does not match the frozen title_body_sha256")
    if not callable(getattr(transport, "find_open_pull_request", None)) or not callable(
        getattr(transport, "create_pull_request", None)
    ):
        raise ActionExecutionError("transport does not implement the create_pr transport contract")

    repository = parameters["repository"]
    head_branch = parameters["head_branch"]
    base_branch = parameters["base_branch"]

    try:
        existing_snapshot = transport.find_open_pull_request(
            repository, head_branch, base_branch
        )
    except ActionPreflightError:
        raise
    except Exception:
        raise ActionPreflightError("existing pull request transport failed") from None
    existing = _validate_existing_pr(existing_snapshot, parameters)

    current_action, current_digest = _validated_action_before_io(frozen_action)
    if current_digest != action_digest or current_action != checked_action:
        raise ActionExecutionError("frozen action changed during preflight")

    consume_event, verified_action, started = _consume_and_start(
        authority_path, receipt_path, checked_action, action_digest, approval_event_id
    )
    verified_parameters = verified_action["execution_parameters"]

    if existing is not None:
        observation = {
            "http_status": 200,
            "pull_request": existing["number"],
            "head_sha": verified_parameters["head_sha"],
            "preexisting": True,
        }
        finished = record_attempt_finished(receipt_path, started, "success", observation)
        return _result(
            "success",
            observation,
            consume_event,
            verified_action,
            started,
            finished,
            {
                "http_status": 200,
                "pull_request": existing["number"],
                "head_sha": verified_parameters["head_sha"],
                "preexisting": True,
            },
        )

    mutation_result: object
    try:
        dispatch_action, dispatch_digest = _validated_action_before_io(frozen_action)
        if dispatch_digest != action_digest or dispatch_action != verified_action:
            raise ActionExecutionError("frozen action changed after attempt start")
        mutation_result = transport.create_pull_request(
            repository=verified_parameters["repository"],
            head_branch=verified_parameters["head_branch"],
            base_branch=verified_parameters["base_branch"],
            title=title,
            body=body,
        )
    except Exception:
        mutation_result = {
            "http_status": 0,
            "number": None,
            "head_sha": None,
            "ambiguous": True,
        }

    outcome, observation = _normalized_create_observation(
        mutation_result, verified_parameters
    )
    if outcome == "failure" and observation["http_status"] == 422:
        # A 422 can mean the create raced an identical PR into existence.
        # One bounded read-back decides: a matching open PR is the result.
        try:
            raced_snapshot = transport.find_open_pull_request(
                repository, head_branch, base_branch
            )
            raced = _validate_existing_pr(raced_snapshot, verified_parameters)
        except Exception:
            raced = None
            outcome = "reconciliation_required"
            observation = {
                "http_status": 0,
                "pull_request": None,
                "head_sha": None,
                "preexisting": False,
            }
        if raced is not None:
            outcome = "success"
            observation = {
                "http_status": 200,
                "pull_request": raced["number"],
                "head_sha": verified_parameters["head_sha"],
                "preexisting": True,
            }

    finished = record_attempt_finished(receipt_path, started, outcome, observation)
    return _result(
        outcome,
        observation,
        consume_event,
        verified_action,
        started,
        finished,
        {
            "http_status": observation["http_status"],
            "pull_request": observation["pull_request"],
            "head_sha": observation["head_sha"],
            "preexisting": observation["preexisting"],
        },
    )


def _validate_branch_head(snapshot: object) -> str | None:
    if not isinstance(snapshot, Mapping):
        raise ActionPreflightError("branch head result was malformed")
    head = snapshot.get("branch_head_sha", _MISSING)
    if head is None:
        return None
    if type(head) is not str or not _SHA_PATTERN.fullmatch(head):
        raise ActionPreflightError("branch head result was malformed")
    return head


def _push_facts(value: object) -> tuple[bool, bool, bool]:
    """Return (pushed, rejected, ambiguous) from closed push transport facts."""

    source: Mapping[str, object] = value if isinstance(value, Mapping) else {}
    pushed = source.get("pushed", False)
    rejected = source.get("rejected", False)
    ambiguous = source.get("ambiguous", False)
    if type(pushed) is not bool or type(rejected) is not bool or type(ambiguous) is not bool:
        return False, False, True
    if pushed and rejected:
        return False, False, True
    return pushed, rejected, ambiguous


def execute_action_push(
    action_ledger_path: pathlib.Path,
    receipt_ledger_path: pathlib.Path,
    frozen_action: FrozenAction,
    approval_event_id: str,
    transport: Any,
) -> dict[str, object]:
    """Execute one validated push action with at most one git push.

    The push names the exact bound commit (``<head_sha>:refs/heads/<branch>``)
    and is made without force unless the frozen action explicitly binds
    ``force`` as true.  When the remote branch already sits at the bound
    commit, that state is the action's result and no push is attempted.
    """

    checked_action, action_digest = _validated_action_before_io(frozen_action)
    _require_operation(checked_action, "github.push")
    authority_path = _as_path(action_ledger_path, "action_ledger_path")
    receipt_path = _as_path(receipt_ledger_path, "receipt_ledger_path")
    if not isinstance(approval_event_id, str):
        raise ActionExecutionError("approval_event_id must be a string")
    if (
        not callable(getattr(transport, "remote_branch_head", None))
        or not callable(getattr(transport, "is_ancestor", None))
        or not callable(getattr(transport, "push", None))
    ):
        raise ActionExecutionError("transport does not implement the push transport contract")

    parameters = checked_action["execution_parameters"]
    repository = parameters["repository"]
    branch = parameters["branch"]
    head_sha = parameters["head_sha"]
    force = parameters["force"]

    try:
        current_head = _validate_branch_head(
            transport.remote_branch_head(repository, branch)
        )
    except ActionPreflightError:
        raise
    except Exception:
        raise ActionPreflightError("branch head transport failed") from None
    already_at_target = current_head == head_sha
    if current_head is not None and not already_at_target and not force:
        try:
            ancestor = transport.is_ancestor(current_head, head_sha)
        except Exception:
            ancestor = None
        if ancestor is False:
            raise ActionPreflightError(
                "push would not be a fast-forward and force is not bound"
            )

    current_action, current_digest = _validated_action_before_io(frozen_action)
    if current_digest != action_digest or current_action != checked_action:
        raise ActionExecutionError("frozen action changed during preflight")

    consume_event, verified_action, started = _consume_and_start(
        authority_path, receipt_path, checked_action, action_digest, approval_event_id
    )
    verified_parameters = verified_action["execution_parameters"]

    if already_at_target:
        observation = {
            "pushed": True,
            "branch_head_sha": verified_parameters["head_sha"],
            "rejected": False,
        }
        finished = record_attempt_finished(receipt_path, started, "success", observation)
        return _result(
            "success",
            observation,
            consume_event,
            verified_action,
            started,
            finished,
            {
                "pushed": True,
                "branch_head_sha": verified_parameters["head_sha"],
                "rejected": False,
            },
        )

    outcome: str
    observation: dict[str, object]
    try:
        dispatch_action, dispatch_digest = _validated_action_before_io(frozen_action)
        if dispatch_digest != action_digest or dispatch_action != verified_action:
            raise ActionExecutionError("frozen action changed after attempt start")
        facts = transport.push(
            repository=verified_parameters["repository"],
            head_sha=verified_parameters["head_sha"],
            branch=verified_parameters["branch"],
            force=verified_parameters["force"],
        )
        pushed, rejected, ambiguous = _push_facts(facts)
        if ambiguous:
            outcome = "reconciliation_required"
            observation = {"pushed": None, "branch_head_sha": None, "rejected": None}
        elif rejected:
            outcome = "failure"
            observation = {"pushed": False, "branch_head_sha": None, "rejected": True}
        elif pushed:
            readback = _validate_branch_head(
                transport.remote_branch_head(
                    verified_parameters["repository"], verified_parameters["branch"]
                )
            )
            if readback == verified_parameters["head_sha"]:
                outcome = "success"
                observation = {
                    "pushed": True,
                    "branch_head_sha": readback,
                    "rejected": False,
                }
            else:
                outcome = "reconciliation_required"
                observation = {
                    "pushed": None,
                    "branch_head_sha": readback,
                    "rejected": None,
                }
        else:
            outcome = "reconciliation_required"
            observation = {"pushed": None, "branch_head_sha": None, "rejected": None}
    except Exception:
        outcome = "reconciliation_required"
        observation = {"pushed": None, "branch_head_sha": None, "rejected": None}

    finished = record_attempt_finished(receipt_path, started, outcome, observation)
    return _result(
        outcome,
        observation,
        consume_event,
        verified_action,
        started,
        finished,
        {
            "pushed": observation["pushed"],
            "branch_head_sha": observation["branch_head_sha"],
            "rejected": observation["rejected"],
        },
    )


def _stored_failure_outcome(observation: object) -> str:
    """Re-classify one stored attempt observation for the external receipt.

    Mirrors the merge rule (a recorded failure only projects to FAILED when
    its facts classify as a definitive failure) for the push and create_pr
    observation shapes.
    """

    if not isinstance(observation, Mapping):
        return "reconciliation_required"
    keys = set(observation)
    if keys == {"http_status", "merged", "merge_commit_sha"}:
        return _normalized_observation(observation)[0]
    if keys == {"pushed", "branch_head_sha", "rejected"}:
        if (
            observation.get("rejected") is True
            and observation.get("pushed") is not True
            and observation.get("branch_head_sha") is None
        ):
            return "failure"
        return "reconciliation_required"
    if keys == {"http_status", "pull_request", "head_sha", "preexisting"}:
        status = observation.get("http_status")
        if type(status) is int and status in _RECOGNIZED_CLIENT_FAILURES:
            return "failure"
        return "reconciliation_required"
    return "reconciliation_required"


__all__ = [
    "ActionExecutionError",
    "ActionPreflightError",
    "execute_action_create_pr",
    "execute_action_merge_pr",
    "execute_action_push",
]
