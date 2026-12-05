"""Closed ``github.push`` / ``github.create_pr`` FrozenAction profile tests."""

from __future__ import annotations

import copy
import datetime
import os
import pathlib
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from unittest import mock

from mothership.action_review import build_review_request
from orchestration.lib import action_authority, action_authority_ledger
from orchestration.lib.action_authority import (
    FrozenAction,
    MalformedActionError,
    UnsupportedOperationError,
    action_sha256,
    freeze_action,
)
from orchestration.lib.canonical import canonical_json_sha256
from orchestration.lib.contracts import validate_contract
from orchestration.lib.errors import ContractError


REPOSITORY = "UMEBOSHIISAN/mothership"
HEAD_SHA = "a" * 40
TITLE = "Add the thing"
BODY = "Because it is needed."
CONTENT_DIGEST = canonical_json_sha256({"title": TITLE, "body": BODY})

PUSH_PARAMETERS = {
    "repository": REPOSITORY,
    "branch": "feature/thing",
    "base_branch": "main",
    "head_sha": HEAD_SHA,
    "force": False,
}

CREATE_PR_PARAMETERS = {
    "repository": REPOSITORY,
    "head_branch": "feature/thing",
    "base_branch": "main",
    "head_sha": HEAD_SHA,
    "title_body_sha256": CONTENT_DIGEST,
}

_EPOCH = datetime.datetime(2026, 8, 22, 10, 0, 0, tzinfo=datetime.UTC)
_TMP_ROOT = pathlib.Path(tempfile.gettempdir()).resolve() / "mothership-profile-tests"


def _plain(value):
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_plain(item) for item in value]
    return value


def _freeze(operation: str, parameters: dict[str, object], action_id: str) -> FrozenAction:
    return freeze_action(action_id, operation, copy.deepcopy(parameters))


class PushProfileTests(unittest.TestCase):
    def freeze(self, parameters: dict[str, object] | None = None) -> FrozenAction:
        return _freeze(
            "github.push",
            PUSH_PARAMETERS if parameters is None else parameters,
            "act-push-001",
        )

    def test_freeze_derives_exact_display_without_force(self) -> None:
        frozen = self.freeze()
        display = frozen.action["display"]
        self.assertEqual(f"push {HEAD_SHA} -> feature/thing", display["target"])
        self.assertEqual(
            f"repository={REPOSITORY}; branch=feature/thing; base_branch=main; "
            f"head_sha={HEAD_SHA}; force=false",
            display["scope"],
        )
        self.assertEqual(
            ["merge", "pull_request_create", "force_push", "branch_delete"],
            list(display["excluded_operations"]),
        )
        self.assertEqual(
            f"Commit {HEAD_SHA} will be pushed to feature/thing in {REPOSITORY}; "
            "a non-fast-forward update will be refused.",
            display["consequence_if_approved"],
        )
        self.assertEqual(frozen.action_sha256, action_sha256(_plain(frozen.action)))

    def test_freeze_with_explicit_force_binds_force_update(self) -> None:
        frozen = self.freeze({**PUSH_PARAMETERS, "force": True})
        display = frozen.action["display"]
        self.assertIn("force=true", display["scope"])
        self.assertEqual(
            ["merge", "pull_request_create", "branch_delete", "tag_push"],
            list(display["excluded_operations"]),
        )
        self.assertEqual(
            f"Branch feature/thing in {REPOSITORY} will be force-updated to "
            f"commit {HEAD_SHA}.",
            display["consequence_if_approved"],
        )
        self.assertNotEqual(frozen.action_sha256, self.freeze().action_sha256)

    def test_missing_force_is_refused_no_implicit_default(self) -> None:
        parameters = {k: v for k, v in PUSH_PARAMETERS.items() if k != "force"}
        with self.assertRaises(MalformedActionError):
            self.freeze(parameters)

    def test_non_boolean_force_is_refused(self) -> None:
        for force in (1, 0, "true", None):
            with self.subTest(force=force):
                with self.assertRaises(MalformedActionError):
                    self.freeze({**PUSH_PARAMETERS, "force": force})

    def test_missing_and_malformed_parameters_are_refused(self) -> None:
        for missing in ("repository", "branch", "base_branch", "head_sha"):
            with self.subTest(missing=missing):
                parameters = {k: v for k, v in PUSH_PARAMETERS.items() if k != missing}
                with self.assertRaises(MalformedActionError):
                    self.freeze(parameters)
        for bad_sha in ("A" * 40, "a" * 39, "g" * 40, 42):
            with self.subTest(head_sha=bad_sha):
                with self.assertRaises(MalformedActionError):
                    self.freeze({**PUSH_PARAMETERS, "head_sha": bad_sha})
        for bad_branch in ("", "-bad", "a" * 129, "has space", "dots..dots"):
            with self.subTest(branch=bad_branch):
                with self.assertRaises(MalformedActionError):
                    self.freeze({**PUSH_PARAMETERS, "branch": bad_branch})

    def test_extra_or_foreign_parameters_are_refused(self) -> None:
        for extra in (
            {"pull_request": 5},
            {"merge_method": "merge"},
            {"title_body_sha256": CONTENT_DIGEST},
            {"expected_base_sha": "b" * 40},
        ):
            with self.subTest(extra=extra):
                with self.assertRaises(MalformedActionError):
                    self.freeze({**PUSH_PARAMETERS, **extra})

    def test_each_parameter_change_changes_digest(self) -> None:
        original = self.freeze()
        for change in (
            {"branch": "feature/other"},
            {"base_branch": "develop"},
            {"head_sha": "b" * 40},
            {"force": True},
            {"repository": "UMEBOSHIISAN/other"},
        ):
            with self.subTest(change=change):
                changed = self.freeze({**PUSH_PARAMETERS, **change})
                self.assertNotEqual(original.action_sha256, changed.action_sha256)


