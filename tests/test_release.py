"""
The release pipeline: raising VERSION in central/config.py releases, nothing else does.
These run the workflow's own "Decide" step and the notes generator, not copies of them.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release  # noqa: E402

WF = yaml.safe_load((ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8"))
ON = WF.get("on", WF.get(True))  # PyYAML reads the key `on` as True


def test_changelog_has_current_version():
    """The release fails without notes, so the local tests fail first."""
    sub, body = release.entry(release.version())
    assert body and "\u2014" not in body + sub


def test_version_bump_triggers_the_workflow():
    assert "central/config.py" in ON["push"]["paths"]
    assert "CHANGELOG.md" in ON["push"]["paths"]
    assert ".github/workflows/build.yml" in ON["push"]["paths"]       # a fixed workflow runs again
    assert "tags" not in ON["push"], "a version bump releases; tags are made by the workflow"
    assert WF["jobs"]["release"]["needs"] == ["version", "windows", "linux"]


def test_release_files_are_the_built_files():
    built = {f"T9-{job}-{m['arch']}" + (".exe" if job == "windows" else "")
             for job in ("windows", "linux") for m in WF["jobs"][job]["strategy"]["matrix"]["include"]}
    assert {f for f, _ in release.TARGETS} == built


def test_notes_and_title():
    ver = release.version()
    notes = release.notes(ver, "me/t9")
    for f, _ in release.TARGETS:
        assert f"https://github.com/me/t9/releases/download/v{ver}/{f}" in notes
    assert f"releases/download/v{ver}/{release.PREVIEW}" in notes
    assert release.entry(ver)[1] in notes
    assert "\u2014" not in notes
    assert release.title(ver).startswith(f"T9 Backup v{ver}")


def test_missing_entry_is_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "CHANGELOG", tmp_path / "CHANGELOG.md")
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## 9.9.8\n\n- old\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="no entry for 9.9.9"):
        release.entry("9.9.9")
    assert release.entry("9.9.8") == ("", "- old")


def _decide(tmp_path, event, branch, tags):
    """Runs the workflow's Decide step against a real origin that has `tags`."""
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(".venv", "dist", "build", "__pycache__", ".git"))
    subprocess.run(git + ["init", "-q"], cwd=work, check=True)
    subprocess.run(git + ["add", "-A"], cwd=work, check=True)
    subprocess.run(git + ["commit", "-qm", "x"], cwd=work, check=True)
    subprocess.run(git + ["remote", "add", "origin", str(origin)], cwd=work, check=True)
    for t in tags:
        subprocess.run(git + ["tag", t], cwd=work, check=True)
    subprocess.run(git + ["push", "-q", "origin", "HEAD:refs/heads/main", "--tags"], cwd=work, check=True)
    out = tmp_path / "out.txt"
    step = next(s for s in WF["jobs"]["version"]["steps"] if s.get("id") == "v")
    env = dict(os.environ, EVENT=event, ON_DEFAULT=str(branch == "main").lower(),
               GITHUB_OUTPUT=str(out), GITHUB_STEP_SUMMARY=str(tmp_path / "summary"))
    subprocess.run(["bash", "-e", "-c", step["run"]], cwd=work, env=env, check=True)
    return dict(line.split("=", 1) for line in out.read_text().split())


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("git"), reason="the step runs on Linux")
@pytest.mark.parametrize("event, branch, released, want", [
    ("push", "main", False, ("true", "true")),              # new version on main -> release
    ("push", "main", True, ("false", "false")),             # already released -> nothing
    ("push", "feature", False, ("false", "false")),         # other branch -> nothing
    ("workflow_dispatch", "main", False, ("true", "true")),   # manual run, unreleased -> release (retry)
    ("workflow_dispatch", "main", True, ("false", "true")),   # manual run, released -> build only
    ("workflow_dispatch", "feature", False, ("false", "true")),
])
def test_decide(tmp_path, event, branch, released, want):
    ver = release.version()
    tags = [f"v{ver}"] if released else ["v0.0.1"]
    got = _decide(tmp_path, event, branch, tags)
    assert got["version"] == ver
    assert (got["release"], got["build"]) == want
    assert re.fullmatch(r"\d+\.\d+\.\d+", ver)
