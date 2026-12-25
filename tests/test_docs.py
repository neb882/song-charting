"""What a visitor and the player read first: README.md, docs/CHANGES.md, the guide's source, and the one sentence that
says what the diagnostics zip holds. Whether the README's commands run is not checked here."""
import re
from pathlib import Path

from songcharter import cli, diagnostics

ROOT = Path(__file__).resolve().parents[1]
RELEASES = "https://github.com/neb882/song-charting/releases"
GUIDE = "docs/guide/windows-wsl.md"


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_the_readme_leads_to_the_releases_and_speaks_no_builders_words():
    """The releases page is linked, never /releases/latest (every release is a pre-release, so there is no "latest"),
    nothing in it is a value to fill in, no version or work order is named, and every file it names is there."""
    text = read("README.md")
    assert f"]({RELEASES})" in text and "releases/latest" not in text and "{{" not in text
    assert "pre-release" in text and "Windows" in text and "Linux" in text
    assert re.findall(r"\bv\d+(?:\.\d+)*\b|\bM\d+(?:-\d+)?\b|\bmilestone\b", text) == []
    named = set(re.findall(r"`((?:docs|packaging|songcharter|eval|tools)/[\w./-]+)`", text))
    assert len(named) >= 6 and all((ROOT / n).exists() for n in named), named
    for command in re.findall(r"^(?:\(cd (\S+)|bash (\S+))", text, re.M):
        assert (ROOT / "".join(command)).exists(), command


def test_the_diagnostics_sentence_is_the_same_wherever_it_is_said(capsys, tmp_path, monkeypatch):
    """The page's footer, the guide, the README and `songcharter diagnostics` say the same of the zip, the names of the
    songs he charted among it: he decides from this sentence whether to send the file."""
    assert "the names of the songs you charted" in diagnostics.HOLDS
    for name in ("songcharter/ui/static/index.html", GUIDE, "README.md"):
        text = " ".join(read(name).split())
        assert text.count(diagnostics.HOLDS) == 1 == text.count("This file holds"), name
    monkeypatch.setattr(diagnostics, "bundle", lambda home, out: out)
    assert cli.main(["diagnostics", "--out", str(tmp_path / "x.zip")]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == diagnostics.HOLDS


def test_the_guides_source_says_it_is_a_template():
    """Its install line has values to fill in: who opens it on GitHub is sent to the releases page on the first line,
    which build.sh leaves out of the release's guide (tests/test_install.py)."""
    first, second = read(GUIDE).split("\n")[:2]
    assert first.startswith("> **This is a template.**") and f"]({RELEASES})" in first and second == ""


def test_changes_md_is_written_as_it_says():
    """docs/CHANGES.md: "Next" (or nothing) and then the versions, newest first, three to six lines each, a line one
    plain sentence or two. The page shows a line as it is: no markdown, no file names, no commands."""
    head, *entries = read("docs/CHANGES.md").split("\n## ")
    assert "# What changed" in head and "Next" in head
    names = [e.split("\n", 1)[0] for e in entries]
    versions = [tuple(int(x) for x in n.split(".")) for n in names if n != "Next"]
    assert "Next" not in names[1:] and versions == sorted(versions, reverse=True) and len(set(versions)) >= 3
    for name, entry in zip(names, entries):
        lines = [x for x in entry.split("\n")[1:] if x]
        assert 3 <= len(lines) <= 6, name
        for line in lines:
            assert re.fullmatch(r"- [A-Z\"].{10,150}[.]", line), line
            assert not re.search(r"[`*_<>\[\]{}|]|https?:|curl|wget|\.py\b|\.sh\b", line), line


def test_the_two_engines_are_said_alike():
    """The page, README.md and the guide say the same of the two engines, by the page's names, what the fair
    test measured and no more, with what the new one costs a player who shares charts, once in the guide (breaks: a name
    changed in one place; the drawback left out; closer timing promised)."""
    from songcharter.ui import remembered
    page, readme, guide = (" ".join(read(n).split()) for n in ("songcharter/ui/static/index.html", "README.md", GUIDE))
    for text in (page, readme, guide):
        assert "of the notes a person would chart, above all in fast guitar parts. Its guitar moves along the neck more " \
               "like a person's chart, and its bass has fewer extra notes. It can leave a gap in a song, though" in text
        assert "timing" not in text[text.index("a person would chart"):][:400]   # level at equal counts, in the fair test
        assert "drums are the same" not in text   # they go on the beats of the engine that charts the rest
    for name in remembered.NAMES.values():
        assert f"> {name}</label>" in page and f'"{name}"' in readme and f'"{name}"' in guide, name
    assert guide.count("is for non-commercial use only, so it may not be sold") == 1 and "about 1 GB" in guide
    assert "[Built with Autochart](https://github.com/dvar0/autochart)" in guide
