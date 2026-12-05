"""Offline end-to-end pipelines for the create_pr and push profiles.

Real Core ledgers and receipt ledgers throughout; transports are fakes,
except one push case that drives the real git CLI transport against local
bare repositories.
"""

from __future__ import annotations

import copy
import io
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

from orchestration.lib.action_authority import freeze_action
from orchestration.lib.action_authority_ledger import (
    record_action_decision,
    ActionAuthorityLedgerError,
)
from orchestration.lib.canonical import canonical_json_sha256
from mothership_github.executor import (
    execute_action_create_pr,
    execute_action_push,
)
from mothership_github.external_action import build_external_action_receipt
from mothership_github.git_transport import GitCliPushTransport
from mothership_github.transport import ActionPreflightError
from mothership_github.verification import verify_create_pr, verify_push


HEAD = "a" * 40
TITLE = "Add the thing"
BODY = "Because it is needed."
CREATE_PARAMETERS = {
    "repository": "owner/repo",
    "head_branch": "feature/thing",
    "base_branch": "main",
    "head_sha": HEAD,
    "title_body_sha256": canonical_json_sha256({"title": TITLE, "body": BODY}),
}
EXISTING = {
    "http_status": 200,
    "number": 9,
    "state": "open",
    "head_sha": HEAD,
    "head_ref": "feature/thing",
    "base_ref": "main",
}


class FakeCreateTransport:
    def __init__(self, existing=None, create_result=None):
        self.existing = existing
        self.create_result = (
            create_result
            if create_result is not None
            else {"http_status": 201, "number": 9, "head_sha": HEAD}
        )
        self.post_calls = []

    def find_open_pull_request(self, repository, head_branch, base_branch):
        return copy.deepcopy(self.existing)

    def create_pull_request(self, **kwargs):
        self.post_calls.append(copy.deepcopy(kwargs))
        return copy.deepcopy(self.create_result)


class FakePushTransport:
    def __init__(self, heads=(), push_result=None):
        self.heads = list(heads)
        self.push_result = (
            push_result
            if push_result is not None
            else {"pushed": True, "rejected": False, "ambiguous": False}
        )

    def remote_branch_head(self, repository, branch):
        value = self.heads.pop(0) if self.heads else None
        return {"branch_head_sha": value}

    def is_ancestor(self, ancestor_sha, descendant_sha):
        return True

    def push(self, repository, *, head_sha, branch, force):
        return copy.deepcopy(self.push_result)


class ReadBackResponse(io.BytesIO):
    status = 200

    def __init__(self, payload):
        super().__init__(json.dumps(payload).encode())
        self.headers = {}

    def getcode(self):
        return self.status


class ReadBackOpener:
    def __init__(self, payloads):
        self.payloads = [copy.deepcopy(payload) for payload in payloads]
        self.requests = []

    def __call__(self, request, *, timeout):
        self.requests.append((request, timeout))
        if not self.payloads:
            raise AssertionError("unexpected extra read-back request")
        return ReadBackResponse(self.payloads.pop(0))


class FailingOpener:
    def __call__(self, request, *, timeout):
        raise OSError("network down")


class PipelineProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pipeline-profiles-")
        self.root = pathlib.Path(self.temp.name).resolve()
        self.root.chmod(0o700)
        self.authority = self.root / "authority.jsonl"
        self.attempts = self.root / "attempts.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def rows(self, path):
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def approve(self, action_id, operation, parameters):
        action = freeze_action(action_id, operation, copy.deepcopy(parameters))
        approval = record_action_decision(
            self.authority, action, "approve", action_id, action.action_sha256
        )
        return action, approval

    def receipt_for(self, action, approval):
        consume = self.rows(self.authority)[-1]
        start, finish = self.rows(self.attempts)[-2:]
        return build_external_action_receipt(
            start,
            finish,
            expected_action_id=action.action["action_id"],
            expected_action_sha256=action.action_sha256,
            expected_consume_event_id=consume["event_id"],
            executor_ref={"ref_id": "executor:offline-pipeline", "sha256": "c" * 64},
        )

    # -- create_pr pipeline ---------------------------------------------------

    def test_create_pr_full_pipeline_confirms(self):
        action, approval = self.approve("act-pipe-create", "github.create_pr", CREATE_PARAMETERS)
        transport = FakeCreateTransport()
        result = execute_action_create_pr(
            self.authority,
            self.attempts,
            action,
            approval["event_id"],
            transport,
            title=TITLE,
            body=BODY,
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(1, len(transport.post_calls))
        receipt = self.receipt_for(action, approval)
        self.assertEqual("SUCCESS", receipt["status"])
        opener = ReadBackOpener(
            [
                [
                    {
                        "number": 9,
                        "title": TITLE,
                        "body": BODY,
                        "head": {"ref": "feature/thing", "sha": HEAD},
                        "base": {"ref": "main"},
                    }
                ]
            ]
        )
        verified = verify_create_pr(action, receipt, opener=opener)
        self.assertEqual("CONFIRMED", verified["verification"]["status"])
        with self.assertRaises(ActionAuthorityLedgerError):
            execute_action_create_pr(
                self.authority,
                self.attempts,
                action,
                approval["event_id"],
                transport,
                title=TITLE,
                body=BODY,
            )

    def test_create_pr_verification_mismatches(self):
        action, approval = self.approve("act-pipe-create", "github.create_pr", CREATE_PARAMETERS)
        execute_action_create_pr(
            self.authority,
            self.attempts,
            action,
            approval["event_id"],
            FakeCreateTransport(),
            title=TITLE,
            body=BODY,
        )
        receipt = self.receipt_for(action, approval)

        def verify_with(payload):
            return verify_create_pr(action, receipt, opener=ReadBackOpener([payload]))[
                "verification"
            ]["status"]

        base_item = {
            "number": 9,
            "title": TITLE,
            "body": BODY,
            "head": {"ref": "feature/thing", "sha": HEAD},
            "base": {"ref": "main"},
        }
        self.assertEqual("CONFIRMED", verify_with([base_item]))
        self.assertEqual(
            "MISMATCH",
            verify_with([{**base_item, "head": {"ref": "feature/thing", "sha": "b" * 40}}]),
        )
        self.assertEqual(
            "MISMATCH", verify_with([{**base_item, "title": "A different title"}])
        )
        self.assertEqual("MISMATCH", verify_with([]))
        self.assertEqual(
            "UNKNOWN", verify_create_pr(action, receipt, opener=FailingOpener())["verification"]["status"]
        )

    def test_create_pr_failure_projects_to_failed_receipt(self):
        action, approval = self.approve("act-pipe-create", "github.create_pr", CREATE_PARAMETERS)
        transport = FakeCreateTransport(
            create_result={"http_status": 403, "number": None, "head_sha": None}
        )
        result = execute_action_create_pr(
            self.authority,
            self.attempts,
            action,
            approval["event_id"],
            transport,
            title=TITLE,
            body=BODY,
        )
        self.assertEqual("failure", result["status"])
        self.assertEqual("FAILED", self.receipt_for(action, approval)["status"])

    # -- push pipeline (fake transport) ---------------------------------------

    def test_push_rejection_projects_to_failed_receipt(self):
        parameters = {
            "repository": "owner/repo",
            "branch": "feature/thing",
            "base_branch": "main",
            "head_sha": HEAD,
            "force": False,
        }
        action, approval = self.approve("act-pipe-push", "github.push", parameters)
        transport = FakePushTransport(
            heads=["b" * 40],
            push_result={"pushed": False, "rejected": True, "ambiguous": False},
        )
        result = execute_action_push(
            self.authority, self.attempts, action, approval["event_id"], transport
        )
        self.assertEqual("failure", result["status"])
        self.assertEqual("FAILED", self.receipt_for(action, approval)["status"])

    def test_push_verification_outcomes(self):
        parameters = {
            "repository": "owner/repo",
            "branch": "feature/thing",
            "base_branch": "main",
            "head_sha": HEAD,
            "force": False,
        }
        action, approval = self.approve("act-pipe-push", "github.push", parameters)
        transport = FakePushTransport(heads=["b" * 40, HEAD])
        result = execute_action_push(
            self.authority, self.attempts, action, approval["event_id"], transport
        )
        self.assertEqual("success", result["status"])
        receipt = self.receipt_for(action, approval)
        self.assertEqual("SUCCESS", receipt["status"])

        def ref_payload(sha):
            return {
                "ref": "refs/heads/feature/thing",
                "object": {"sha": sha, "type": "commit"},
            }

        self.assertEqual(
            "CONFIRMED",
            verify_push(action, receipt, opener=ReadBackOpener([ref_payload(HEAD)]))[
                "verification"
            ]["status"],
        )
        self.assertEqual(
            "MISMATCH",
            verify_push(action, receipt, opener=ReadBackOpener([ref_payload("b" * 40)]))[
                "verification"
            ]["status"],
        )
        self.assertEqual(
            "UNKNOWN",
            verify_push(action, receipt, opener=FailingOpener())["verification"]["status"],
        )


class GitPushPipelineTests(unittest.TestCase):
    """The real git CLI transport against local bare repositories."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pipeline-git-push-")
        self.root = pathlib.Path(self.temp.name).resolve()
        self.base = self.root / "remotes"
        (self.base / "owner").mkdir(parents=True)
        self.env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "GIT_CONFIG_NOSYSTEM": "1",
            "HOME": str(self.root),
        }
        self._git(self.root, "init", "--bare", str(self.base / "owner" / "repo.git"))
        self.work = self.root / "work"
        self._git(self.root, "init", str(self.work))
        (self.work / "file.txt").write_text("one\n")
        self._git(self.work, "add", ".")
        self._git(self.work, "commit", "-m", "one")
        self.first = self._git(self.work, "rev-parse", "HEAD")
        (self.work / "file.txt").write_text("two\n")
        self._git(self.work, "add", ".")
        self._git(self.work, "commit", "-m", "two")
        self.second = self._git(self.work, "rev-parse", "HEAD")

        authority_root = self.root / "ledgers"
        authority_root.mkdir()
        authority_root.chmod(0o700)
        self.authority = authority_root / "authority.jsonl"
        self.attempts = authority_root / "attempts.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def _git(self, cwd, *args):
        completed = subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        return completed.stdout.decode().strip()

    def _approve_push(self, action_id, head_sha, force=False):
        parameters = {
            "repository": "owner/repo",
            "branch": "feature/thing",
            "base_branch": "main",
            "head_sha": head_sha,
            "force": force,
        }
        action = freeze_action(action_id, "github.push", parameters)
        approval = record_action_decision(
            self.authority, action, "approve", action_id, action.action_sha256
        )
        return action, approval

    def _remote_head(self):
        return self._git(
            self.root,
            "--git-dir",
            str(self.base / "owner" / "repo.git"),
            "rev-parse",
            "refs/heads/feature/thing",
        )

    def test_real_git_push_end_to_end(self):
        transport = GitCliPushTransport(self.work, remote_base=str(self.base))
        action, approval = self._approve_push("act-git-push-001", self.second)
        result = execute_action_push(
            self.authority, self.attempts, action, approval["event_id"], transport
        )
        self.assertEqual("success", result["status"])
        self.assertEqual(self.second, self._remote_head())

        # A divergent (non-fast-forward) head is refused before consume when
        # force is not bound.
        self._git(self.work, "checkout", "--orphan", "divergent")
        (self.work / "other.txt").write_text("other\n")
        self._git(self.work, "add", ".")
        self._git(self.work, "commit", "-m", "divergent")
        divergent = self._git(self.work, "rev-parse", "HEAD")
        action2, approval2 = self._approve_push("act-git-push-002", divergent)
        with self.assertRaises(ActionPreflightError):
            execute_action_push(
                self.authority, self.attempts, action2, approval2["event_id"], transport
            )
        self.assertEqual(self.second, self._remote_head())

        # The same update succeeds when force is explicitly bound.
        action3, approval3 = self._approve_push("act-git-push-003", divergent, force=True)
        result3 = execute_action_push(
            self.authority, self.attempts, action3, approval3["event_id"], transport
        )
        self.assertEqual("success", result3["status"])
        self.assertEqual(divergent, self._remote_head())


if __name__ == "__main__":
    unittest.main()
