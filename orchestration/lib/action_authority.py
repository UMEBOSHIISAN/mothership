"""Pure frozen-action and bound-decision transport validation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import datetime
import re
from types import MappingProxyType
import weakref

from .canonical import canonical_json_sha256
from .errors import ContractError


_APPROVAL_TTL = datetime.timedelta(minutes=10)
_ACTION_ID = re.compile(r"act-[A-Za-z0-9][A-Za-z0-9._:-]*\Z")
_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_HEAD_SHA = re.compile(r"[0-9a-f]{40}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_BASE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*\Z")
_UTC_TIMESTAMP = "%Y-%m-%dT%H:%M:%SZ"
_MERGE_OPERATION = "github.merge_pr"
_PUSH_OPERATION = "github.push"
_CREATE_PR_OPERATION = "github.create_pr"
_SUPPORTED_OPERATIONS = frozenset(
    {_MERGE_OPERATION, _PUSH_OPERATION, _CREATE_PR_OPERATION}
)
_EXCLUDED_OPERATIONS = ("squash", "rebase", "force_push", "branch_delete")
_PUSH_EXCLUDED_OPERATIONS = ("merge", "pull_request_create", "force_push", "branch_delete")
_PUSH_FORCE_EXCLUDED_OPERATIONS = (
    "merge",
    "pull_request_create",
    "branch_delete",
    "tag_push",
)
_CREATE_PR_EXCLUDED_OPERATIONS = ("merge", "force_push", "branch_delete", "tag_push")


class ActionAuthorityError(ContractError):
    """Base error for the closed authority-action transport boundary."""


class MalformedActionError(ActionAuthorityError):
    """Raised when an action or frozen context does not meet the closed profile."""


class UnsupportedOperationError(ActionAuthorityError):
    """Raised when an action requests an operation outside the v0 profile."""


class ActionBindingError(ActionAuthorityError):
    """Raised when a human decision is not bound to the exact frozen action."""


class ExpiredActionError(MalformedActionError):
    """Raised when a frozen action context is no longer within its deadline."""


# Stable public vocabulary used by the Mothership facade.
ActionExpiredError = ExpiredActionError
UnsupportedActionError = UnsupportedOperationError


_PUBLIC_FIELDS = frozenset({"action", "action_sha256", "expires_at"})
_PUBLIC_FIELD_ORDER = ("action", "action_sha256", "expires_at")


@dataclass(frozen=True, eq=False, init=False)
class FrozenAction:
    """An in-memory immutable action, its canonical digest, and its deadline."""

    action: Mapping[str, object]
    action_sha256: str
    expires_at: str

    def __init__(self) -> None:
        raise TypeError("FrozenAction contexts can only be issued by freeze_action")

    def __getattribute__(self, name: str) -> object:
        if name in _PUBLIC_FIELDS:
            return _issued_values_for(self)[_PUBLIC_FIELD_ORDER.index(name)]
        return object.__getattribute__(self, name)


def _make_authority_core():
    @dataclass(frozen=True)
    class IssuedSnapshot:
        action: Mapping[str, object]
        action_sha256: str
        expires_at: str

    snapshots: dict[int, tuple[weakref.ReferenceType, IssuedSnapshot]] = {}

    def freeze_action(
        action_id: str,
        operation: str,
        execution_parameters: dict[str, object],
    ) -> FrozenAction:
        """Validate and freeze one closed github.* action instance."""

        if not isinstance(execution_parameters, Mapping):
            raise MalformedActionError("execution parameters must be a mapping")
        if operation == _MERGE_OPERATION and "expected_base_sha" not in execution_parameters:
            raise MalformedActionError("new merge actions require expected_base_sha")

        action = _validated_action(
            {
                "action_id": action_id,
                "operation": operation,
                "execution_parameters": execution_parameters,
                "display": _display_for(operation, execution_parameters),
            }
        )
        frozen_at = _utc_now()
        context = object.__new__(FrozenAction)
        snapshot = IssuedSnapshot(
            _freeze_value(action),
            canonical_json_sha256(action),
            _format_utc(frozen_at + _APPROVAL_TTL),
        )
        key = id(context)

        def discard(reference: weakref.ReferenceType, *, key: int = key) -> None:
            entry = snapshots.get(key)
            if entry is not None and entry[0] is reference:
                snapshots.pop(key, None)

        snapshots[key] = (weakref.ref(context, discard), snapshot)
        object.__setattr__(context, "action", snapshot.action)
        object.__setattr__(context, "action_sha256", snapshot.action_sha256)
        object.__setattr__(context, "expires_at", snapshot.expires_at)
        return context

    def issued_values_for(
        frozen_action: FrozenAction,
    ) -> tuple[Mapping[str, object], str, str]:
        if type(frozen_action) is not FrozenAction:
            raise MalformedActionError("frozen action context must be core-issued")
        key = id(frozen_action)
        entry = snapshots.get(key)
        if entry is None:
            raise MalformedActionError("frozen action issuance is not recognized")
        reference, snapshot = entry
        if reference() is not frozen_action:
            if snapshots.get(key) is entry:
                snapshots.pop(key, None)
            raise MalformedActionError("frozen action issuance is not recognized")
        raw = object.__getattribute__(frozen_action, "__dict__")
        if not all(
            raw.get(field) is expected
            for field, expected in (
                ("action", snapshot.action),
                ("action_sha256", snapshot.action_sha256),
                ("expires_at", snapshot.expires_at),
            )
        ):
            raise MalformedActionError("frozen action public state was tampered with")
        return snapshot.action, snapshot.action_sha256, snapshot.expires_at

    return freeze_action, issued_values_for


freeze_action, _issued_values_for = _make_authority_core()
del _make_authority_core


def action_sha256(action: dict[str, object]) -> str:
    """Return the canonical SHA-256 of one exact, validated frozen action."""

    return canonical_json_sha256(_validated_action(action))


def validate_decision_transport(
    frozen_action: FrozenAction,
    decision: object,
    action_id: object,
    supplied_action_sha256: object,
) -> dict[str, str]:
    """Validate a structured approve/reject decision bound to one frozen action."""

    action = _validated_frozen_action(frozen_action)
    if type(decision) is not str or decision not in {"approve", "reject"}:
        raise ActionBindingError("decision must be approve or reject")
    if type(action_id) is not str or not action_id or action_id != action["action_id"]:
        raise ActionBindingError("decision action_id does not match frozen action")
    if (
        type(supplied_action_sha256) is not str
        or not re.fullmatch(r"[0-9a-f]{64}", supplied_action_sha256)
        or supplied_action_sha256 != frozen_action.action_sha256
    ):
        raise ActionBindingError("decision action_sha256 does not match frozen action")
    return {
        "decision": decision,
        "action_id": action_id,
        "action_sha256": supplied_action_sha256,
    }


def _validated_frozen_action(frozen_action: FrozenAction) -> dict[str, object]:
    if type(frozen_action) is not FrozenAction:
        raise MalformedActionError("frozen action context must be core-issued")
    action, issued_digest, expires_at = _issued_values_for(frozen_action)
    action = _validated_action(action)
    expected_digest = canonical_json_sha256(action)
    if type(issued_digest) is not str or issued_digest != expected_digest:
        raise MalformedActionError("frozen action digest is invalid")
    expires_at = _parse_utc(expires_at)
    now = _utc_now()
    if expires_at > now + _APPROVAL_TTL:
        raise MalformedActionError("frozen action expiry exceeds the fixed policy window")
    if expires_at <= now:
        raise ExpiredActionError("frozen action has expired")
    return action


def _validated_action(value: object) -> dict[str, object]:
    if not isinstance(value, Mapping) or set(value) != {
        "action_id",
        "operation",
        "execution_parameters",
        "display",
    }:
        raise MalformedActionError("action must have exactly the closed frozen-action fields")
    action_id = value["action_id"]
    operation = value["operation"]
    parameters = value["execution_parameters"]
    display = value["display"]
    _validate_action_id(action_id)
    if type(operation) is not str:
        raise MalformedActionError("operation must be a string")
    if operation not in _SUPPORTED_OPERATIONS:
        raise UnsupportedOperationError("operation is not supported")
    checked_parameters = _validated_parameters_for(operation, parameters)
    expected_display = _display_for(operation, checked_parameters)
    if not isinstance(display, Mapping) or set(display) != set(expected_display):
        raise MalformedActionError("action display must have exactly the derived fields")
    if _thaw_value(display) != expected_display:
        raise MalformedActionError("action display does not match executable parameters")
    return {
        "action_id": action_id,
        "operation": operation,
        "execution_parameters": checked_parameters,
        "display": expected_display,
    }


def _require_repository(value: object) -> str:
    if type(value) is not str or not _REPOSITORY.fullmatch(value):
        raise MalformedActionError("repository is invalid")
    return value


def _require_sha(value: object, name: str) -> str:
    if type(value) is not str or not _HEAD_SHA.fullmatch(value):
        raise MalformedActionError(f"{name} is invalid")
    return value


def _require_branch(value: object, name: str) -> str:
    if (
        type(value) is not str
        or not 1 <= len(value) <= 128
        or not _BASE.fullmatch(value)
        or ".." in value
        or "//" in value
        or value.endswith(("/", "."))
        or any(part.endswith(".lock") for part in value.split("/"))
    ):
        raise MalformedActionError(f"{name} is invalid")
    return value


def _validated_parameters_for(operation: str, value: object) -> dict[str, object]:
    if operation == _MERGE_OPERATION:
        return _validated_parameters(value)
    if operation == _PUSH_OPERATION:
        return _validated_push_parameters(value)
    if operation == _CREATE_PR_OPERATION:
        return _validated_create_pr_parameters(value)
    raise UnsupportedOperationError("operation is not supported")


def _validated_parameters(value: object) -> dict[str, object]:
    required = {
        "repository",
        "pull_request",
        "expected_head_sha",
        "expected_base",
        "merge_method",
    }
    if not isinstance(value, Mapping) or set(value) not in (required, required | {"expected_base_sha"}):
        raise MalformedActionError("execution parameters must match the closed merge profile")
    repository = value["repository"]
    pull_request = value["pull_request"]
    expected_head_sha = value["expected_head_sha"]
    expected_base = value["expected_base"]
    merge_method = value["merge_method"]
    if type(repository) is not str or not _REPOSITORY.fullmatch(repository):
        raise MalformedActionError("repository is invalid")
    if type(pull_request) is not int or pull_request < 1:
        raise MalformedActionError("pull_request is invalid")
    if type(expected_head_sha) is not str or not _HEAD_SHA.fullmatch(expected_head_sha):
        raise MalformedActionError("expected_head_sha is invalid")
    if (
        type(expected_base) is not str
        or not 1 <= len(expected_base) <= 128
        or not _BASE.fullmatch(expected_base)
    ):
        raise MalformedActionError("expected_base is invalid")
    if merge_method != "merge":
        raise MalformedActionError("merge_method must be merge")
    checked = {
        "repository": repository,
        "pull_request": pull_request,
        "expected_head_sha": expected_head_sha,
        "expected_base": expected_base,
        "merge_method": merge_method,
    }
    if "expected_base_sha" in value:
        expected_base_sha = value["expected_base_sha"]
        if type(expected_base_sha) is not str or not _HEAD_SHA.fullmatch(expected_base_sha):
            raise MalformedActionError("expected_base_sha is invalid")
        checked["expected_base_sha"] = expected_base_sha
    return checked


def _validated_push_parameters(value: object) -> dict[str, object]:
    required = {"repository", "branch", "base_branch", "head_sha", "force"}
    if not isinstance(value, Mapping) or set(value) != required:
        raise MalformedActionError("execution parameters must match the closed push profile")
    force = value["force"]
    if type(force) is not bool:
        raise MalformedActionError("force is invalid")
    return {
        "repository": _require_repository(value["repository"]),
        "branch": _require_branch(value["branch"], "branch"),
        "base_branch": _require_branch(value["base_branch"], "base_branch"),
        "head_sha": _require_sha(value["head_sha"], "head_sha"),
        "force": force,
    }


def _validated_create_pr_parameters(value: object) -> dict[str, object]:
    required = {"repository", "head_branch", "base_branch", "head_sha", "title_body_sha256"}
    if not isinstance(value, Mapping) or set(value) != required:
        raise MalformedActionError(
            "execution parameters must match the closed create_pr profile"
        )
    title_body_sha256 = value["title_body_sha256"]
    if type(title_body_sha256) is not str or not _DIGEST.fullmatch(title_body_sha256):
        raise MalformedActionError("title_body_sha256 is invalid")
    return {
        "repository": _require_repository(value["repository"]),
        "head_branch": _require_branch(value["head_branch"], "head_branch"),
        "base_branch": _require_branch(value["base_branch"], "base_branch"),
        "head_sha": _require_sha(value["head_sha"], "head_sha"),
        "title_body_sha256": title_body_sha256,
    }


def _validate_action_id(value: object) -> None:
    if type(value) is not str or not _ACTION_ID.fullmatch(value):
        raise MalformedActionError("action_id is invalid")


def _display_for(operation: object, parameters: object) -> dict[str, object]:
    if operation == _PUSH_OPERATION:
        return _push_display(parameters)
    if operation == _CREATE_PR_OPERATION:
        return _create_pr_display(parameters)
    if operation != _MERGE_OPERATION:
        raise UnsupportedOperationError("operation is not supported")
    checked = _validated_parameters(parameters)
    repository = checked["repository"]
    pull_request = checked["pull_request"]
    expected_head_sha = checked["expected_head_sha"]
    expected_base = checked["expected_base"]
    base_sha_display = (
        f"; expected_base_sha={checked['expected_base_sha']}"
        if "expected_base_sha" in checked else ""
    )
    return {
        "target": f"PR #{pull_request} -> {expected_base}",
        "scope": (
            f"repository={repository}; expected_head_sha={expected_head_sha}; "
            f"expected_base={expected_base}{base_sha_display}; merge_method=merge"
        ),
        "excluded_operations": list(_EXCLUDED_OPERATIONS),
        "consequence_if_approved": (
            f"PR #{pull_request} changes will be integrated into {expected_base}."
        ),
    }


def _push_display(parameters: object) -> dict[str, object]:
    checked = _validated_push_parameters(parameters)
    repository = checked["repository"]
    branch = checked["branch"]
    base_branch = checked["base_branch"]
    head_sha = checked["head_sha"]
    force = checked["force"]
    if force:
        excluded = list(_PUSH_FORCE_EXCLUDED_OPERATIONS)
        consequence = (
            f"Branch {branch} in {repository} will be force-updated to commit {head_sha}."
        )
    else:
        excluded = list(_PUSH_EXCLUDED_OPERATIONS)
        consequence = (
            f"Commit {head_sha} will be pushed to {branch} in {repository}; "
            "a non-fast-forward update will be refused."
        )
    return {
        "target": f"push {head_sha} -> {branch}",
        "scope": (
            f"repository={repository}; branch={branch}; base_branch={base_branch}; "
            f"head_sha={head_sha}; force={'true' if force else 'false'}"
        ),
        "excluded_operations": excluded,
        "consequence_if_approved": consequence,
    }


def _create_pr_display(parameters: object) -> dict[str, object]:
    checked = _validated_create_pr_parameters(parameters)
    repository = checked["repository"]
    head_branch = checked["head_branch"]
    base_branch = checked["base_branch"]
    head_sha = checked["head_sha"]
    title_body_sha256 = checked["title_body_sha256"]
    return {
        "target": f"new PR {head_branch} -> {base_branch}",
        "scope": (
            f"repository={repository}; head_branch={head_branch}; "
            f"base_branch={base_branch}; head_sha={head_sha}; "
            f"title_body_sha256={title_body_sha256}"
        ),
        "excluded_operations": list(_CREATE_PR_EXCLUDED_OPERATIONS),
        "consequence_if_approved": (
            f"A pull request from {head_branch} into {base_branch} "
            f"will be opened in {repository}."
        ),
    }


def _freeze_value(value: object) -> object:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_value(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_value(item) for item in value)
    return value


def _thaw_value(value: object) -> object:
    if isinstance(value, Mapping):
        return {key: _thaw_value(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_thaw_value(item) for item in value]
    return value


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC).replace(microsecond=0)


def _format_utc(value: datetime.datetime) -> str:
    return value.astimezone(datetime.UTC).strftime(_UTC_TIMESTAMP)


def _parse_utc(value: object) -> datetime.datetime:
    if type(value) is not str:
        raise MalformedActionError("frozen action expiry is invalid")
    try:
        return datetime.datetime.strptime(value, _UTC_TIMESTAMP).replace(tzinfo=datetime.UTC)
    except ValueError:
        raise MalformedActionError("frozen action expiry is invalid") from None