class CreatePrProfileTests(unittest.TestCase):
    def freeze(self, parameters: dict[str, object] | None = None) -> FrozenAction:
        return _freeze(
            "github.create_pr",
            CREATE_PR_PARAMETERS if parameters is None else parameters,
            "act-create-pr-001",
        )

    def test_freeze_derives_exact_display(self) -> None:
        frozen = self.freeze()
        display = frozen.action["display"]
        self.assertEqual("new PR feature/thing -> main", display["target"])
        self.assertEqual(
            f"repository={REPOSITORY}; head_branch=feature/thing; base_branch=main; "
            f"head_sha={HEAD_SHA}; title_body_sha256={CONTENT_DIGEST}",
            display["scope"],
        )
        self.assertEqual(
            ["merge", "force_push", "branch_delete", "tag_push"],
            list(display["excluded_operations"]),
        )
        self.assertEqual(
            f"A pull request from feature/thing into main will be opened in {REPOSITORY}.",
            display["consequence_if_approved"],
        )
        self.assertEqual(frozen.action_sha256, action_sha256(_plain(frozen.action)))

    def test_missing_title_body_hash_is_refused(self) -> None:
        parameters = {k: v for k, v in CREATE_PR_PARAMETERS.items() if k != "title_body_sha256"}
        with self.assertRaises(MalformedActionError):
            self.freeze(parameters)

    def test_malformed_title_body_hash_is_refused(self) -> None:
        for bad in ("A" * 64, "a" * 63, "z" * 64, 7, None):
            with self.subTest(title_body_sha256=bad):
                with self.assertRaises(MalformedActionError):
                    self.freeze({**CREATE_PR_PARAMETERS, "title_body_sha256": bad})

    def test_raw_content_parameters_are_refused(self) -> None:
        # The profile binds only the digest; raw title/body must not freeze.
        for extra in ({"title": TITLE}, {"body": BODY}, {"title": TITLE, "body": BODY}):
            with self.subTest(extra=extra):
                with self.assertRaises(MalformedActionError):
                    self.freeze({**CREATE_PR_PARAMETERS, **extra})

    def test_missing_and_foreign_parameters_are_refused(self) -> None:
        for missing in ("repository", "head_branch", "base_branch", "head_sha"):
            with self.subTest(missing=missing):
                parameters = {k: v for k, v in CREATE_PR_PARAMETERS.items() if k != missing}
                with self.assertRaises(MalformedActionError):
                    self.freeze(parameters)
        for extra in ({"force": False}, {"pull_request": 5}, {"branch": "feature/thing"}):
            with self.subTest(extra=extra):
                with self.assertRaises(MalformedActionError):
                    self.freeze({**CREATE_PR_PARAMETERS, **extra})

    def test_content_digest_change_changes_action_digest(self) -> None:
        other = canonical_json_sha256({"title": TITLE, "body": "Different."})
        changed = self.freeze({**CREATE_PR_PARAMETERS, "title_body_sha256": other})
        self.assertNotEqual(self.freeze().action_sha256, changed.action_sha256)


class ProfileBoundaryTests(unittest.TestCase):
    def test_parameters_do_not_cross_profiles(self) -> None:
        with self.assertRaises(MalformedActionError):
            _freeze("github.create_pr", PUSH_PARAMETERS, "act-x-001")
        with self.assertRaises(MalformedActionError):
            _freeze("github.push", CREATE_PR_PARAMETERS, "act-x-002")

    def test_unknown_operation_is_still_unsupported(self) -> None:
        with self.assertRaises(UnsupportedOperationError):
            _freeze("github.delete_branch", PUSH_PARAMETERS, "act-x-003")


