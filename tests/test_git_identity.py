"""Ubuntu 26.04 runners have no default git identity: a `pull --rebase` that has to replay a local commit failed
with "empty ident name", the publish record was never pushed, and every tick re-published the same Short
(s_2026w49_13 went out 25 times on Dec 3)."""
import subprocess
from pathlib import Path

import pytest

from fbc.store import ContentRepo


@pytest.fixture
def no_identity(monkeypatch, tmp_path):
    for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(k, raising=False)
    empty = tmp_path / "gitconfig"; empty.write_text("[user]\n\tuseConfigOnly = true\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def run(*a, cwd=None):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin", "HOME": str(cwd or "/tmp")})


def test_commit_and_push_survives_a_rebase_replay_without_any_git_identity(no_identity, tmp_path):
    remote = tmp_path / "remote.git"; run("init", "-q", "--bare", "-b", "main", str(remote))
    seed = tmp_path / "seed"; run("clone", "-q", str(remote), str(seed))
    (seed / "a.txt").write_text("1"); run("add", "-A", cwd=seed); run("commit", "-qm", "seed", cwd=seed)
    run("push", "-q", "origin", "HEAD:main", cwd=seed)
    mine = tmp_path / "mine"; run("clone", "-q", str(remote), str(mine))
    (seed / "other.txt").write_text("x"); run("add", "-A", cwd=seed); run("commit", "-qm", "other job", cwd=seed)
    run("push", "-q", "origin", "HEAD:main", cwd=seed)          # another job pushes meanwhile
    (mine / "b.txt").write_text("2")
    ContentRepo(mine, "o/r").commit_and_push("publish: x")       # must rebase (replay) and push
    log = subprocess.run(["git", "-C", str(remote), "log", "--format=%s", "main"], capture_output=True,
                         text=True).stdout.split("\n")
    assert log[0] == "publish: x" and "other job" in log
