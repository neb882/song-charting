"""Tests of the CI tools in packaging/ci: the two hook runners, the helpers, and what a docs-only push leaves out. They
live here, not in tests/, because they test CI itself; CI runs them before the suite (`python -m pytest
packaging/ci/test_ci.py`) and on Windows, with Windows' own pwsh.

Each test runs the scripts beside this file as programs, in throwaway folders: the bash runner's tests skip on Windows,
and the pwsh runner's tests skip where no pwsh is found ($PWSH, or pwsh on PATH). Only synthetic bytes are used: a
silent WAV from the `wave` module and audio headers written by hand.
"""
from __future__ import annotations

import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import wave
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scope as S  # noqa: E402  beside this file

PWSH = os.environ.get("PWSH") or shutil.which("pwsh")
BASH = None if sys.platform == "win32" else shutil.which("bash")
need_bash = pytest.mark.skipif(BASH is None, reason="the bash runner's tests run on Linux")
need_pwsh = pytest.mark.skipif(PWSH is None, reason="no pwsh ($PWSH, or pwsh on PATH)")


def run(args, **kw) -> tuple[int, str]:
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120, **kw)
    return p.returncode, p.stdout + p.stderr


# ------------------------------------------------------------------------------------------------ the hook runners

def repo(tmp_path: Path, platform: str, entries: dict[str, str | None] | None) -> Path:
    """A repository with packaging/ci/<runner>, and <platform>.d holding README.txt and `entries` (name: a file's
    text, or None for a folder). entries None: no hook folder at all. Returns the runner's path."""
    ci = tmp_path / "repo" / "packaging" / "ci"
    ci.mkdir(parents=True)
    script = ci / ("run-hooks.sh" if platform == "linux" else "run-hooks.ps1")
    shutil.copy(HERE / script.name, script)
    if entries is not None:
        hooks = ci / f"{platform}.d"
        hooks.mkdir()
        (hooks / "README.txt").write_text("the contract\n", encoding="utf-8")
        for name, text in entries.items():
            if text is None:
                (hooks / name).mkdir()
            else:
                (hooks / name).write_text(text, encoding="utf-8")
    return script


def ci_env(tmp_path: Path) -> dict[str, str]:
    clip = tmp_path / "clip.wav"     # given and present, so the bash runner does not make one (no numpy needed)
    clip.write_bytes(b"")
    return {**os.environ, "CI_PY": sys.executable, "CI_TMP": str(tmp_path / "ci-tmp"),
            "CI_ART": str(tmp_path / "ci-art"), "CI_CLIP": str(clip)}


def run_sh(tmp_path, entries):   # stdin holds a line, which no hook may read
    return run([BASH, repo(tmp_path, "linux", entries), "linux"], env=ci_env(tmp_path), input="FROM-STDIN\n")


def run_ps(tmp_path, entries):
    return run([PWSH, "-NoProfile", "-NonInteractive", "-File", repo(tmp_path, "windows", entries), "windows"],
               env=ci_env(tmp_path), input="FROM-STDIN\n")


@need_bash
def test_sh_a_folder_with_only_its_readme_passes(tmp_path):
    code, out = run_sh(tmp_path, {})
    assert code == 0 and "no Linux hooks" in out, out


@need_bash
def test_sh_a_missing_hook_folder_fails(tmp_path):
    code, out = run_sh(tmp_path, None)
    assert code == 2 and "no hook folder" in out, out


@need_bash
@pytest.mark.parametrize("stray", ["30-install.bash", "50-e2e", "10-x.ps1", "sub", ".hidden.sh", "notes.md"])
def test_sh_anything_but_hooks_and_the_readme_fails_before_any_hook_runs(tmp_path, stray):
    code, out = run_sh(tmp_path, {"10-ok.sh": "echo HOOK-RAN", stray: None if stray == "sub" else "echo x"})
    assert code == 2 and f"not a hook: linux.d/{stray}" in out and "HOOK-RAN" not in out, out


@need_bash
def test_sh_hooks_run_in_bytewise_order_and_the_first_failure_stops_the_run(tmp_path):
    code, out = run_sh(tmp_path, {"9-b.sh": "echo HOOK-B; exit 7", "10-a.sh": "echo HOOK-A", "B.sh": "echo HOOK-C"})
    assert code == 7 and out.index("HOOK-A") < out.index("HOOK-B") and "HOOK-C" not in out, out
    assert "linux.d/9-b.sh FAILED (exit 7)" in out


@need_bash
@pytest.mark.parametrize("body", ["false; echo AFTER", 'echo "$NOT_SET_ANYWHERE"; echo AFTER',
                                  "false | true; echo AFTER", "read -r line; echo AFTER $line"])
def test_sh_a_hook_runs_with_errexit_nounset_pipefail_and_no_stdin(tmp_path, body):
    code, out = run_sh(tmp_path, {"10-strict.sh": body})
    assert code != 0 and "AFTER" not in out, out


@need_pwsh
def test_ps_a_folder_with_only_its_readme_passes(tmp_path):
    code, out = run_ps(tmp_path, {})
    assert code == 0 and "no Windows hooks" in out, out


@need_pwsh
def test_ps_a_missing_hook_folder_fails(tmp_path):
    code, out = run_ps(tmp_path, None)
    assert code == 2 and "no hook folder" in out, out


@need_pwsh
@pytest.mark.parametrize("stray", ["30-shortcut.psm1", "50-e2e", "10-x.sh", "sub", ".hidden.ps1", "x.ps1xml"])
def test_ps_anything_but_hooks_and_the_readme_fails_before_any_hook_runs(tmp_path, stray):
    code, out = run_ps(tmp_path, {"10-ok.ps1": "'HOOK-RAN'", stray: None if stray == "sub" else "'x'"})
    assert code == 2 and f"not a hook: windows.d/{stray}" in out and "HOOK-RAN" not in out, out


