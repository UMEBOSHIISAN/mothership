"""Executor coverage for the ``github.create_pr`` and ``github.push`` profiles."""

from __future__ import annotations

import copy
import datetime
import pathlib
import unittest
from unittest import mock

from mothership_github import executor
from mothership_github.transport import ActionPreflightError
from orchestration.lib import action_authority
from orchestration.lib.canonical import canonical_json_sha256


_NOW = datetime.datetime(2026, 9, 21, 10, 0, 0, tzinfo=datetime.UTC)
_HEAD = "a" * 40
_OTHER = "b" * 40
_THIRD = "c" * 40
_TITLE = "Add the thing"
_BODY = "Because it is needed."
_CREATE_PARAMETERS = {
    "repository": "owner/repo",
    "head_branch": "feature/thing",
    "base_branch": "main",
    "head_sha": _HEAD,
    "title_body_sha256": canonical_json_sha256({"title": _TITLE, "body": _BODY}),
}
_PUSH_PARAMETERS = {
    "repository": "owner/repo",
    "branch": "feature/thing",
    "base_branch": "main",
    "head_sha": _HEAD,
    "force": False,
}
_EXISTING = {
    "http_status": 200,
    "number": 9,
    "state": "open",
    "head_sha": _HEAD,
    "head_ref": "feature/thing",
    "base_ref": "main",
}


class FakeCreateTransport:
    def __init__(self, existing=None, create_result=None, find_results=None):
        self.existing = existing
        self.find_results = list(find_results) if find_results is not None else None
        self.create_result = (
            create_result
            if create_result is not None
            else {"http_status": 201, "number": 9, "head_sha": _HEAD}
        )
        self.find_calls = []
        self.post_calls = []

    def find_open_pull_request(self, repository, head_branch, base_branch):
        self.find_calls.append((repository, head_branch, base_branch))
        if self.find_results is not None:
            result = self.find_results.pop(0)
        else:
            result = self.existing
        if isinstance(result, BaseException):
            raise result
        return copy.deepcopy(result)

    def create_pull_request(self, **kwargs):
        self.post_calls.append(copy.deepcopy(kwargs))
        if isinstance(self.create_result, BaseException):
            raise self.create_result
        return copy.deepcopy(self.create_result)


class FakePushTransport:
    def __init__(self, heads=(), ancestor=True, push_result=None):
        self.heads = list(heads)
        self.ancestor = ancestor
        self.push_result = (
            push_result
            if push_result is not None
            else {"pushed": True, "rejected": False, "ambiguous": False}
        )
        self.head_calls = 0
        self.push_calls = []

    def remote_branch_head(self, repository, branch):
        self.head_calls += 1
        value = self.heads.pop(0) if self.heads else None
        if isinstance(value, BaseException):
            raise value
        return {"branch_head_sha": value}

    def is_ancestor(self, ancestor_sha, descendant_sha):
        if isinstance(self.ancestor, BaseException):
            raise self.ancestor
        return self.ancestor

    def push(self, repository, *, head_sha, branch, force):
        self.push_calls.append(
            {"repository": repository, "head_sha": head_sha, "branch": branch, "force": force}
        )
        if isinstance(self.push_result, BaseException):
            raise self.push_result
        return copy.deepcopy(self.push_result)