class ProfileContractTests(unittest.TestCase):
    def approval_event(self, frozen: FrozenAction) -> dict[str, object]:
        return {
            "schema_version": "authority-action-approval.v0",
            "event_type": "authority_action_approval",
            "event_id": "event-" + "1" * 32,
            "decision": "approve",
            "approver_class": "human",
            "action": _plain(frozen.action),
            "action_sha256": frozen.action_sha256,
            "recorded_at": "2026-08-22T10:00:00Z",
            "expires_at": "2026-08-22T10:10:00Z",
            "max_uses": 1,
        }

    def test_push_and_create_pr_approvals_validate_on_v0_and_v1(self) -> None:
        for operation, parameters, action_id in (
            ("github.push", PUSH_PARAMETERS, "act-push-001"),
            ("github.create_pr", CREATE_PR_PARAMETERS, "act-create-pr-001"),
        ):
            frozen = _freeze(operation, parameters, action_id)
            with self.subTest(operation=operation, version="v0"):
                validate_contract("authority-action-approval", self.approval_event(frozen))
            with self.subTest(operation=operation, version="v1"):
                event = self.approval_event(frozen)
                event["schema_version"] = "authority-action-approval.v1"
                event["request_id"] = "review-001"
                event["request_sha256"] = "c" * 64
                event["host_context"] = {
                    "host_id": "host-test",
                    "session_id": "session-test",
                    "actor_id": "actor-test",
                    "runtime_generation": "generation-test",
                    "scope": [operation],
                }
                validate_contract("authority-action-approval.v1", event)

    def test_cross_profile_parameter_mix_is_rejected_by_schema(self) -> None:
        frozen = _freeze("github.push", PUSH_PARAMETERS, "act-push-001")
        event = self.approval_event(frozen)
        action = copy.deepcopy(event["action"])
        action["execution_parameters"] = copy.deepcopy(CREATE_PR_PARAMETERS)
        event["action"] = action
        with self.assertRaises(ContractError):
            validate_contract("authority-action-approval", event)

    def test_review_request_accepts_new_profiles(self) -> None:
        for operation, parameters, action_id in (
            ("github.push", PUSH_PARAMETERS, "act-push-001"),
            ("github.create_pr", CREATE_PR_PARAMETERS, "act-create-pr-001"),
        ):
            with self.subTest(operation=operation):
                with mock.patch.object(action_authority, "_utc_now", return_value=_EPOCH):
                    frozen = _freeze(operation, parameters, action_id)
                    request = build_review_request(
                        frozen,
                        request_id="review-001",
                        host_context={
                            "host_id": "host-test",
                            "session_id": "session-test",
                            "actor_id": "actor-test",
                            "runtime_generation": "generation-test",
                            "scope": [operation],
                        },
                    )
                self.assertEqual(operation, request["action"]["operation"])
                validate_contract("authority-action-review-request", request)


class ProfileLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        _TMP_ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(_TMP_ROOT, 0o700)
        self._temporary = tempfile.TemporaryDirectory(dir=_TMP_ROOT)
        self.workdir = pathlib.Path(self._temporary.name)
        self.authority_dir = self.workdir / "authority-action"
        self.authority_dir.mkdir(mode=0o700)
        self.path = self.authority_dir / "events.jsonl"

    def tearDown(self) -> None:
        self._temporary.cleanup()
        _TMP_ROOT.rmdir()

    def test_push_and_create_pr_actions_record_and_consume(self) -> None:
        for operation, parameters, action_id in (
            ("github.push", PUSH_PARAMETERS, "act-push-001"),
            ("github.create_pr", CREATE_PR_PARAMETERS, "act-create-pr-001"),
        ):
            with self.subTest(operation=operation):
                with mock.patch.object(action_authority, "_utc_now", return_value=_EPOCH):
                    frozen = _freeze(operation, parameters, action_id)
                recorded_at = _EPOCH + datetime.timedelta(seconds=1)
                with (
                    mock.patch.object(action_authority, "_utc_now", return_value=recorded_at),
                    mock.patch.object(action_authority_ledger, "_utc_now", return_value=recorded_at),
                ):
                    approval = action_authority_ledger.record_action_decision(
                        self.path,
                        frozen,
                        "approve",
                        frozen.action["action_id"],
                        frozen.action_sha256,
                    )
                consumed_at = _EPOCH + datetime.timedelta(seconds=2)
                with mock.patch.object(
                    action_authority_ledger, "_utc_now", return_value=consumed_at
                ):
                    event, action = action_authority_ledger.consume_action(
                        self.path,
                        approval["event_id"],
                        approval["action"]["action_id"],
                        approval["action_sha256"],
                    )
                self.assertEqual(operation, action["operation"])
                self.assertEqual("authority_action_consume", event["event_type"])


if __name__ == "__main__":
    unittest.main()