@need_pwsh
def test_ps_hooks_run_in_ordinal_order_and_the_first_failure_stops_the_run(tmp_path):
    code, out = run_ps(tmp_path, {"9-b.ps1": "'HOOK-B'; exit 7", "10-a.ps1": "'HOOK-A'", "B.ps1": "'HOOK-C'"})
    assert code == 7 and out.index("HOOK-A") < out.index("HOOK-B") and "HOOK-C" not in out, out
    assert "windows.d/9-b.ps1 FAILED (exit 7)" in out


NATIVE_FAILS = "& $env:CI_PY -c 'import sys; sys.exit(3)'"
NATIVE_PASSES = "& $env:CI_PY -c 'pass'"


@need_pwsh
@pytest.mark.parametrize("body", ["Write-Error 'boom'", NATIVE_FAILS, "$x = $notSetAnywhere", "throw 'thrown'",
                                  "[int]::Parse('x')", "Get-Item -LiteralPath ./no/such/file"])
def test_ps_a_hook_stops_at_an_error_a_failing_native_command_or_an_unset_variable(tmp_path, body):
    code, out = run_ps(tmp_path, {"10-strict.ps1": f"{body}\n'AFTER'\n"})
    assert code != 0 and "AFTER" not in out, out


@need_pwsh
def test_ps_a_tolerated_native_failure_passes_once_reset(tmp_path):
    body = ("$PSNativeCommandUseErrorActionPreference = $false\n" + NATIVE_FAILS +
            "\nif ($LASTEXITCODE -ne 3) { throw 'no exit 3' }\n$global:LASTEXITCODE = 0\n'TOLERATED'\n")
    code, out = run_ps(tmp_path, {"10-tolerant.ps1": body})
    assert code == 0 and "TOLERATED" in out, out


@need_pwsh
def test_ps_warnings_reach_the_log_as_text_not_clixml(tmp_path):
    """F4: a child pwsh started with -EncodedCommand writes its streams as CLIXML on a piped stderr, unless it has
    -OutputFormat Text. Here stdout and stderr are pipes, as in CI."""
    code, out = run_ps(tmp_path, {"10-warn.ps1": "Write-Warning 'careful now'\n'done'\n"})
    assert code == 0 and "WARNING: careful now" in out and "CLIXML" not in out, out


@need_pwsh
def test_ps_a_sub_script_that_fails_last_fails_the_hook(tmp_path):
    """F5, the runner's part: a hook fails when its last $LASTEXITCODE is not 0, as after `& other.ps1` exiting 1."""
    sub = tmp_path / "sub.ps1"
    sub.write_text("exit 1\n", encoding="utf-8")
    code, out = run_ps(tmp_path, {"10-sub.ps1": f"& '{sub}'\n"})
    assert code == 1 and "10-sub.ps1 FAILED (exit 1)" in out, out


@need_pwsh
@pytest.mark.parametrize("call", ["& '{sub}'\nif ($LASTEXITCODE) {{ exit $LASTEXITCODE }}",
                                  "& (Get-Process -Id $PID).Path -NoProfile -File '{sub}'",
                                  "$p = Start-Process -FilePath (Get-Process -Id $PID).Path -ArgumentList "
                                  "'-NoProfile', '-File', '\"{sub}\"' -Wait -PassThru -NoNewWindow\n"
                                  "if ($p.ExitCode) {{ exit $p.ExitCode }}"])
def test_ps_the_readme_s_ways_to_check_a_sub_script_catch_its_failure(tmp_path, call):
    """F5: a sub-script's `exit 1` is lost when a native command succeeds after it, unless the hook checks it as
    windows.d/README.txt says. Each way it gives must fail the hook here."""
    sub = tmp_path / "sub.ps1"
    sub.write_text("exit 1\n", encoding="utf-8")
    code, out = run_ps(tmp_path, {"10-sub.ps1": call.format(sub=sub) + "\n" + NATIVE_PASSES + "\n'AFTER'\n"})
    assert code == 1 and "AFTER" not in out, out


def test_the_windows_readme_says_what_a_hook_must_check_itself():
    """F5: the two failures the runner cannot see are written down for the hooks' authors."""
    text = (HERE / "windows.d" / "README.txt").read_text(encoding="utf-8")
    for needle in ("& other.ps1", "if ($LASTEXITCODE) { exit $LASTEXITCODE }", "pwsh -NoProfile -File other.ps1",
                   "Start-Process -Wait -PassThru", ".ExitCode"):
        assert needle in text, needle


# ------------------------------------------------------------------------------------------------ check_no_audio.py

def wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\x00" * 4 * 4410)
    return buf.getvalue()


HEADERS = {   # renamed audio of each kind: the first bytes only, which is all the check reads
    "wav": wav_bytes(), "aiff": b"FORM\x00\x00\x10\x00AIFFCOMM" + bytes(64), "aifc": b"FORM\x00\x00\x10\x00AIFCFVER",
    "m4a": b"\x00\x00\x00\x20ftypM4A \x00\x00\x02\x00" + bytes(64), "webm": b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81",
    "ogg": b"OggS\x00\x02" + bytes(64), "flac": b"fLaC\x00\x00\x00\x22", "id3": b"ID3\x04\x00\x00",
    "mp3": b"\xff\xfb\x90\xc4" + bytes(64)}
PNG = b"\x89PNG\r\n\x1a\n" + bytes(64)


def check_no_audio(*paths):
    return run([sys.executable, HERE / "check_no_audio.py", *paths])


