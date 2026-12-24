"""The new engine's module (songcharter.engines.fretformer3) with a stand-in engine: a few lines of JavaScript run by the
real node with the real thread preload, which write the files the engine writes and tell what they were asked. How each
way of ending ends, the job and its settings, the one beat list and the kept files. The engine itself never runs here;
order 2's report has the real one."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from songcharter.engines import fretformer3 as F
from songcharter.errors import InputError, ToolError
from songcharter.importers import read_song

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="needs node")

# The settings of the fair test of 2026-12-24 (every job of a part and a seed had the same): SHA-256 over the job's
# `generation`, keys sorted, with the engine's seed 1.
FAIR_TEST = {"guitar": "f5da8c84d763d6d058093487e5bb643b241bdded653ed72523a2ce07a0d90a74",
             "bass": "51a69640858f6ee3ad87d1be9f19b2b4496d1c2891eebb32158481c378712aef",
             "drums": "01d722aa56d07699ee40170cd1d872a598ffe211cb901022526f9084bd2e323d"}
TRACKS = {"guitar": "ExpertSingle", "bass": "ExpertDoubleBass", "drums": "ExpertDrums"}

# behave.json beside the engine folder's src3 says what it does; calls.jsonl collects what it was asked.
ENGINE = r"""
const fs = require("node:fs"), path = require("node:path"), ort = require("onnxruntime-node");
const root = path.resolve(__dirname, "../../..");
const job = JSON.parse(fs.readFileSync(process.argv[process.argv.indexOf("--job") + 1], "utf8"));
const say = JSON.parse(fs.readFileSync(path.join(root, "behave.json"), "utf8"));
const part = job.generatorId.match(/v3-(\w+)-/)[1], how = { ...say, ...(say[part] || {}) };
const emit = (e) => fs.writeSync(1, JSON.stringify(e) + "\n");
const out = (name, value) => {
  fs.mkdirSync(path.dirname(path.join(job.outputDir, name)), { recursive: true });
  fs.writeFileSync(path.join(job.outputDir, name), typeof value === "string" ? value : JSON.stringify(value));
};
if (how.told) { emit({ type: "error", message: how.told }); process.exit(1); }
const fail = (error, failedStage) => { out("result.json", { status: "failed", failedStage, error }); process.exit(1); };
(async () => {
  const session = await ort.InferenceSession.create("a model", {});
  fs.appendFileSync(path.join(root, "calls.jsonl"), JSON.stringify({ part, job, cwd: process.cwd(), pid: process.pid,
    command: process.argv[2], threads: session.intraOpNumThreads, seen: { ffmpeg: process.env.AUTOCHART_FFMPEG_PATH,
    device: process.env.AUTOCHART_ONNX_TRANSCRIBER_DEVICE, electron: process.env.ELECTRON_RUN_AS_NODE || null } }) + "\n");
  if (how.stderr) fs.writeSync(2, how.stderr);
  if (how.lose) fs.rmSync(path.join(root, how.lose));
  if (how.kill) process.kill(process.pid, how.kill);
  if (how.hang) { emit({ type: "stage", stage: "demucs", status: "running", progress: 0.5 }); setInterval(() => {}, 1e3); return; }
  const cached = [], stems = path.join(job.demucsWorkspace, "stems"), kept = path.join(job.timingWorkspace, "timing.json");
  if (fs.existsSync(stems)) cached.push("demucs"); else fs.writeFileSync(stems, "stems");
  if (fs.existsSync(kept)) cached.push("timing");
  else {
    let at = 0, beatTimes = [];
    for (let i = 0; i < how.beats; i++) { beatTimes.push(at + (i ? 0.004 : 0)); at += 60 / how.bpm[i % how.bpm.length]; }
    fs.writeFileSync(kept, JSON.stringify({ detector: how.detector || "md_beat_this_v1_onnx", bpm: how.bpm, beatTimes,
      downbeatTimes: beatTimes.filter((_, i) => i % 4 === 1) }));
  }
  const timing = JSON.parse(fs.readFileSync(kept, "utf8"));
  emit({ type: "stage", stage: "timing", status: "completed", beats: timing.beatTimes.length });
  emit({ type: "song_map", kind: "mix", levels: [1, 2, 3] });
  if (how.error) fail(how.error, how.failedStage);
  out("timing.json", timing);
  if (!how.nochart) {
    const sync = timing.beatTimes.map((_, i) => `  ${192 * i} = B ${1000 * ((how.sync || timing.bpm)[i % timing.bpm.length])}`);
    const notes = how.empty ? [] : Array.from({ length: how.notes || 4 },
      (_, i) => `  ${192 * i} = N ${(i + job.generation.resolved.seed) % 4} 0`);
    out("chart/notes.chart", ["[Song]", "{", `  Name = "${job.title}"`, "  Offset = 0", "  Resolution = 192", "}",
      "[SyncTrack]", "{", "  0 = TS 4", ...sync, "}", "[Events]", "{", "}",
      `[${{ guitar: "ExpertSingle", bass: "ExpertDoubleBass", drums: "ExpertDrums" }[part]}]`, "{", ...notes, "}", ""].join("\n"));
  }
  const generation = JSON.parse(JSON.stringify(job.generation)); Object.assign(generation.resolved, how.resolved || {});
  out("result.json", { status: "completed", generation, metrics: { chartValidation: how.validation || {} },
    provenance: { runtime: { devices: { demucs: cached.includes("demucs") ? null : "cpu",
      timing: cached.includes("timing") ? null : "cpu", transcriber: how.device || "cpu" }, cachedStages: cached } } });
  emit({ type: "stage", stage: "chart", status: "completed" });
})().catch((e) => { console.error(e); process.exit(1); });
"""
ORT = "exports.InferenceSession = { create: async (model, options) => ({ ...options }) };\n"


class Stand:
    """The engine folder with the stand-in in it, one song's folders beside it, and what the engine was asked."""

    def __init__(self, tmp: Path):
        self.root, self.out, self.scratch = tmp / "engine", tmp / "work" / "f3", tmp / "work" / "engine"
        for name in F.needed(F.PARTS):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(json.dumps({"file": name}), encoding="utf-8")
        self.write(f"src3/{F.ENTRY}", ENGINE)
        self.write("node_modules/onnxruntime-node/index.js", ORT)
        self.write("node_modules/onnxruntime-node/package.json", json.dumps({"version": "1.0.0", "main": "index.js"}))
        self.write("src3/engine/manifest.json", json.dumps({"engineVersion": "stand-in", "generators": [
            {"id": f"autochart.fretformer.v3-{p}-onnx", "label": f"Stand-in {p}"} for p in F.PARTS]}))
        self.audio = tmp / "work" / "decode.wav"
        self.audio.parent.mkdir()
        self.audio.write_bytes(b"RIFF a decode")
        self.behave()
        self.install = F.find_install(self.root, NODE, F.PARTS)

    def write(self, name: str, text: str) -> None:
        (self.root / name).write_text(text, encoding="utf-8")

    def behave(self, **how) -> None:
        self.write("behave.json", json.dumps({"beats": 40, "bpm": [120, 121, 119.5], **how}))

    def calls(self) -> list[dict]:
        log = self.root / "calls.jsonl"
        return [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    def make(self, parts=("guitar", "bass"), **more) -> F.Song:
        return F.generate(self.install, self.audio, self.out, parts, scratch=self.scratch, ffmpeg="/opt/ffmpeg", **more)

    def fails(self, reason: str, *parts: str, **more) -> F.EngineError:
        with pytest.raises(F.EngineError) as e:
            self.make(parts or ("guitar", "bass"), **more)
        assert e.value.reason == reason, (e.value.reason, str(e.value))
        assert isinstance(e.value, ToolError)
        first = str(e.value).splitlines()[0]
        assert "the new engine" in first.lower() and first.endswith(".")
        assert not re.search(r"/|\\|\.(?:cjs|json|onnx)|exit code|traceback|onnx", first, re.I), first   # plain words
        assert str(self.root) not in str(e.value) and str(self.out) not in str(e.value)
        assert not (self.out / "beats.json").exists()
        return e.value


@pytest.fixture
def stand(tmp_path):
    return Stand(tmp_path)


# ---------------------------------------------------------------------------------------------- how a run ends (2.4)

def test_a_good_run_gives_each_part_and_one_beat_list(stand):
    told, stages = [], []
    song = stand.make(title="A Song", on_part=lambda *a: told.append(a), on_stage=lambda *a: stages.append(a))
    assert list(song.parts) == ["guitar", "bass"] and not song.empty and not song.warnings and not song.remade
    for part, made in song.parts.items():
        assert made.onsets == 4 and not made.cached and made.warnings == []
        assert set(read_song(made.chart).parts) == {(part, "expert")}
    assert told == [(1, 2, "guitar"), (2, 2, "bass")]
    assert ("guitar", "timing", 1.0) in stages and {s for _, s, _ in stages} <= set(F.STAGES)
    assert [c["part"] for c in stand.calls()] == ["guitar", "bass"]   # one engine run a part, one after another
    record = song.record()
    assert record["engine"] == "Fretformer 3" and record["app_commit"] == F.settings()["appCommit"]
    assert (record["seed"], record["engine_seed"], record["device"], record["threads"]) == (0, 1, "cpu", 3)
    assert record["beats_sha256"] == F.sha256(song.beats) and list(record["parts"]) == ["guitar", "bass"]
    assert str(stand.root.parent) not in json.dumps(record)   # it goes into report.json: no folder of the person's
    assert not list(stand.scratch.glob("f3/*/jobs/*"))         # the run's own files are gone; stems and beats stay


def test_drums_run_the_same_way(stand):
    song = stand.make(("drums", "guitar", "bass"))
    assert [c["part"] for c in stand.calls()] == ["guitar", "bass", "drums"] and list(song.parts) == list(F.PARTS)


def test_a_part_with_no_notes_is_left_out_and_said(stand):
    stand.behave(bass={"empty": True})
    song = stand.make()
    assert list(song.parts) == ["guitar"] and song.empty == ["bass"] and song.record()["empty"] == ["bass"]
    assert song.warnings == ["bass: the engine found no notes (is the bass silent?): the part is left out"]
    again = stand.make()                                       # and the same from the kept files
    assert (again.empty, again.warnings) == (song.empty, song.warnings) and len(stand.calls()) == 2


@pytest.mark.parametrize("how", [{"beats": 0}, {"beats": 1}, {"beats": 0, "error": "Error: nothing to write"},
                                 {"error": "Error: No beat was found in this audio"}])
def test_no_beat_found_stops_and_names_the_other_engine(stand, how):
    stand.behave(**how)
    with pytest.raises(F.NoBeatFound) as e:
        stand.make()
    assert isinstance(e.value, InputError) and "no beat" in str(e.value)
    assert 'Choose "The one from 0.5" and chart it again.' in str(e.value)
    assert len(stand.calls()) == 1 and not list(stand.out.glob("*/take.json"))   # nothing kept, and no second part


def test_a_missing_model_is_said_before_anything_runs(stand):
    (stand.root / "models3" / "f3-bass-1" / "beat_diffusion_head_step.onnx").unlink()
    error = stand.fails("missing")
    assert error.missing == ["models3/f3-bass-1/beat_diffusion_head_step.onnx"] and not stand.calls()
    assert "1 of its files is missing" in str(error) and "paste the install line again" in str(error)
    with pytest.raises(F.EngineError) as e:
        F.find_install(stand.root, NODE)
    assert e.value.missing == error.missing
    assert stand.make(("guitar",)).parts                       # a part whose files are there still runs


@pytest.mark.parametrize("name", ["src3/engine/lib/generationStages.cjs", "src3/package.json"])
def test_a_lost_file_of_the_program_is_a_missing_file(stand, name):
    (stand.root / name).unlink()
    error = stand.fails("missing")
    assert error.missing == [name] and "paste the install line again" in str(error) and not stand.calls()


@pytest.mark.parametrize("name, left", [
    ("src3/engine/manifest.json", ""), ("src3/engine/manifest.json", '{"generators": ['), ("src3/engine/catalog.json", "\0" * 9),
    ("models3/f3-bass-1/manifest.json", "{"), ("models3/f3-bass-1/beat_diffusion_head_step.onnx", ""),
    ("src3/engine/lib/chartTiming.mjs", "")])
def test_a_file_cut_short_counts_as_missing(stand, name, left):
    """As a power cut or a full disk leaves one: empty, or a list that does not read."""
    stand.write(name, left)
    error = stand.fails("missing")
    assert error.missing == [name] and "1 of its files is missing or damaged" in str(error) and not stand.calls()
    with pytest.raises(F.EngineError) as e:
        F.find_install(stand.root, NODE)
    assert e.value.missing == [name]


def test_a_program_list_of_another_shape_is_no_bug(stand):
    stand.write("src3/engine/manifest.json", "[]")
    assert "paste the install line again" in str(stand.fails("failed"))


def test_a_node_that_is_gone_is_found_out_with_the_files(stand, monkeypatch):
    monkeypatch.setenv("SONGCHARTER_NODE", str(stand.root / "gone" / "node"))
    with pytest.raises(F.EngineError) as e:
        F.find_install(stand.root)
    assert e.value.missing == ["node"]


def test_a_model_lost_while_it_ran_is_a_missing_file(stand):
    lost = "models3/f3-bass-1/manifest.json"
    stand.behave(bass={"error": "Error: ENOENT: no such file", "lose": lost})
    error = stand.fails("missing")
    assert error.part == "bass" and error.missing == [lost]


def test_a_node_that_is_not_there_is_a_missing_file(stand):
    stand.install = F.Install(str(stand.root / "no-node"), stand.root)
    assert stand.fails("missing").missing == ["node"]


def test_a_failed_job_says_the_engines_words_without_folders(stand):
    stand.behave(bass={"error": f"Error: the writer/reader in {stand.root}/models3/x.onnx broke",
                       "failedStage": "transcription"})
    error = stand.fails("failed")
    assert error.part == "bass" and error.detail == "Error: the writer/reader in x.onnx broke"
    assert "while it made the bass (writing the notes)" in str(error) and 'Choose "The one from 0.5"' in str(error)
    assert (stand.out / "guitar_seed1" / "take.json").exists()  # the guitar is kept for the next try
    stand.behave()
    song = stand.make()
    assert song.parts["guitar"].cached and not song.parts["bass"].cached


def test_a_run_that_says_it_is_done_without_a_chart_is_a_failed_one(stand):
    stand.behave(nochart=True)
    assert stand.fails("failed").part == "guitar"


@pytest.mark.parametrize("path, left", [
    ("/mnt/c/A Folder/song charter/models3/f3-bass-1/manifest.json", "manifest.json"),   # a Windows drive, from WSL
    ("'/srv/A F'Older/so ng/x.onnx'", "'x.onnx'"), ("file:///srv/a%20folder/src3/x.mjs", "file:x.mjs"),
    ("'/srv/a folder/x.part' -> '/srv/a folder/x'", "'x.part' -> 'x'")])
def test_a_folder_with_a_space_in_its_name_is_not_said_either(stand, path, left):
    stand.behave(error=f"Error: the writer/reader did not find {path}")
    assert stand.fails("failed").detail == f"Error: the writer/reader did not find {left}"


def test_an_engine_that_cannot_start_is_a_failed_one(stand):
    stand.write(f"src3/{F.ENTRY}", "throw new Error('no such thing');")
    assert "no such thing" in stand.fails("failed").detail


def test_what_the_engine_tells_only_as_it_runs_is_said_too(stand):
    stand.behave(told="Cannot find module '../lib/onnx'\nRequire stack:\n- /srv/a folder/src3/x.cjs")
    assert stand.fails("failed").detail == "Cannot find module '../lib/onnx'"


def test_a_killed_engine_is_most_likely_out_of_memory(stand):
    stand.behave(kill="SIGKILL")
    error = stand.fails("stopped")
    assert error.part == "guitar" and "ran out of memory" in str(error) and "Close other programs" in str(error)


def test_an_engine_that_takes_too_long_is_stopped(stand):
    stand.behave(hang=True)
    started = time.monotonic()
    error = stand.fails("timeout", timeout_s=3)
    assert time.monotonic() - started < 30 and "did not finish the guitar" in str(error)
    with pytest.raises(ProcessLookupError):                    # it is really gone
            os.kill(stand.calls()[0]["pid"], 0)


def test_whatever_ends_songcharter_early_stops_the_engine(stand):
    stand.behave(hang=True)

    def stop(*_):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        stand.make(on_stage=stop)
    with pytest.raises(ProcessLookupError):
        os.kill(stand.calls()[0]["pid"], 0)


def test_a_full_disk_is_said(stand):
    stand.behave(error="Error: ENOSPC: no space left on device, write")
    assert "Free some space" in str(stand.fails("disk"))


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
@pytest.mark.parametrize("name", ["job.json", "events.log", "take.json.part", "beats.json.part"])
def test_a_disk_full_for_our_own_files_is_said_too(stand, monkeypatch, name):
    """Not only the engine writes: its job, its log, the kept files and the beats go onto the same disk."""
    real = Path.open

    def opened(self, *a, **k):
        return real(Path("/dev/full") if self.name == name else self, *a, **k)
    monkeypatch.setattr(Path, "open", opened)
    monkeypatch.setattr(F, "open", lambda path, *a: opened(Path(path), *a), raising=False)
    assert "The disk is full" in str(stand.fails("disk"))
    monkeypatch.undo()
    assert stand.make().parts                                  # with room again: a whole run


def test_a_chart_that_stops_early_is_kept_with_a_warning(stand):
    stand.behave(guitar={"validation": {"warnings": ["short"], "charted_until_seconds": 125.4}})
    for _ in range(2):                                         # made, then from the kept files
        assert stand.make().warnings == ["The new engine stopped writing the guitar after 2:05: the rest of the song "
                                         "has no guitar notes."]


@pytest.mark.parametrize("how, word", [
    *(({"resolved": {name: other}}, name) for name, other in {
        "seed": 0, "difficulty": "hard", "temperature": 0.5, "topP": 0.9, "timingDetector": "beat_this",
        "timingSmoothing": {"enabled": False}, "guidanceScale": 1, "solos": False}.items()),
    ({"detector": "beat_this"}, "beat finder"), ({"device": "webgpu"}, "webgpu")])
def test_a_run_with_other_settings_than_asked_is_refused(stand, how, word):
    stand.behave(**how)
    assert word in stand.fails("failed").detail and not list(stand.out.glob("*/take.json"))


# ------------------------------------------------------------------------------------------------ the job and settings

def test_the_job_names_the_decode_and_the_engine_folder(stand, monkeypatch):
    monkeypatch.setenv("AUTOCHART_ONNX_TRANSCRIBER_DEVICE", "webgpu")
    monkeypatch.setenv("ELECTRON_RUN_AS_NODE", "1")
    stand.make(title="A Song", artist="A Band")
    for call in stand.calls():
        job = call["job"]
        assert job["audioPath"] == str(stand.audio) and Path(job["audioPath"]).name == "decode.wav"
        assert job["audioSha256"] == job["originalAudioSha256"] == F.sha256(stand.audio)
        assert job["metadata"] == {"title": "A Song", "artist": "A Band"} and job["title"] == "A Song"
        assert job["generator"]["label"] == f"Stand-in {call['part']}" and job["engineVersion"] == "stand-in"
        assert job["engine"]["modelRoots"] == [str(stand.root / "models3")]
        assert {job[k] for k in ("hardwareMode", "demucsDevice", "timingDevice", "transcriberDevice")} == {"cpu"}
        assert call["command"] == "generate" and call["cwd"] == str(stand.root / "src3" / "engine")
        assert call["threads"] == 3 and call["seen"] == {"ffmpeg": "/opt/ffmpeg", "device": "cpu", "electron": None}


def test_the_settings_are_the_fair_tests(stand):
    assert {p: F._text_sha(F.settings()["parts"][p]["generation"]) for p in F.PARTS} == FAIR_TEST
    stand.make(F.PARTS)
    stand.make(F.PARTS, seed=4)
    calls = stand.calls()
    assert {c["part"]: F._text_sha(c["job"]["generation"]) for c in calls[:3]} == FAIR_TEST
    for call in calls[3:]:                                     # another seed changes the seed, in both places
        generation = call["job"]["generation"]
        assert generation["controls"].pop("seed") == generation["resolved"].pop("seed") == 5
        plain = F.settings()["parts"][call["part"]]["generation"]
        del plain["controls"]["seed"], plain["resolved"]["seed"]
        assert generation == plain
    for asked in (c["job"]["generation"]["resolved"] for c in calls[:2]):
        assert (asked["temperature"], asked["topP"], asked["guidanceScale"]) == (0.95, 0.98, 2)
        assert asked["difficulty"] == "expert" and asked["timingDetector"] == "md_beat_this"
    for job in (c["job"] for c in calls):                      # and the rest of the job file is the same for all
        assert (job["schemaVersion"], job["difficulty"], job["keepStems"], job["audioIdentity"]) == (1, "expert", False, None)
        assert job["sourceTransform"] == {"kind": "original", "leadInSilenceSeconds": 0, "leadInSilenceMs": 0,
                                          "key": "lead-in:0", "label": "No lead-in"}


@pytest.mark.parametrize("bad", ["", "0", "two", "1.5"])
def test_the_preload_refuses_a_thread_count_that_is_none(stand, bad):
    r = subprocess.run([NODE, "--require", str(F.PRELOAD), "-e", "0"], cwd=stand.root, capture_output=True, text=True,
                       env={"PATH": "/usr/bin", "SONGCHARTER_ENGINE_THREADS": bad})
    assert r.returncode and "not a thread count" in r.stderr


def test_the_thread_count_asked_for_reaches_every_session(stand):
    stand.make(("guitar",), threads=2)
    assert stand.calls()[0]["threads"] == 2


# ------------------------------------------------------------------------------------------------------- the beats

def test_the_beats_are_the_charts_tempo_map(stand):
    song = stand.make()
    beats = json.loads(song.beats.read_text(encoding="utf-8"))
    timing = json.loads(song.parts["guitar"].timing.read_text(encoding="utf-8"))
    assert set(beats) == {"source", "beats", "downbeats"} and beats["source"] == "fretformer3"
    assert len(beats["beats"]) == len(timing["beatTimes"]) == 40
    notes = sorted(n.time for n in read_song(song.parts["guitar"].chart).parts["guitar", "expert"].notes)
    assert beats["beats"][:4] == pytest.approx(notes, abs=1e-9)   # the chart's notes stand on them
    assert beats["beats"][1:] != pytest.approx(timing["beatTimes"][1:], abs=1e-3)   # which timing.json's miss by 4 ms
    assert beats["beats"][0] == 0 and beats["beats"][3] == pytest.approx(60 / 120 + 60 / 121 + 60 / 119.5, abs=1e-5)
    assert beats["downbeats"] == timing["downbeatTimes"]


def test_parts_on_different_beats_are_refused(stand):
    stand.behave(bass={"sync": [120, 121, 119.6]})             # one tempo of the map is another
    error = stand.fails("beats")
    assert "the guitar and the bass" in str(error) and "Chart the song again" in str(error)
    assert not list(stand.out.glob("*/take.json"))
    stand.behave()
    song = stand.make()                                        # made again, on beats found again
    assert not any(p.cached for p in song.parts.values()) and len(stand.calls()) == 4
    assert song.parts["guitar"].cached_stages == ["demucs"]


def test_a_kept_part_on_older_beats_is_made_again(stand):
    stand.make(("guitar",))
    shutil.rmtree(stand.scratch)
    stand.behave(bpm=[130, 131, 129])                          # the beats come out otherwise the second time
    song = stand.make()
    assert song.remade == song.record()["remade"] == ["guitar"]
    assert [c["part"] for c in stand.calls()] == ["guitar", "bass", "guitar"]
    assert F.tempo_lines(song.parts["guitar"].chart) == F.tempo_lines(song.parts["bass"].chart)


# ------------------------------------------------------------------------------------------------------ the kept files

def test_a_second_call_answers_from_the_kept_files(stand):
    first = stand.make()
    told = []
    again = stand.make(on_part=lambda *a: told.append(a))
    assert len(stand.calls()) == 2 and not told
    assert all(p.cached for p in again.parts.values()) and again.beats_sha256 == first.beats_sha256
    assert {k: (p.chart, p.onsets, p.devices) for k, p in again.parts.items()} == \
           {k: (p.chart, p.onsets, p.devices) for k, p in first.parts.items()}


@pytest.mark.parametrize("name", ["notes.chart", "timing.json", "take.json"])
def test_a_damaged_kept_file_is_made_again(stand, name):
    stand.make()
    kept = stand.out / "bass_seed1" / name
    kept.write_text(kept.read_text(encoding="utf-8")[:-20], encoding="utf-8")
    song = stand.make()
    assert (song.parts["guitar"].cached, song.parts["bass"].cached) == (True, False) and len(stand.calls()) == 3


def test_another_song_is_made_again(stand):
    stand.make()
    stand.audio.write_bytes(b"RIFF another decode")
    assert not any(p.cached for p in stand.make().parts.values())


def test_another_seed_reuses_the_stems_and_the_beats(stand):
    first = stand.make()
    assert first.parts["guitar"].cached_stages == [] and first.parts["bass"].cached_stages == ["demucs", "timing"]
    other = stand.make(seed=1)
    assert len(stand.calls()) == 4 and [c["job"]["generation"]["resolved"]["seed"] for c in stand.calls()] == [1, 1, 2, 2]
    assert all(p.cached_stages == ["demucs", "timing"] and not p.cached for p in other.parts.values())
    assert other.beats_sha256 == first.beats_sha256 and other.record()["engine_seed"] == 2
    assert stand.make().parts["guitar"].cached                 # the first seed's files are still there


def _write(name, text):
    return lambda stand, monkeypatch: stand.write(name, text) or {}


def _other_program(stand, monkeypatch):
    """Another program under the same version, manifest and catalog, whose beats and notes are others."""
    stand.write(f"src3/{F.ENTRY}", ENGINE.replace("at += 60 /", "at += 61 /").replace("% 4} 0`", "% 4 + 1} 0`"))
    return {}


def _other_settings(stand, monkeypatch):
    other = json.loads(F.SETTINGS.read_text(encoding="utf-8"))
    for part in other["parts"].values():
        part["generation"]["resolved"]["temperature"] = 0.9
    path = stand.root / "settings.json"
    path.write_text(json.dumps(other), encoding="utf-8")
    monkeypatch.setattr(F, "SETTINGS", path)
    return {}


def _other_preload(stand, monkeypatch):
    path = stand.root / "preload.cjs"
    path.write_text(F.PRELOAD.read_text(encoding="utf-8") + "// another\n", encoding="utf-8")
    monkeypatch.setattr(F, "PRELOAD", path)
    return {}


def _other_manifest(stand, monkeypatch):
    path = stand.root / "src3/engine/manifest.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "note": "same engineVersion"}), encoding="utf-8")
    return {}


def _other_device(stand, monkeypatch):
    monkeypatch.setattr(F, "DEVICES", ("cpu", "webgpu"))
    stand.behave(device="webgpu", detector="md_beat_this_v1_onnx")
    monkeypatch.setattr(F, "_other_settings", lambda *a: None)   # the stand-in's stems still say "cpu"
    return {"device": "webgpu"}


CHANGES = {
    "program": _other_program, "a file it loads": _write("src3/shared/chartWriter.js", "// another"),
    **{f"a file not in the list, {name}": _write(f"src3/{name}", "// new")
       for name in ("engine/lib/onnx/added.mjs", "shared/added.js", "electron/added.cjs", "config/added.json")},
    "package.json": _write("src3/package.json", '{"type": "module"}'), "manifest": _other_manifest,
    "weights": _write("src3/engine/catalog.json", '{"components": ["other weights"]}'),
    "onnxruntime": _write("node_modules/onnxruntime-node/package.json", '{"version": "2.0.0", "main": "index.js"}'),
    **{name: _write(f"models3/{name}/manifest.json", '{"other": "model"}') for name in ("melsplit-1", "mel-80-1", "md-beat-1")},
    "settings": _other_settings, "preload": _other_preload, "device": _other_device, "threads": lambda *a: {"threads": 4}}


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES)
def test_another_install_or_device_reuses_nothing(stand, monkeypatch, change):
    stand.make()
    other = stand.make(**change(stand, monkeypatch))
    assert len(stand.calls()) == 4 and not any(p.cached for p in other.parts.values())
    assert other.parts["guitar"].cached_stages == []           # its own stems and beats too


