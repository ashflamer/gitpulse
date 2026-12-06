"""Generated-file exclusion, raw-vs-filtered metrics, sample qualification."""

import subprocess

from gitpulse.history import Commit, FileChange, read_history
from gitpulse.ignores import IgnoreSet, default_patterns, load_gitpulseignore
from gitpulse.metrics import analyse, exclusion_stats
from gitpulse.render import render_json, render_text


def _commit(i, files, author="Alice", ts=None):
    return Commit(
        sha=f"sha{i:04d}", author=author, email=f"{author}@x.com".lower(),
        timestamp=ts if ts is not None else 1_704_067_200 + i * 86_400, subject=f"commit {i}",
        files=[FileChange(path=p, insertions=ins, deletions=delt) for p, ins, delt in files],
    )


def test_defaults_ignore_generated_by_basename_and_tree():
    s = IgnoreSet(default_patterns())
    assert s.ignored("web/app.min.js")
    assert s.ignored("package-lock.json")
    assert s.ignored("pkg/geometry/gen/out.dat")
    assert not s.ignored("src/app.py")
    assert not s.ignored("migrations/0001_init.py")


def test_negation_unignores():
    s = IgnoreSet(["*.lock", "!Gemfile.lock"])
    assert s.ignored("poetry.lock")
    assert not s.ignored("Gemfile.lock")


def test_gitpulseignore_file(tmp_path):
    (tmp_path / ".gitpulseignore").write_text("# comment\nassets/raw/**\n")
    assert load_gitpulseignore(tmp_path) == ["assets/raw/**"]


def test_exclusion_stats_counts_distinct_files():
    commits = [
        _commit(1, [("gen/a.json", 100, 100), ("src/app.py", 10, 5)]),
        _commit(2, [("gen/a.json", 50, 50)]),
    ]
    files, churn, top = exclusion_stats(commits, IgnoreSet(["gen/**"]))
    assert files == 1 and churn == 300
    assert top == ["gen/a.json"]


def test_analyse_keeps_raw_and_filtered():
    commits = []
    for i in range(10):
        commits.append(_commit(i, [("gen/g.json", 1000, 1000)], author="GenBot"))
    for i in range(10, 15):
        commits.append(_commit(i, [("src/app.py", 20, 10)], author="Alice"))

    result = analyse(commits, repo="r", branch="main", ignore=IgnoreSet(["gen/**"]))
    assert [h.path for h in result.hotspots] == ["src/app.py"]
    assert any(h.path == "gen/g.json" for h in result.hotspots_raw)
    assert result.generated_excluded_files == 1
    assert result.generated_excluded_churn == 20000
    assert result.bus_factor_raw >= 1


def test_analyse_without_ignore_uses_raw_everywhere():
    commits = [_commit(i, [("gen/g.json", 10, 10)], author="GenBot") for i in range(3)]
    result = analyse(commits, repo="r", branch="main")
    assert result.generated_excluded_files == 0
    assert result.hotspots[0].path == "gen/g.json"


def test_low_sample_label_for_small_history():
    commits = [_commit(i, [("a.py", 5, 5)]) for i in range(10)]
    out = render_text(analyse(commits, repo="r", branch="main"), color=False)
    assert "LOW SAMPLE" in out
    assert "provisional" in out


def test_large_sample_keeps_normal_label():
    commits = []
    for i in range(60):
        author = ["Alice", "Bob", "Carol", "Dan"][i % 4]
        commits.append(_commit(i, [("a.py", 5, 5)], author=author))
    out = render_text(analyse(commits, repo="r", branch="main"), color=False)
    assert "LOW SAMPLE" not in out
    assert "sample: 60 commits by 4 author(s)" in out
    data = render_json(analyse(commits, repo="r", branch="main"))
    assert '"low_sample": false' in data


def test_mailmap_merges_identities(repo, tmp_path):
    # The conftest fixture commits as Alice <alice@example.com> and
    # Bob <bob@example.com>; add a commit under a third identity, then map
    # all of them to one canonical person.
    (tmp_path / ".mailmap").write_text(
        "Canonical Person <canonical@example.com> Alice <alice@example.com>\n"
        "Canonical Person <canonical@example.com> Bob <bob@example.com>\n"
        "Canonical Person <canonical@example.com> Other Name <other@example.com>\n"
    )
    env = {"GIT_AUTHOR_NAME": "Other Name", "GIT_AUTHOR_EMAIL": "other@example.com",
           "GIT_COMMITTER_NAME": "Other Name", "GIT_COMMITTER_EMAIL": "other@example.com",
           "GIT_AUTHOR_DATE": "2024-07-01T10:00:00", "GIT_COMMITTER_DATE": "2024-07-01T10:00:00",
           "PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    (tmp_path / "extra.py").write_text("z = 3\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "extra.py"],
                   check=True, capture_output=True, env=env)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "other identity"],
                   check=True, capture_output=True, env=env)

    mapped = read_history(tmp_path, use_mailmap=True)
    unmapped = read_history(tmp_path, use_mailmap=False)
    assert len({c.author for c in mapped}) == 1
    assert len({c.author for c in unmapped}) == 3