def zip_of(files: dict[str, bytes], method=zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", method) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def tar_of(files: dict[str, bytes], mode="w") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_a_folder_of_json_png_and_text_passes(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "report.json").write_text(json.dumps({"gate": {"ok": True}}), encoding="utf-8")
    (tmp_path / "sub" / "overview.png").write_bytes(PNG)
    (tmp_path / "log.txt").write_text("a log, UTF-8: Jörg\n", encoding="utf-8")
    (tmp_path / "empty").write_bytes(b"")
    code, out = check_no_audio(tmp_path)
    assert code == 0 and "4 files" in out, out


@pytest.mark.parametrize("name", ["song.ogg", "SONG.WAV", "a/b/deep.flac", "x.opus"])
def test_an_audio_extension_fails(tmp_path, name):
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_bytes(b"not even audio")
    code, out = check_no_audio(tmp_path)
    assert code == 1 and "an audio extension" in out, out


@pytest.mark.parametrize("kind", sorted(HEADERS))
def test_renamed_audio_fails_by_its_first_bytes(tmp_path, kind):
    (tmp_path / "report.json").write_bytes(HEADERS[kind])
    code, out = check_no_audio(tmp_path)
    assert code == 1 and "report.json: starts with" in out, out


ARCHIVES = {   # name: (bytes, the member the check must name)
    "bundle.zip": (zip_of({"Clip/report.json": b"{}", "Clip/song.wav": b"x"}), "bundle.zip!Clip/song.wav"),
    "stored.zip": (zip_of({"a.png": PNG, "notes.txt": HEADERS["wav"]}, zipfile.ZIP_STORED), "stored.zip!notes.txt"),
    "dist.tar": (tar_of({"sc-0.1/x.json": HEADERS["m4a"]}), "dist.tar!sc-0.1/x.json"),
    "dist.tar.gz": (tar_of({"sc-0.1/a.json": b"{}", "sc-0.1/clip.bin": HEADERS["wav"]}, "w:gz"),
                    "dist.tar.gz!sc-0.1/clip.bin"),
    "dist.tar.xz": (tar_of({"sc-0.1/t.ogg": b"x"}, "w:xz"), "dist.tar.xz!sc-0.1/t.ogg"),
    "dist.tar.bz2": (tar_of({"sc-0.1/t": HEADERS["flac"]}, "w:bz2"), "dist.tar.bz2!sc-0.1/t"),
    "renamed.dat": (zip_of({"take.mp3": b"x"}), "renamed.dat!take.mp3"),
    "clip.wav.gz": (gzip.compress(HEADERS["wav"], mtime=0), "clip.wav.gz!clip.wav"),
    "blob.gz": (gzip.compress(HEADERS["webm"], mtime=0), "blob.gz!blob"),
    "nested.zip": (zip_of({"inner.tar.gz": tar_of({"d/deep.zip": zip_of({"x.json": HEADERS["aiff"]})}, "w:gz")}),
                   "nested.zip!inner.tar.gz!d/deep.zip!x.json"),
}


@pytest.mark.parametrize("given", ["folder", "file"])
@pytest.mark.parametrize("name", sorted(ARCHIVES))
def test_audio_inside_an_archive_fails_given_its_folder_or_the_archive(tmp_path, name, given):
    data, member = ARCHIVES[name]
    (tmp_path / name).write_bytes(data)
    code, out = check_no_audio(tmp_path if given == "folder" else tmp_path / name)
    assert code == 1 and member in out, out


@pytest.mark.parametrize("given", ["folder", "file"])
def test_clean_archives_pass(tmp_path, given):
    files = {"Clip/report.json": b"{}", "Clip/overview.png": PNG, "Clip/notes.chart": b"[Song]\n"}
    (tmp_path / "d.zip").write_bytes(zip_of({**files, "inner.tar.gz": tar_of(files, "w:gz")}))
    (tmp_path / "r.tar.xz").write_bytes(tar_of(files, "w:xz"))
    code, out = check_no_audio(*([tmp_path] if given == "folder" else [tmp_path / "d.zip", tmp_path / "r.tar.xz"]))
    assert code == 0 and "2 files and 10 archive members" in out, out


def test_an_archive_nested_too_deep_or_unreadable_fails(tmp_path):
    data = zip_of({"x.json": b"{}"})
    for level in range(5):
        data = zip_of({f"level{level}.zip": data})
    (tmp_path / "deep.zip").write_bytes(data)
    (tmp_path / "broken.zip").write_bytes(b"PK\x03\x04" + b"not a zip" * 20)
    code, out = check_no_audio(tmp_path)
    assert code == 1 and "nested deeper than 4 levels" in out and "broken.zip: a zip archive that cannot be read" in out


def test_a_wma_fails_by_its_extension(tmp_path):
    """WMA (ASF) has no MAGIC entry, so its extension is all that catches it."""
    (tmp_path / "take.wma").write_bytes(b"\x30\x26\xb2\x75\x8e\x66\xcf\x11\xa6\xd9\x00\xaa\x00\x62\xce\x6c" + bytes(64))
    code, out = check_no_audio(tmp_path)
    assert code == 1 and "take.wma: an audio extension (.wma)" in out, out


def test_audio_in_a_symlinked_folder_fails(tmp_path):
    """actions/upload-artifact follows symlinks, so a linked folder's audio would be uploaded."""
    (tmp_path / "elsewhere" / "Clip").mkdir(parents=True)
    (tmp_path / "elsewhere" / "Clip" / "song.ogg").write_bytes(HEADERS["ogg"])
    (tmp_path / "art").mkdir()
    (tmp_path / "art" / "report.json").write_text("{}", encoding="utf-8")
    try:
        os.symlink(tmp_path / "elsewhere" / "Clip", tmp_path / "art" / "Clip", target_is_directory=True)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"no symlinks here ({e})")
    code, out = check_no_audio(tmp_path / "art")
    assert code == 1 and f"{tmp_path / 'art' / 'Clip' / 'song.ogg'}: an audio extension" in out, out


