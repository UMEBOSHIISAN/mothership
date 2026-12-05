"""Bounded, single-attempt git transport for the ``github.push`` profile.

The transport runs the system ``git`` binary without a shell inside one
explicit workdir.  It never reads ambient git configuration from the
environment beyond a minimal allowlist, never prompts, and never returns
git's stderr text: callers receive only closed fact mappings, mirroring the
REST transport's rule that transport detail does not cross the API.
"""

from __future__ import annotations

import base64
import os
import pathlib
import re
import subprocess
from typing import Any, Protocol

from .transport import ActionExecutionError, ActionPreflightError


_REPO_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_SHA_PATTERN = re.compile(r"[0-9a-f]{40}\Z")
_BRANCH_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*\Z")
_DEFAULT_REMOTE_BASE = "https://github.com"
_DEFINITIVE_REJECTIONS = ("non-fast-forward", "[rejected]", "does not match any")


class GitPushTransport(Protocol):
    """The minimal transport surface used by the bounded push executor."""

    def remote_branch_head(self, repository: str, branch: str) -> dict[str, Any]:
        """Return {"branch_head_sha": sha-or-None} observed on the remote."""

    def is_ancestor(self, ancestor_sha: str, descendant_sha: str) -> bool | None:
        """Return ancestry in the local workdir, or None when undecidable."""

    def push(
        self, repository: str, *, head_sha: str, branch: str, force: bool
    ) -> dict[str, Any]:
        """Perform the one allowed push and return bounded mutation facts."""


def _validate_repository(repository: object) -> str:
    if type(repository) is not str or not _REPO_PATTERN.fullmatch(repository):
        raise ActionExecutionError("repository is invalid")
    return repository


def _validate_branch(branch: object) -> str:
    if (
        type(branch) is not str
        or not 1 <= len(branch) <= 128
        or not _BRANCH_PATTERN.fullmatch(branch)
        or ".." in branch
        or "//" in branch
        or branch.endswith(("/", "."))
        or any(part.endswith(".lock") for part in branch.split("/"))
    ):
        raise ActionExecutionError("branch is invalid")
    return branch


def _validate_sha(value: object, name: str) -> str:
    if type(value) is not str or not _SHA_PATTERN.fullmatch(value):
        raise ActionExecutionError(f"{name} is invalid")
    return value


class GitCliPushTransport:
    """Git CLI transport pinned to one workdir and one remote base.

    ``remote_base`` defaults to ``https://github.com`` so the remote for
    ``owner/repo`` is ``https://github.com/owner/repo.git``.  An explicit
    token, when supplied, is passed to git through the environment as an
    ``http.https://github.com/.extraheader`` config entry; it never appears
    in argv or in the remote URL.
    """

    def __init__(
        self,
        workdir: pathlib.Path,
        token: str | None = None,
        remote_base: str = _DEFAULT_REMOTE_BASE,
        timeout: float = 60.0,
    ) -> None:
        if not isinstance(workdir, pathlib.Path) or not workdir.is_dir():
            raise ActionExecutionError("workdir must be an existing directory")
        if token is not None and (
            type(token) is not str or not token or token != token.strip()
        ):
            raise ActionExecutionError("explicit GitHub token is invalid")
        if type(remote_base) is not str or not remote_base or remote_base.endswith("/"):
            raise ActionExecutionError("remote_base is invalid")
        if type(timeout) not in {int, float} or isinstance(timeout, bool) or timeout <= 0:
            raise ActionExecutionError("timeout is invalid")
        self._workdir = workdir
        self._token = token
        self._remote_base = remote_base
        self._timeout = timeout

    def _remote_url(self, repository: str) -> str:
        return f"{self._remote_base}/{repository}.git"

    def _environment(self) -> dict[str, str]:
        environment = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/nonexistent"),
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        if self._token is not None and self._remote_base == _DEFAULT_REMOTE_BASE:
            basic = base64.b64encode(
                f"x-access-token:{self._token}".encode("utf-8")
            ).decode("ascii")
            environment["GIT_CONFIG_COUNT"] = "1"
            environment["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
            environment["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {basic}"
        return environment

    def _run(self, arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            ["git", *arguments],
            cwd=self._workdir,
            env=self._environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=self._timeout,
            check=False,
        )

    def remote_branch_head(self, repository: str, branch: str) -> dict[str, Any]:
        repository = _validate_repository(repository)
        branch = _validate_branch(branch)
        ref = f"refs/heads/{branch}"
        try:
            completed = self._run(["ls-remote", self._remote_url(repository), ref])
        except (OSError, subprocess.TimeoutExpired):
            raise ActionPreflightError(reason_code="network_error") from None
        if completed.returncode != 0:
            raise ActionPreflightError(reason_code="network_error")
        text = completed.stdout.decode("utf-8", "replace").strip()
        if not text:
            return {"branch_head_sha": None}
        parts = text.splitlines()[0].split("\t")
        if len(parts) != 2 or parts[1] != ref or not _SHA_PATTERN.fullmatch(parts[0]):
            raise ActionPreflightError(reason_code="response_invalid")
        return {"branch_head_sha": parts[0]}

    def is_ancestor(self, ancestor_sha: str, descendant_sha: str) -> bool | None:
        ancestor_sha = _validate_sha(ancestor_sha, "ancestor_sha")
        descendant_sha = _validate_sha(descendant_sha, "descendant_sha")
        try:
            completed = self._run(
                ["merge-base", "--is-ancestor", ancestor_sha, descendant_sha]
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if completed.returncode == 0:
            return True
        if completed.returncode == 1:
            return False
        return None

    def push(
        self, repository: str, *, head_sha: str, branch: str, force: bool
    ) -> dict[str, Any]:
        repository = _validate_repository(repository)
        head_sha = _validate_sha(head_sha, "head_sha")
        branch = _validate_branch(branch)
        if type(force) is not bool:
            raise ActionExecutionError("force is invalid")
        arguments = ["push"]
        if force:
            arguments.append("--force")
        arguments += [self._remote_url(repository), f"{head_sha}:refs/heads/{branch}"]
        try:
            completed = self._run(arguments)
        except (OSError, subprocess.TimeoutExpired):
            return {"pushed": False, "rejected": False, "ambiguous": True}
        if completed.returncode == 0:
            return {"pushed": True, "rejected": False, "ambiguous": False}
        stderr = completed.stderr.decode("utf-8", "replace")
        if any(marker in stderr for marker in _DEFINITIVE_REJECTIONS):
            return {"pushed": False, "rejected": True, "ambiguous": False}
        return {"pushed": False, "rejected": False, "ambiguous": True}


__all__ = [
    "GitCliPushTransport",
    "GitPushTransport",
]