class ProfileExecutorTests(unittest.TestCase):
    def setUp(self):
        self.authority_path = pathlib.Path("/tmp/anb-authority.jsonl")
        self.receipt_path = pathlib.Path("/tmp/anb-receipts.jsonl")
        self.finishes = []

    def _prepare(self, operation, parameters, action_id):
        with mock.patch.object(action_authority, "_utc_now", return_value=_NOW):
            frozen = action_authority.freeze_action(
                action_id, operation, copy.deepcopy(parameters)
            )
        verified_action = copy.deepcopy(action_authority._thaw_value(frozen.action))
        consume_event = {
            "schema_version": "authority-action-consume.v0",
            "event_type": "authority_action_consume",
            "event_id": "event-" + "1" * 32,
            "approval_event_id": "event-" + "2" * 32,
            "action_id": action_id,
            "action_sha256": frozen.action_sha256,
            "consumed_at": "2026-09-21T10:01:00Z",
            "expires_at": frozen.expires_at,
        }
        started = {
            "schema_version": "github-execution-attempt.v1",
            "event_type": "attempt_started",
            "event_id": "event-start-1",
            "action_id": action_id,
            "action_sha256": frozen.action_sha256,
            "consume_event_id": consume_event["event_id"],
            "recorded_at": "2026-09-21T10:01:01Z",
        }

        def finish(path, started_value, outcome, observation):
            self.finishes.append((outcome, copy.deepcopy(observation)))
            return {
                "schema_version": "github-execution-attempt.v1",
                "event_type": "attempt_finished",
                "event_id": "event-finish-1",
                "attempt_started_event_id": started_value["event_id"],
                "outcome": outcome,
                "observation": copy.deepcopy(observation),
                "recorded_at": "2026-09-21T10:01:02Z",
            }

        patches = [
            mock.patch.object(action_authority, "_utc_now", return_value=_NOW),
            mock.patch.object(
                executor, "consume_action", return_value=(consume_event, verified_action)
            ),
            mock.patch.object(executor, "record_attempt_started", return_value=started),
            mock.patch.object(executor, "record_attempt_finished", side_effect=finish),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.consume_mock = patches[0]
        return frozen, consume_event

    # -- create_pr ---------------------------------------------------------

    def test_create_pr_posts_once_and_succeeds(self):
        frozen, consume_event = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        transport = FakeCreateTransport()
        result = executor.execute_action_create_pr(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
            title=_TITLE,
            body=_BODY,
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(
            {"http_status": 201, "pull_request": 9, "head_sha": _HEAD, "preexisting": False},
            result["observation"],
        )
        self.assertEqual(1, len(transport.post_calls))
        self.assertEqual(
            {
                "repository": "owner/repo",
                "head_branch": "feature/thing",
                "base_branch": "main",
                "title": _TITLE,
                "body": _BODY,
            },
            transport.post_calls[0],
        )

    def test_create_pr_existing_matching_pr_is_the_result(self):
        frozen, consume_event = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        transport = FakeCreateTransport(existing=_EXISTING)
        result = executor.execute_action_create_pr(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
            title=_TITLE,
            body=_BODY,
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(
            {"http_status": 200, "pull_request": 9, "head_sha": _HEAD, "preexisting": True},
            result["observation"],
        )
        self.assertEqual([], transport.post_calls)

    def test_create_pr_existing_different_head_refused_before_consume(self):
        frozen, consume_event = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        transport = FakeCreateTransport(existing={**_EXISTING, "head_sha": _OTHER})
        with mock.patch.object(executor, "consume_action") as consume:
            with self.assertRaises(ActionPreflightError):
                executor.execute_action_create_pr(
                    self.authority_path,
                    self.receipt_path,
                    frozen,
                    consume_event["approval_event_id"],
                    transport,
                    title=_TITLE,
                    body=_BODY,
                )
            consume.assert_not_called()
        self.assertEqual([], transport.post_calls)

    def test_create_pr_content_mismatch_refused_before_any_io(self):
        frozen, consume_event = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        transport = FakeCreateTransport()
        with self.assertRaises(executor.ActionExecutionError):
            executor.execute_action_create_pr(
                self.authority_path,
                self.receipt_path,
                frozen,
                consume_event["approval_event_id"],
                transport,
                title=_TITLE,
                body="tampered body",
            )
        self.assertEqual([], transport.find_calls)
        self.assertEqual([], transport.post_calls)
        self.assertEqual([], self.finishes)

    def test_create_pr_422_race_resolves_to_preexisting(self):
        frozen, consume_event = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        transport = FakeCreateTransport(
            find_results=[None, _EXISTING],
            create_result={"http_status": 422, "number": None, "head_sha": None},
        )
        result = executor.execute_action_create_pr(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
            title=_TITLE,
            body=_BODY,
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(True, result["observation"]["preexisting"])
        self.assertEqual(9, result["observation"]["pull_request"])

    def test_create_pr_recognized_failure_and_ambiguous_outcomes(self):
        frozen, consume_event = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        failure = FakeCreateTransport(
            create_result={"http_status": 403, "number": None, "head_sha": None}
        )
        result = executor.execute_action_create_pr(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            failure,
            title=_TITLE,
            body=_BODY,
        )
        self.assertEqual("failure", result["status"])

        frozen2, consume_event2 = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        ambiguous = FakeCreateTransport(
            create_result={"http_status": 503, "number": None, "head_sha": None}
        )
        result2 = executor.execute_action_create_pr(
            self.authority_path,
            self.receipt_path,
            frozen2,
            consume_event2["approval_event_id"],
            ambiguous,
            title=_TITLE,
            body=_BODY,
        )
        self.assertEqual("reconciliation_required", result2["status"])

    def test_create_pr_rejects_merge_action(self):
        frozen, consume_event = self._prepare(
            "github.merge_pr",
            {
                "repository": "owner/repo",
                "pull_request": 7,
                "expected_head_sha": _HEAD,
                "expected_base": "main",
                "expected_base_sha": _OTHER,
                "merge_method": "merge",
            },
            "act-merge-pr-001",
        )
        with self.assertRaises(executor.ActionExecutionError):
            executor.execute_action_create_pr(
                self.authority_path,
                self.receipt_path,
                frozen,
                consume_event["approval_event_id"],
                FakeCreateTransport(),
                title=_TITLE,
                body=_BODY,
            )

    # -- push ---------------------------------------------------------------

    def test_push_success_with_readback(self):
        frozen, consume_event = self._prepare("github.push", _PUSH_PARAMETERS, "act-push-001")
        transport = FakePushTransport(heads=[_OTHER, _HEAD], ancestor=True)
        result = executor.execute_action_push(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(
            {"pushed": True, "branch_head_sha": _HEAD, "rejected": False},
            result["observation"],
        )
        self.assertEqual(
            [
                {
                    "repository": "owner/repo",
                    "head_sha": _HEAD,
                    "branch": "feature/thing",
                    "force": False,
                }
            ],
            transport.push_calls,
        )

    def test_push_already_at_target_skips_mutation(self):
        frozen, consume_event = self._prepare("github.push", _PUSH_PARAMETERS, "act-push-001")
        transport = FakePushTransport(heads=[_HEAD])
        result = executor.execute_action_push(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
        )
        self.assertEqual("success", result["status"])
        self.assertEqual([], transport.push_calls)

    def test_push_non_fast_forward_refused_before_consume_without_force(self):
        frozen, consume_event = self._prepare("github.push", _PUSH_PARAMETERS, "act-push-001")
        transport = FakePushTransport(heads=[_OTHER], ancestor=False)
        with mock.patch.object(executor, "consume_action") as consume:
            with self.assertRaises(ActionPreflightError):
                executor.execute_action_push(
                    self.authority_path,
                    self.receipt_path,
                    frozen,
                    consume_event["approval_event_id"],
                    transport,
                )
            consume.assert_not_called()
        self.assertEqual([], transport.push_calls)

    def test_push_force_bound_allows_non_fast_forward(self):
        parameters = {**_PUSH_PARAMETERS, "force": True}
        frozen, consume_event = self._prepare("github.push", parameters, "act-push-001")
        transport = FakePushTransport(heads=[_OTHER, _HEAD], ancestor=False)
        result = executor.execute_action_push(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(True, transport.push_calls[0]["force"])

    def test_push_definitive_rejection_is_failure(self):
        frozen, consume_event = self._prepare("github.push", _PUSH_PARAMETERS, "act-push-001")
        transport = FakePushTransport(
            heads=[_OTHER],
            ancestor=True,
            push_result={"pushed": False, "rejected": True, "ambiguous": False},
        )
        result = executor.execute_action_push(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
        )
        self.assertEqual("failure", result["status"])
        self.assertEqual(
            {"pushed": False, "branch_head_sha": None, "rejected": True},
            result["observation"],
        )

    def test_push_readback_mismatch_requires_reconciliation(self):
        frozen, consume_event = self._prepare("github.push", _PUSH_PARAMETERS, "act-push-001")
        transport = FakePushTransport(heads=[_OTHER, _THIRD], ancestor=True)
        result = executor.execute_action_push(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
        )
        self.assertEqual("reconciliation_required", result["status"])
        self.assertEqual(_THIRD, result["observation"]["branch_head_sha"])

    def test_push_ambiguous_facts_require_reconciliation(self):
        frozen, consume_event = self._prepare("github.push", _PUSH_PARAMETERS, "act-push-001")
        transport = FakePushTransport(
            heads=[_OTHER],
            ancestor=True,
            push_result={"pushed": False, "rejected": False, "ambiguous": True},
        )
        result = executor.execute_action_push(
            self.authority_path,
            self.receipt_path,
            frozen,
            consume_event["approval_event_id"],
            transport,
        )
        self.assertEqual("reconciliation_required", result["status"])

    def test_push_rejects_create_pr_action(self):
        frozen, consume_event = self._prepare(
            "github.create_pr", _CREATE_PARAMETERS, "act-create-pr-001"
        )
        with self.assertRaises(executor.ActionExecutionError):
            executor.execute_action_push(
                self.authority_path,
                self.receipt_path,
                frozen,
                consume_event["approval_event_id"],
                FakePushTransport(),
            )


if __name__ == "__main__":
    unittest.main()
