"""Receipt-ledger coverage for the push / create_pr observation shapes."""

from __future__ import annotations

import copy
import datetime
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from orchestration.lib import action_authority, action_authority_ledger
from orchestration.lib.canonical import canonical_json_sha256
from mothership_github import receipts


BASE = datetime.datetime(2026, 8, 22, 10, 0, 0, tzinfo=datetime.UTC)
HEAD = "a" * 40
PUSH_PARAMETERS = {
    "repository": "UMEBOSHIISAN/mothership",
    "branch": "feature/thing",
    "base_branch": "main",
    "head_sha": HEAD,
    "force": False,
}
CREATE_PR_PARAMETERS = {
    "repository": "UMEBOSHIISAN/mothership",
    "head_branch": "feature/thing",
    "base_branch": "main",
    "head_sha": HEAD,
    "title_body_sha256": canonical_json_sha256({"title": "T", "body": "B"}),
}


class ProfileReceiptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="mothership-receipts-profiles-")
        self.root = pathlib.Path(self.temp.name)
        self.authority_dir = self.root / "authority"
        self.receipt_dir = self.root / "receipts"
        self.authority_dir.mkdir(mode=0o700)
        self.receipt_dir.mkdir(mode=0o700)
        self.authority = self.authority_dir / "events.jsonl"
        self.receipt = self.receipt_dir / "events.jsonl"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _start(self, operation: str, parameters: dict[str, object], action_id: str):
        with mock.patch.object(action_authority, "_utc_now", return_value=BASE):
            action = action_authority.freeze_action(
                action_id, operation, copy.deepcopy(parameters)
            )
        with (
            mock.patch.object(
                action_authority, "_utc_now", return_value=BASE + datetime.timedelta(seconds=1)
            ),
            mock.patch.object(
                action_authority_ledger,
                "_utc_now",
                return_value=BASE + datetime.timedelta(seconds=1),
            ),
        ):
            approval = action_authority_ledger.record_action_decision(
                self.authority,
                action,
                "approve",
                action.action["action_id"],
                action.action_sha256,
            )
        with mock.patch.object(
            action_authority_ledger, "_utc_now", return_value=BASE + datetime.timedelta(seconds=2)
        ):
            consume_event, consumed_action = action_authority_ledger.consume_action(
                self.authority,
                approval["event_id"],
                action.action["action_id"],
                action.action_sha256,
            )
        with mock.patch.object(
            receipts, "_utc_now", return_value=BASE + datetime.timedelta(seconds=3)
        ):
            return receipts.record_attempt_started(
                self.receipt, self.authority, consume_event, consumed_action
            )

    def _finish(self, started, outcome, observation):
        with mock.patch.object(
            receipts, "_utc_now", return_value=BASE + datetime.timedelta(seconds=4)
        ):
            return receipts.record_attempt_finished(
                self.receipt, started, outcome, observation
            )

    def _read(self) -> list[dict[str, object]]:
        if not self.receipt.exists():
            return []
        return [json.loads(line) for line in self.receipt.read_text().splitlines()]

    # -- push observations ---------------------------------------------------

    def test_push_success_observation_round_trips(self) -> None:
        started = self._start("github.push", PUSH_PARAMETERS, "act-push-001")
        observation = {"pushed": True, "branch_head_sha": HEAD, "rejected": False}
        finished = self._finish(started, "success", observation)
        self.assertEqual(observation, finished["observation"])
        self.assertEqual([started, finished], self._read())

    def test_push_failure_requires_definitive_rejection(self) -> None:
        started = self._start("github.push", PUSH_PARAMETERS, "act-push-001")
        before = self.receipt.read_bytes()
        finished = self._finish(
            started,
            "failure",
            {"pushed": False, "branch_head_sha": None, "rejected": True},
        )
        self.assertEqual("failure", finished["outcome"])
        for observation in (
            {"pushed": False, "branch_head_sha": None, "rejected": False},
            {"pushed": True, "branch_head_sha": HEAD, "rejected": True},
            {"pushed": False, "branch_head_sha": HEAD, "rejected": True},
        ):
            with self.subTest(observation=observation):
                self.receipt.write_bytes(before)
                with self.assertRaises(receipts.ReceiptValidationError):
                    self._finish(started, "failure", observation)

    def test_push_success_requires_pushed_fact_and_head(self) -> None:
        started = self._start("github.push", PUSH_PARAMETERS, "act-push-001")
        before = self.receipt.read_bytes()
        for observation in (
            {"pushed": False, "branch_head_sha": HEAD, "rejected": False},
            {"pushed": True, "branch_head_sha": None, "rejected": False},
            {"pushed": True, "branch_head_sha": HEAD, "rejected": True},
            {"pushed": True, "branch_head_sha": HEAD, "rejected": False, "http_status": 200},
        ):
            with self.subTest(observation=observation):
                self.receipt.write_bytes(before)
                with self.assertRaises(receipts.ReceiptValidationError):
                    self._finish(started, "success", observation)

    # -- create_pr observations ----------------------------------------------

    def test_create_pr_created_and_preexisting_success_round_trip(self) -> None:
        started = self._start("github.create_pr", CREATE_PR_PARAMETERS, "act-create-pr-001")
        created = {
            "http_status": 201,
            "pull_request": 9,
            "head_sha": HEAD,
            "preexisting": False,
        }
        finished = self._finish(started, "success", created)
        self.assertEqual(created, finished["observation"])

        started2 = self._start("github.create_pr", CREATE_PR_PARAMETERS, "act-create-pr-002")
        preexisting = {
            "http_status": 200,
            "pull_request": 9,
            "head_sha": HEAD,
            "preexisting": True,
        }
        finished2 = self._finish(started2, "success", preexisting)
        self.assertEqual(preexisting, finished2["observation"])

    def test_create_pr_success_rejects_inconsistent_facts(self) -> None:
        started = self._start("github.create_pr", CREATE_PR_PARAMETERS, "act-create-pr-001")
        before = self.receipt.read_bytes()
        for observation in (
            # 201 must not claim preexisting; 200 must not claim created.
            {"http_status": 201, "pull_request": 9, "head_sha": HEAD, "preexisting": True},
            {"http_status": 200, "pull_request": 9, "head_sha": HEAD, "preexisting": False},
            {"http_status": 201, "pull_request": None, "head_sha": HEAD, "preexisting": False},
            {"http_status": 422, "pull_request": 9, "head_sha": HEAD, "preexisting": False},
        ):
            with self.subTest(observation=observation):
                self.receipt.write_bytes(before)
                with self.assertRaises(receipts.ReceiptValidationError):
                    self._finish(started, "success", observation)

    def test_create_pr_failure_rejects_positive_facts(self) -> None:
        started = self._start("github.create_pr", CREATE_PR_PARAMETERS, "act-create-pr-001")
        before = self.receipt.read_bytes()
        finished = self._finish(
            started,
            "failure",
            {"http_status": 422, "pull_request": None, "head_sha": None, "preexisting": False},
        )
        self.assertEqual("failure", finished["outcome"])
        self.receipt.write_bytes(before)
        with self.assertRaises(receipts.ReceiptValidationError):
            self._finish(
                started,
                "failure",
                {"http_status": 422, "pull_request": 9, "head_sha": None, "preexisting": False},
            )

    def test_unknown_observation_shape_is_rejected(self) -> None:
        # The receipt ledger validates closed observation shapes; operation
        # binding itself lives in the executors, as in the merge-only era.
        started = self._start("github.push", PUSH_PARAMETERS, "act-push-001")
        for observation in (
            {"pushed": True, "branch_head_sha": HEAD},
            {"pushed": True, "branch_head_sha": HEAD, "rejected": False, "extra": 1},
            {"http_status": 201, "pull_request": 9, "head_sha": HEAD},
            {},
        ):
            with self.subTest(observation=observation):
                with self.assertRaises(receipts.ReceiptValidationError):
                    self._finish(started, "success", observation)


if __name__ == "__main__":
    unittest.main()