def test_a_path_that_does_not_exist_is_bad_input(tmp_path):
    code, out = check_no_audio(tmp_path / "nowhere")
    assert code == 2 and "no such file or folder" in out, out


# ------------------------------------------------------------------------------------------------ check_gate.py

def song_folder(path: Path, ok=True) -> Path:
    path.mkdir(parents=True)
    for name in ("notes.chart", "song.ini", "song.ogg"):
        (path / name).write_bytes(b"")
    report = {"gate": {"ok": ok, "errors": 0 if ok else 1, "scan_chart": {"ran": True, "version": "8.0.1",
                                                                          "playable": True, "chart_issues": 0},
                       "issues": [] if ok else [{"kind": "syncLag", "message": "40 ms late", "error": True}]},
              "tracks": {"guitar": {"expert": {"onsets": 23}}, "bass": {"expert": {"onsets": 120}},
                         "drums": {"expert": {"onsets": 119}}}}
    (path / "report.json").write_text(json.dumps(report), encoding="utf-8")
    return path


def check_gate(folder, *answer):
    return run([sys.executable, HERE / "check_gate.py", folder, *answer])


def test_a_folder_that_passed_its_gate_passes(tmp_path):
    code, out = check_gate(song_folder(tmp_path / "Clip"))
    assert code == 0 and "Expert onsets guitar 23, bass 120, drums 119" in out, out


def test_a_failed_rebuild_beside_an_earlier_good_build_fails(tmp_path):
    """F3: the gate failed the latest build, so it went to Clip.failed, and Clip still holds the earlier, passing
    build."""
    song_folder(tmp_path / "Clip")
    song_folder(tmp_path / "Clip.failed", ok=False)
    code, out = check_gate(tmp_path / "Clip")
    assert code == 1 and "Clip.failed: the gate failed it" in out and "syncLag: 40 ms late" in out, out


def test_a_build_that_only_went_to_failed_fails_and_says_why(tmp_path):
    song_folder(tmp_path / "Clip.failed", ok=False)
    code, out = check_gate(tmp_path / "Clip")
    assert code == 1 and "syncLag: 40 ms late" in out, out


def test_no_folder_at_all_fails(tmp_path):
    code, out = check_gate(tmp_path / "Clip")
    assert code == 1 and "no song folder" in out, out


def no_scan(report):        # what assemble's gate records when scan-chart cannot run; it does not fail that build
    report["gate"]["scan_chart"] = {"ran": False, "reason": "node is not on PATH"}


def no_guitar(report):      # an empty Expert guitar, which assemble's gate also lets through
    report["tracks"]["guitar"]["expert"]["onsets"] = 0


def unplayable(report):
    report["gate"]["scan_chart"]["playable"] = False


def chart_issues(report):
    report["gate"]["scan_chart"]["chart_issues"] = 3


GATE_FAILURES = {   # name: (an edit to report.json, a file to delete, the one failure check_gate must list)
    "NoScan": (no_scan, None, "scan-chart did not run (node is not on PATH)"),
    "NoGuitar": (no_guitar, None, "guitar: no Expert onsets (0)"),
    "NoAudio": (None, "song.ogg", "no song.ogg"),
    "NoChart": (None, "notes.chart", "no notes.chart"),
    "Unplayable": (unplayable, None, "scan-chart: playable is False"),
    "ChartIssues": (chart_issues, None, "scan-chart: 3 chart issues, not 0"),
}