def test_another_program_makes_its_own_chart_and_beats(stand, monkeypatch):
    first = stand.make()
    before = [first.beats_sha256, *(F.sha256(p.chart) for p in first.parts.values())]
    _other_program(stand, monkeypatch)
    other = stand.make()
    after = [other.beats_sha256, *(F.sha256(p.chart) for p in other.parts.values())]
    assert all(a != b for a, b in zip(before, after))
    assert other.record()["engineVersion"] == first.record()["engineVersion"]   # which would not have told them apart
    assert other.record()["install"] != first.record()["install"]


@pytest.mark.parametrize("part, folder", [("guitar", "f3-guitar-1"), ("bass", "f3-bass-1")])
def test_another_model_of_one_part_makes_that_part_again(stand, part, folder):
    stand.make()
    stand.write(f"models3/{folder}/manifest.json", '{"other": "model"}')
    song = stand.make()
    assert {k: p.cached for k, p in song.parts.items()} == {k: k != part for k in ("guitar", "bass")}
    assert song.parts[part].cached_stages == ["demucs", "timing"]   # which are not that model's


# ---------------------------------------------------------------------------------------- the files, and what is shipped

def test_the_built_package_holds_the_two_data_files(tmp_path):
    """The wheel setuptools builds from this source: an installed songcharter has no other copy of them."""
    source = tmp_path / "source"
    source.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE", "songcharter"):
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy(ROOT / name, source / name)
    r = subprocess.run([sys.executable, "-c", "import sys; from setuptools import build_meta as b; b.build_wheel(sys.argv[1])",
                        str(tmp_path)], cwd=source, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    [wheel] = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as z:
        for path in (F.SETTINGS, F.PRELOAD):
            assert z.read(f"songcharter/engines/{path.name}") == path.read_bytes()


def test_the_one_list_names_what_a_run_needs():
    both = F.needed()
    assert len(set(both)) == len(both) and all(n.split("/")[0] in ("src3", "models3", "node_modules") for n in both)
    assert {n.split("/")[1] for n in both if n.startswith("models3/")} == {"melsplit-1", "mel-80-1", "md-beat-1",
                                                                           "f3-guitar-1", "f3-bass-1"}
    program = {n.removeprefix("src3/") for n in both if n.startswith("src3/")}
    assert len(program) == 62 and {F.ENTRY, "package.json", "engine/lib/onnx/package.json",
                                    "engine/manifest.json", "engine/catalog.json"} <= program
    # the beat finder does not start on the processor without the graphics card's two (seen on the real engine)
    assert {"md_beat_core.onnx", "md_beat_core_cpu.onnx", "md_beat_frontend.onnx", "md_beat_frontend_cpu.onnx"} <= \
        {n.split("/")[-1] for n in both}
    assert set(F.needed(("drums",))) - set(both) == {f"models3/f3-drums-1/{n}" for n in F.PART_MODELS["drums"][1]}


def test_the_list_names_every_file_the_program_loads():
    """Follows the imports of the real program from its entry on ($SONGCHARTER_AUTOCHART): to run at a new commit."""
    app = Path(os.environ.get("SONGCHARTER_AUTOCHART") or F.REPO_INSTALL).resolve() / F.APP
    if not (app / F.ENTRY).is_file():
        pytest.skip("needs the new engine's program")
    found, todo = set(), [app / F.ENTRY]
    while todo:
        path = todo.pop()
        if path in found:
            continue
        found.add(path)
        text = path.read_text(encoding="utf-8")
        names = re.findall(r"""(?:\brequire\(|\bimport\(|\bfrom\s|\bimport\s)\s*["'](\.[^"']+)["']""", text)
        for name in names + re.findall(r"""__dirname,\s*["'](\w+\.[cm]?js)["']""", text):   # the last: a worker's file
            at = (path.parent / name).resolve()
            if at.is_dir():                                    # its package.json says which file it stands for
                found.add(at / "package.json")
                at /= json.loads((at / "package.json").read_text(encoding="utf-8"))["main"]
            todo += [p for p in (at, *(at.with_name(at.name + end) for end in (".cjs", ".js", ".json"))) if p.is_file()][:1]
    read = {f"{F.APP}/{n}" for n in ("package.json", "engine/manifest.json", "engine/catalog.json")}
    assert {f"{F.APP}/{p.relative_to(app).as_posix()}" for p in found} | read == set(F.APP_FILES)


@pytest.mark.parametrize("bad", [{"parts": ()}, {"parts": ("guitar", "guitar")}, {"parts": ("keys",)}, {"seed": -1},
                                 {"seed": True}, {"device": "cuda"}, {"threads": 0}])
def test_a_call_that_cannot_be_right_is_refused(stand, bad):
    with pytest.raises(ValueError):
        stand.make(**{"parts": ("guitar",), **bad})
    assert not stand.calls()