@pytest.mark.parametrize("name", list(GATE_FAILURES))
def test_a_folder_its_gate_passed_still_fails_each_check(tmp_path, name):
    """A build in its own folder, with gate.ok true and no .failed beside it, that fails one of check_gate's own
    checks. check_gate is CI's only guard for NoScan and NoGuitar, which assemble's gate passes."""
    edit, delete, failure = GATE_FAILURES[name]
    folder = song_folder(tmp_path / "Clip")
    if edit:
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        edit(report)
        (folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
    if delete:
        (folder / delete).unlink()
    code, out = check_gate(folder)
    assert code == 1 and out.splitlines()[1:] == [f"  {failure}"], out


# ---- the chart against the clip's own answer

EIGHTHS = [k / 4 for k in range(120)]           # 30 s at 120 BPM
ANSWER = {"seconds": 30.0, "bpm": 120.0, "times": {
    "drums": EIGHTHS, "bass": EIGHTHS, "guitar": EIGHTHS[16:], "kick": EIGHTHS[::4], "snare": EIGHTHS[2::4]}}


def charted_clip(path: Path, late=0.0, bpm=120, then=None, drop=None, double=None, more=None, guitar=23,
                 kick=0, snare=1, engine=None) -> tuple[Path, Path]:
    """A song folder whose chart is ANSWER's music behind a lead-in of 4 s, or is not quite; and ANSWER in a file.
    The notes keep their seconds at any tempo: bpm, and from 16 s on `then`. `engine`: the guitar's, as report.json
    names it."""
    def tick(s):
        return round((min(s, 16) * bpm + max(s - 16, 0) * (then or bpm)) / 60 * 192)
    folder = song_folder(path / "Clip")
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    report["lead_in"] = {"pad_seconds": 4.0}
    report["tracks"]["guitar"]["expert"]["onsets"] = guitar
    if engine:
        report["pipeline"] = {"engines": {"guitar": {"name": engine}}}
    (folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
    events: dict[str, list] = {"ExpertDrums": [], "ExpertDoubleBass": [], "ExpertSingle": []}
    times = {**ANSWER["times"], **({} if drop is None else {drop: ANSWER["times"][drop][::2]}),
             **({} if double is None else {double: [t + d for t in ANSWER["times"][double] for d in (0, 0.125)]})}
    if more:                                    # (part, how many): that many 16ths between its first notes
        times[more[0]] = times[more[0]] + [t + 0.125 for t in times[more[0]][:more[1]]]
    for name, section, notes in (("drums", "ExpertDrums", (2, 66)), ("kick", "ExpertDrums", (kick,)),
                                 ("snare", "ExpertDrums", (snare,)), ("bass", "ExpertDoubleBass", (3,)),
                                 ("guitar", "ExpertSingle", (0, 1))):
        events[section] += [(tick(t + 4.0 + late), f"N {n} 0") for t in times[name] for n in notes]
    if drop == "drums":                         # and no kick or snare is left to hold their places
        events["ExpertDrums"] = [e for e in events["ExpertDrums"] if e[1] in ("N 2 0", "N 66 0")]
    body = "".join("[%s]\n{\n%s}\n" % (name, "".join(f"  {t} = {e}\n" for t, e in sorted(ev)))
                   for name, ev in events.items())
    (folder / "notes.chart").write_text("[Song]\n{\n  Resolution = 192\n}\n[SyncTrack]\n{\n  0 = TS 4\n  0 = B "
                                        f"{int(bpm * 1000)}\n" + (f"  {tick(16)} = B {then * 1000}\n" if then else "")
                                        + f"}}\n{body}", encoding="utf-8")
    (path / "clip.wav.json").write_text(json.dumps(ANSWER), encoding="utf-8")
    return folder, path / "clip.wav.json"


def test_a_chart_of_the_clip_passes_against_its_answer(tmp_path):
    code, out = check_gate(*charted_clip(tmp_path))
    assert code == 0 and ("against the clip: 120.00 BPM; drums F1 1.000, +0.0 ms; kick F1 1.000, +0.0 ms; "
                          "snare F1 1.000, +0.0 ms; bass F1 1.000, +0.0 ms") in out, out
    code, out = check_gate(*charted_clip(tmp_path / "early", late=-0.0104))     # as the real chart is: 4 ticks
    assert code == 0 and "drums F1 1.000, -10.4 ms" in out, out


NOT_THE_CLIP = {
    "HalfTheDrums": (dict(drop="drums"), ["drums: F1 0.667", "kick: F1 0.000", "snare: F1 0.000"]),
    "HalfTheKicks": (dict(drop="kick"), ["kick: F1 0.667 against the clip, under 0.95 (15 of 30 in place, 15 charted)"]),
    "HalfTheBass": (dict(drop="bass"), ["bass: F1 0.667"]),
    "TwiceTheBass": (dict(double="bass"), [
        "bass: F1 0.667 against the clip, under 0.95 (120 of 120 in place, 240 charted)"]),
    "KickAndSnareSwapped": (dict(kick=1, snare=0), ["kick: F1 0.000", "snare: F1 0.000"]),
    "Late": (dict(late=0.0313), [f"{x}: 31.2 ms late as a whole" for x in ("drums", "kick", "snare", "bass")]),
    "Early": (dict(late=-0.0313), [f"{x}: 31.2 ms early as a whole" for x in ("drums", "kick", "snare", "bass")]),
    "HalfTheTempo": (dict(bpm=60), ["the tempo is 60.00 BPM, not 120"]),
    "NearlyTheTempo": (dict(bpm=121), ["the tempo is 121.00 BPM, not 120"]),
    "AnotherTempoFromTheMiddleOn": (dict(then=60), ["the tempo is 120.00, 60.00 BPM, not 120"]),
    "AnotherGuitar": (dict(guitar=24), ["guitar: 24 onsets, not 23 as in every chart of this clip before"]),
}


@pytest.mark.parametrize("name", list(NOT_THE_CLIP))
def test_a_chart_that_is_not_the_clip_fails_though_its_gate_passed(tmp_path, name):
    how, failures = NOT_THE_CLIP[name]
    folder, answer = charted_clip(tmp_path, **how)
    code, out = check_gate(folder, answer)
    got = out.splitlines()[1:]
    assert code == 1 and len(got) == len(failures), out
    assert all(line.startswith(f"  {want}") for line, want in zip(got, failures)), out
    assert check_gate(folder)[0] == 0                  # without the answer nothing sees it


def test_a_chart_of_the_new_engine_is_held_to_the_clips_chords_and_beats(tmp_path):
    """Its guitar has every chord, and its tempo reads a little off from beat to beat while the lines stay in place: the
    real clip's was 119.25, 117, 121 ... with every line within 20 ms."""
    folder, answer = charted_clip(tmp_path, guitar=104, engine="fretformer3")
    chart = folder / "notes.chart"
    text = chart.read_text(encoding="utf-8")
    chart.write_text(text.replace("  0 = B 120000\n", "  0 = B 120000\n  1920 = B 117000\n  2112 = B 123150\n"
                                                      "  2304 = B 120000\n"), encoding="utf-8")
    code, out = check_gate(folder, answer)
    assert code == 0 and "; guitar by fretformer3; against the clip: 120.00 BPM, beat lines at most 12.8 ms off" in out, out
    assert out.rstrip().endswith("guitar F1 1.000, +0.0 ms"), out
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    (folder / "report.json").write_text(json.dumps({**report, "pipeline": {}}), encoding="utf-8")
    code, out = check_gate(folder, answer)          # today's engine is held to its one tempo and its 23 onsets as before
    assert code == 1 and "the tempo is 120.00, 117.00, 123.15, 120.00 BPM, not 120" in out, out
    assert "guitar: 104 onsets, not 23" in out, out


NOT_THE_CLIP_EITHER = {
    "HalfTheGuitar": (dict(drop="guitar"), ["guitar: F1 0.667 against the clip, under 0.95 (52 of 104 in place, 52 "]),
    "TwiceTheTempo": (dict(bpm=240), ["the tempo is 240.00 BPM in the middle, not 120", "a beat line is 250.0 ms"]),
    "HalfTheTempo": (dict(bpm=60), ["the tempo is 60.00 BPM in the middle, not 120"]),
    "LinesThatDrift": (dict(bpm=120.25), ["a beat line is"]),
    "AnotherTempoFromTheMiddleOn": (dict(then=100), ["the tempo is 100.00 BPM in the middle", "a beat line is"]),
    "LateGuitarToo": (dict(late=0.0313), [f"{x}: 31.2 ms late" for x in ("drums", "kick", "snare", "bass", "guitar")]),
}


@pytest.mark.parametrize("name", list(NOT_THE_CLIP_EITHER))
def test_a_chart_of_the_new_engine_that_is_not_the_clip_fails(tmp_path, name):
    how, failures = NOT_THE_CLIP_EITHER[name]
    folder, answer = charted_clip(tmp_path, guitar=104, engine="fretformer3", **how)
    code, out = check_gate(folder, answer)
    got = out.splitlines()[1:]
    assert code == 1 and len(got) == len(failures), out
    assert all(line.startswith(f"  {want}") for line, want in zip(got, failures)), out


EXTRAS = {   # with --extras: (the chart, the engine, its failures)
    "MoreNotesThanTheClip": (dict(more=("bass", 20)), "fretformer3", []),
    "TwiceTheBass": (dict(double="bass"), "fretformer3", ["bass: 120 of the clip's 120 notes in place, 240 charted"]),
    "HalfTheGuitar": (dict(drop="guitar"), "fretformer3", ["guitar: 52 of the clip's 104 notes in place, 52 charted"]),
    "HalfTheKicks": (dict(drop="kick"), "fretformer3", ["kick: F1 0.667 against the clip, under 0.95"]),
    "LateGuitarToo": (dict(late=0.0313), "fretformer3",
                      [f"{x}: 31.2 ms late" for x in ("drums", "kick", "snare", "bass", "guitar")]),
    "TheOtherEngine": (dict(more=("bass", 20)), None, ["bass: F1 0.923 against the clip, under 0.95"]),
}


@pytest.mark.parametrize("name", list(EXTRAS))
def test_extras_let_only_the_new_engine_write_a_few_notes_more(tmp_path, name):
    """check_gate's --extras: the bass of the 34-s clip as one of GitHub's two processors charts it passes; notes that are
    missing, late or twice as many do not, nor another engine's (break: any of the four let through)."""
    how, engine, failures = EXTRAS[name]
    folder, answer = charted_clip(tmp_path, guitar=104 if engine else 23, engine=engine, **how)
    code, out = check_gate(folder, answer, "--extras")
    got = out.splitlines()[1:]
    assert code == (1 if failures else 0) and len(got) == len(failures), out
    assert all(line.startswith(f"  {want}") for line, want in zip(got, failures)), out
    if name == "MoreNotesThanTheClip":
        assert "bass: F1 0.923 against the clip, under 0.95" in check_gate(folder, answer)[1]   # not without the flag
    assert run([sys.executable, HERE / "check_gate.py", folder, answer, "--more"])[0] == 2


def test_a_clip_of_another_length_has_no_guitar_number(tmp_path):
    folder, answer = charted_clip(tmp_path, guitar=40)
    answer.write_text(json.dumps({**ANSWER, "seconds": 34.0}), encoding="utf-8")
    assert check_gate(folder, answer)[0] == 0
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    (folder / "report.json").write_text(json.dumps({**report, "lead_in": None}), encoding="utf-8")
    code, out = check_gate(folder, answer)
    assert code == 1 and "does not say the lead-in" in out, out
    code, out = check_gate(folder, tmp_path / "gone.json")
    assert code == 2 and "the clip's answer cannot be read" in out, out


# ------------------------------------------------------------------------------------------------ make_clip.py

def test_make_clip_writes_a_30_s_stereo_wav(tmp_path):
    pytest.importorskip("numpy")
    sf = pytest.importorskip("soundfile")
    code, out = run([sys.executable, HERE / "make_clip.py", tmp_path / "clip.wav", "30"])
    info = sf.info(str(tmp_path / "clip.wav"))
    assert code == 0 and (info.channels, info.samplerate, info.frames) == (2, 44100, 30 * 44100), out
    assert json.loads((tmp_path / "clip.wav.json").read_text(encoding="utf-8")) == ANSWER


def test_make_clips_answer_is_where_the_sound_is(tmp_path):
    """The answer is not taken on trust: the clip gets louder at each kick and snare it names, and at no other 8th."""
    np = pytest.importorskip("numpy")
    sf = pytest.importorskip("soundfile")
    code, out = run([sys.executable, HERE / "make_clip.py", tmp_path / "clip.wav", "8"])
    y = sf.read(str(tmp_path / "clip.wav"))[0].mean(axis=1)
    answer = json.loads((tmp_path / "clip.wav.json").read_text(encoding="utf-8"))
    rms = {t: float(np.sqrt(np.mean(y[int(t * 44100):int((t + 0.05) * 44100)] ** 2))) for t in answer["times"]["drums"]}
    beats = sorted(answer["times"]["kick"] + answer["times"]["snare"])
    assert code == 0 and len(rms) == 32 and beats == sorted(sorted(rms, key=rms.get)[-16:]), rms


# ------------------------------------------------------------------------------------------------ scope.py

PUSH = {"GITHUB_EVENT_NAME": "push", "GITHUB_REF_TYPE": "branch", "GITHUB_RUN_ATTEMPT": "1"}


class Repo:
    """A made-up repository in the working folder; commit() writes files (None deletes one) and gives the commit."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.git("init", "-q", "-b", "work")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-c", "user.name=Made Up", "-c", "user.email=made-up@example.invalid", *args],
                              cwd=self.folder, capture_output=True, encoding="utf-8", check=True).stdout.strip()

    def commit(self, **files: str | None) -> str:
        for name, text in files.items():
            path = self.folder / FILES[name]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink() if text is None else path.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "made up")
        return self.git("rev-parse", "HEAD")


FILES = {"code": "songcharter/cli.py", "design": "docs/DESIGN.md", "report": "docs/reports/M9-made-up.md",
         "guide": "docs/guide/windows-wsl.md", "changes": "docs/CHANGES.md", "readme": "README.md",
         "sheet": "docs/work-orders/new-engine-pc-check.md",
         "umlaut": "docs/größe und mehr.md",
         "workflow": ".github/workflows/ci.yml", "test": "tests/test_cli.py", "measure": "eval/stress.py",
         "hook": "packaging/ci/linux.d/30-made-up.sh", "scan": "tools/scan-chart/scan.cjs"}


@pytest.fixture
def made_up(tmp_path, monkeypatch):
    folder = tmp_path / "scope"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return Repo(folder)


def scope(*green: str, **env: str) -> tuple[bool, str]:
    return S.scope({**PUSH, **{f"GITHUB_{k}": v for k, v in env.items()}}, lambda env: set(green))


def test_a_push_of_docs_after_a_green_commit_takes_the_short_path(made_up):
    green = made_up.commit(code="1", design="1", guide="1", changes="1", readme="1")
    made_up.commit(design="2", report="new", umlaut="new")
    short, why = scope(green)
    assert short and green[:7] in why and "docs/größe und mehr.md" in why
    made_up.commit(design="3")   # a second docs push: from the first one's green run, or from the code's
    assert scope(green)[0] and scope(green, made_up.git("rev-parse", "HEAD~1"))[0]
    assert scope(green, made_up.git("rev-parse", "HEAD"))[0]   # passed on another branch: still a docs push here


@pytest.mark.parametrize("name", ["code", "guide", "changes", "sheet", "readme", "workflow", "test", "hook",
                                  "scan", "measure"])
def test_a_file_that_is_no_doc_runs_everything(made_up, name):
    green = made_up.commit(code="1", design="1", guide="1", changes="1", readme="1")
    made_up.commit(design="2", **{name: "2"})
    short, why = scope(green)
    assert not short and f"1 files that are not docs differ from {green[:7]}" in why and FILES[name] in why


def test_docs_on_top_of_code_that_did_not_pass_run_everything(made_up):
    """The push's own `before` would say "only docs": the red or cancelled commit under it was never tested."""
    green = made_up.commit(code="1", design="1")
    made_up.commit(code="2")   # red, or cancelled by the next push
    made_up.commit(design="2")
    short, why = scope(green)
    assert not short and "songcharter/cli.py" in why


def test_a_doc_deleted_or_moved_runs_everything(made_up):
    """tests/test_docs.py looks for the docs the README names."""
    green = made_up.commit(design="1", report="1")
    made_up.commit(design=None)
    assert not scope(green)[0]
    made_up.git("reset", "-q", "--hard", green)
    made_up.git("mv", "docs/DESIGN.md", "docs/OTHER.md")
    made_up.commit()
    assert not scope(green)[0]


def test_what_is_not_a_first_push_to_a_branch_runs_everything(made_up):
    green = made_up.commit(code="1", design="1")
    made_up.commit(design="2")
    assert scope(green)[0]
    for env in ({"REF_TYPE": "tag"}, {"EVENT_NAME": "workflow_dispatch"}, {"EVENT_NAME": "pull_request"},
                {"RUN_ATTEMPT": "2"}, {"REF_TYPE": ""}):
        assert not scope(green, **env)[0], env
    assert not scope()[0] and not scope("0" * 40)[0]                       # nothing here is known to have passed
    assert not scope(made_up.git("rev-parse", "HEAD"))[0]                  # this commit's own run is no base
    made_up.commit()
    assert not scope(made_up.git("rev-parse", "HEAD~1"))[0]                # nothing differs: not a docs push either


def test_a_diff_that_cannot_be_worked_out_runs_everything(made_up, monkeypatch, capsys):
    green = made_up.commit(code="1", design="1")
    made_up.commit(design="2")
    output = made_up.folder / "output.txt"
    for key, value in {**PUSH, "GITHUB_OUTPUT": str(output)}.items():
        monkeypatch.setenv(key, value)
    real = S.scope
    monkeypatch.setattr(S, "scope", lambda env: real(env, lambda env: {green}))
    assert S.main() == 0 and output.read_text(encoding="utf-8") == "short=yes\n"
    assert capsys.readouterr().out.startswith("::notice title=CI scope::short: only docs differ")
    output.unlink()

    def failing(what):
        def f(*args, **kw):
            raise what
        return f
    for what in (OSError("the network is down"), KeyError("workflow_runs"), ValueError("not JSON")):
        monkeypatch.setattr(S, "scope", lambda env, what=what: real(env, failing(what)))
        assert S.main() == 0 and not output.exists()
        assert "could not be worked out" in capsys.readouterr().out
    monkeypatch.setattr(S, "scope", lambda env: real(env, lambda env: {green}))
    monkeypatch.setattr(S, "git", failing(subprocess.CalledProcessError(128, "git")))
    assert S.main() == 0 and not output.exists()


def test_only_passed_runs_of_the_commit_itself_count(monkeypatch):
    runs = [{"head_sha": "a", "event": "push", "conclusion": "success"},
            {"head_sha": "b", "event": "workflow_dispatch", "conclusion": "success"},
            {"head_sha": "c", "event": "pull_request", "conclusion": "success"},   # GitHub's merge of it was tested
            {"head_sha": "d", "event": "push", "conclusion": "failure"}]
    asked = []

    def urlopen(request, timeout):
        asked.append((request.full_url, request.get_header("Authorization")))
        return io.BytesIO(json.dumps({"workflow_runs": runs}).encode())
    monkeypatch.setattr(S.urllib.request, "urlopen", urlopen)
    env = {"GITHUB_API_URL": "https://api.invalid", "GITHUB_REPOSITORY": "made/up", "GITHUB_TOKEN": "t"}
    assert S.passed(env) == {"a", "b"}
    assert asked == [("https://api.invalid/repos/made/up/actions/workflows/ci.yml/runs?status=success&per_page=100",
                      "Bearer t")]


def test_no_test_hook_or_build_reads_what_counts_as_docs():
    """A docs-only push runs no test, so nothing that CI runs may read such a file: the paths written as code are found
    in the tests, the hooks, the release build, the program and eval/, which the tests import (a mention in a comment is
    not quoted, and "docs/x.md's ..." is prose)."""
    root, read = HERE.parents[1], {}
    for folder, pattern in (("tests", "*.py"), ("packaging", "*.py"), ("packaging", "*.sh"), ("songcharter", "*.py"),
                            ("eval", "*.py")):
        for path in (root / folder).rglob(pattern):
            if path in (Path(__file__).resolve(), HERE / "scope.py"):   # the rule itself, and its tests
                continue
            text = path.read_text(encoding="utf-8")
            found = re.findall(r"""(?:["']|HEAD:)(docs/[\w./-]++)(?!'s )""", text)
            for chain in re.findall(r"""["']docs["']((?:\s*/\s*["'][^"']+["'])+)""", text):
                found.append("/".join(["docs", *re.findall(r"""["']([^"']+)["']""", chain)]))
            for name in found:
                read.setdefault(name, path.name)
    assert {"docs/guide/windows-wsl.md", "docs/CHANGES.md"} <= set(read)   # the search finds those there are
    assert not {n: by for n, by in read.items() if S.docs_only(n)}


def test_ci_yml_leaves_out_only_what_scope_py_allows():
    """Every step of the Linux jobs after scope.py's runs unless its answer is `yes`, so no answer runs them all; the
    suite and the hooks each have a part of their own, and the Windows job knows nothing of it."""
    text = (HERE.parents[1] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    linux, windows = text.split("\n  linux:\n")[1].split("\n  windows:\n")
    assert "part: [suite, hooks]" in linux and "scope" not in windows
    steps = re.split(r"\n      - ", linux.split("\n    steps:\n")[1])
    assert "uses: actions/checkout@v4" in steps[0] and "fetch-depth: 100" in steps[0] and " if:" not in steps[0]
    assert "id: scope" in steps[1] and "continue-on-error: true" in steps[1] and " if:" not in steps[1]
    full = "steps.scope.outputs.short != 'yes'"
    conditions = {}
    for step in steps[2:]:
        name = step.split("\n", 1)[0].split(": ", 1)[1]
        conditions[name] = re.findall(r"^        if: (.*)$", step, re.M)
    assert conditions.pop("Check the repository holds no audio") == []   # no condition: on the short path too
    assert conditions.pop("Suite") == conditions.pop("Test the CI tools") == [f"matrix.part == 'suite' && {full}"]
    assert conditions.pop("Hooks") == [f"matrix.part == 'hooks' && {full}"]
    assert conditions.pop("Check the artifacts hold no audio") == [
        "always() && matrix.part == 'hooks' && env.CI_ART != ''"]
    assert conditions.pop("Upload the artifacts") == ["always() && steps.no_audio.outcome == 'success'"]
    assert len(conditions) == 6 and all(c == [full] for c in conditions.values()), conditions


@need_bash
@pytest.mark.parametrize("name, data", [("docs/reports/take.ogg", b"made up"), ("tests/data/clip.ogg", b"made up"),
                                        ("docs/reports/take.bin", HEADERS["id3"]), ("eval/clip.json", HEADERS["wav"])])
def test_ci_yml_fails_on_audio_committed_anywhere(made_up, tmp_path, name, data):
    """ci.yml's own step, run as it is written, in a repository that holds `name`: outside the release's folders."""
    text = (HERE.parents[1] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    step = text.split("      - name: Check the repository holds no audio\n")[1].split("\n\n")[0]
    script = step.removeprefix("        run: |\n")
    assert script != step and "continue-on-error" not in step
    tool = made_up.folder / "packaging" / "ci" / "check_no_audio.py"
    tool.parent.mkdir(parents=True)
    shutil.copy(HERE / tool.name, tool)

    def check():
        return run([BASH, "-eo", "pipefail", "-c", script], cwd=made_up.folder,
                   env={**os.environ, "RUNNER_TEMP": str(tmp_path)})
    made_up.commit(code="1", design="1")
    code, out = check()
    assert code == 0 and "3 archive members, no audio" in out, out
    (made_up.folder / name).parent.mkdir(parents=True, exist_ok=True)
    (made_up.folder / name).write_bytes(data)
    made_up.commit()
    code, out = check()
    assert code == 1 and "FAIL, 1 found" in out and f"repository.tar!{name}: " in out, out
