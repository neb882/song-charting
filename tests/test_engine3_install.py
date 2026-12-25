"""The new engine's install (Fretformer 3 for guitar and bass, songcharter.runtime's last step): beside the engine charts
are made with, against stand-ins on a local server (small files under the real names). A fresh install and an update from
0.5.1; files that are gone, a line that is lost, a disk that is full: the install ends well all the same, names what is
missing and fetches only that at the next run; doctor names a damaged file. Then the lists, the licence texts, NOTICE.txt
and the figures install.sh shows, against the real pins. Nothing is downloaded from the internet."""
import errno
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_install import VERSION, Install, last, sparse, tree
from test_runtime import Server, listing, sha, zip_of

from songcharter import device, wsl
from songcharter import runtime as R
from songcharter.engines import autochart

ROOT = Path(__file__).resolve().parents[1]
MODELS = R.read_list(ROOT / R.MODELS3_LIST)
URLS3 = dict(R.MODELS3_URLS)
LICENCES = sorted(rel for rel in MODELS if rel.startswith("licenses/"))
READY = {"ready": True, "missing": []}
V2 = "/v2/fretformer-v2/manifest.json"
ONE = "f3-guitar-1/section_step.onnx"   # the file the tests take away


class PC:
    """A home folder, an app folder with lists of small stand-in files under the real names, a server that has them,
    and a person's own files (his library, his charts, the page's settings), which no install may touch."""

    def __init__(self, tmp: Path, server: Server, monkeypatch):
        self.home, self.app, self.server, self.said = tmp / "pc/.local/share/songcharter", tmp / "app", server, []
        self.person, self.engine = tmp / "pc", self.home / "runtime" / "autochart"
        manifest = b'{"model": 2}'
        catalog = {"components": [{"id": R.MODELS_COMPONENT, "files": [
            {"path": "fretformer-v2/manifest.json", "size": len(manifest), "sha256": sha(manifest), "source": "hub"}]}]}
        old = {"engine/bin/autochart-engine.cjs": b"engine 2", "engine/manifest.json": b'{"engineVersion": "two"}',
               "engine/catalog.json": json.dumps(catalog).encode()}
        self.models = {rel: f"stand-in for {rel}\n".encode() * 40 for rel in MODELS}
        self.program = {"engine/bin/autochart-engine.cjs": b"engine 3", "engine/manifest.json": b'{"engineVersion": "3"}',
                        "engine/catalog.json": b"{}", **{f"engine/{rel}": self.models[rel] for rel in LICENCES}}
        for name, files in ((R.ENGINE_LIST, old), (R.ENGINE3_LIST, self.program), (R.MODELS3_LIST, self.models)):
            path = self.app / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(listing({rel: (sha(d), len(d)) for rel, d in files.items()}), encoding="utf-8")
        for name in R.DRIVER_FILES:
            path = self.app / "eval" / "tools" / "autochart" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"{}")
        server.files.update({"/2.zip": zip_of(old), "/3.zip": zip_of(self.program), V2: manifest,
                             **{f"/m3/{rel}": d for rel, d in self.models.items() if rel not in LICENCES}})
        monkeypatch.setattr(R, "AUTOCHART_URLS", (server.url + "/2.zip",))
        monkeypatch.setattr(R, "AUTOCHART3_URLS", (server.url + "/3.zip",))
        monkeypatch.setattr(R, "MODELS_URLS", (server.url + "/v2",))
        monkeypatch.setattr(R, "MODELS3_URLS", {folder: (server.url + "/m3",) for folder in R.MODELS3_URLS})
        monkeypatch.setattr(R, "RETRY_PAUSE_S", 0.0)
        monkeypatch.setattr(wsl, "is_wsl", lambda: False)
        for name in ("SONGCHARTER_AUTOCHART_URL", "SONGCHARTER_AUTOCHART3_URL", "SONGCHARTER_OFFLINE"):
            monkeypatch.delenv(name, raising=False)
        fetch = R.fetch
        monkeypatch.setattr(R, "fetch", lambda *a, **kw: fetch(*a, pause=lambda s: None, **kw))
        # doctor without its look at this machine
        monkeypatch.setattr("songcharter.launch.environment", lambda runtime: {})
        monkeypatch.setattr(device, "report", lambda **kw: {"ok": True, "problems": [], "notes": []})
        for rel in ("ui.json", "library/a made-up song.json", "replaced/an earlier chart/notes.chart",
                    "../../../Clone Hero/Songs/A made-up song/notes.chart"):
            path = self.home / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"the person's own")

    def install(self, steps=("autochart", "autochart's models", "the new engine")) -> int:
        """`songcharter.runtime setup` with the steps the new engine stands on, then doctor; its exit status."""
        self.said.clear()
        self.server.requests.clear()

        def npm(cmd, cwd, **kw):
            package = Path(cwd) / "node_modules" / "onnxruntime-node"
            package.mkdir(parents=True)
            (package / "package.json").write_bytes(b"{}")
            return subprocess.CompletedProcess(cmd, 0)

        s = R.Setup(self.home, self.app, "cpu", "test", say=self.said.append, run=npm)
        return R.setup(s, [step for step in R.STEPS if step[0] in steps])

    def install_051(self) -> None:
        """What 0.5.1 left: its engine and models, and a runtime.json that knows nothing of a new engine."""
        assert self.install(("autochart", "autochart's models")) == 0
        record = {**self.runtime, "songcharter": "0.5.1"}
        del record["engine3"]
        R._write_json(R.runtime_file(self.home), record)

    @property
    def runtime(self) -> dict:
        return json.loads(R.runtime_file(self.home).read_text(encoding="utf-8"))

    @property
    def doctors_notes(self) -> list[str]:
        return json.loads((self.home / "doctor.json").read_text(encoding="utf-8"))["notes"]

    @property
    def asked(self) -> list[str]:
        return [path for path, _ in self.server.requests]

    def old_key(self) -> dict:
        """The older engine is ready to chart; what its takes are kept by."""
        return autochart.install_key(autochart.find_install(self.engine, node="node"))

    def whole(self) -> bool:
        """Every file of the new engine is there with its bytes, and nothing half made is."""
        held = {p.relative_to(self.engine / "models3").as_posix(): p.read_bytes()
                for p in (self.engine / "models3").rglob("*") if p.is_file()}
        return (held == self.models and not list(self.engine.glob("*.part"))
                and R.check_tree(self.engine / "src3", R.read_list(self.app / R.ENGINE3_LIST)) == [])

    def doctor(self, monkeypatch) -> list[str]:
        """What doctor finds of the new engine's files."""
        monkeypatch.setattr(R, "hub_pins", dict)
        return [x for x in R.bad_models(self.home) if "new engine" in x]


@pytest.fixture
def pc(tmp_path, monkeypatch):
    server = Server()
    yield PC(tmp_path, server, monkeypatch)
    server.httpd.shutdown()


# ------------------------------------------------------------------------------------------------ install and update

def test_a_fresh_install_has_both_engines(pc, monkeypatch):
    own = (pc.person / "Clone Hero", pc.home / "library", pc.home / "replaced", pc.home / "ui.json")
    mine = tree(*own)
    assert pc.install() == 0
    assert pc.whole() and pc.runtime["engine3"] == READY and pc.runtime["warnings"] == []
    assert pc.old_key()["engineVersion"] == "two" and pc.doctor(monkeypatch) == [] and pc.doctors_notes == []
    assert not any("warning" in line for line in pc.said)
    assert tree(*own) == mine
    before = tree(pc.engine)
    assert pc.install() == 0   # pasted again: nothing asked for, nothing written
    assert pc.asked == [] and tree(pc.engine) == before


def test_an_update_from_051_adds_the_new_engine_and_changes_nothing_else(pc):
    pc.install_051()
    key, before = pc.old_key(), tree(pc.person)
    assert pc.install() == 0
    assert pc.whole() and pc.runtime["engine3"] == READY and pc.old_key() == key
    after = tree(pc.person)
    new = {p for p in {*before, *after} if before.get(p) != after.get(p)
           and not p.startswith((str(pc.engine / "src3"), str(pc.engine / "models3")))}
    folders = {str(p) for p in (pc.engine, pc.home, pc.home / "runtime", pc.home / "runtime/state/downloads")}
    assert new - folders == {str(R.runtime_file(pc.home)), str(pc.home / "doctor.json")}
    assert "/2.zip" not in pc.asked and V2 not in pc.asked


def test_the_new_engine_is_the_last_step():
    """It may fail, so every other part is whole by then."""
    assert [name for name, _ in R.STEPS][-1] == "the new engine" and R.STEPS[-1][1] is R.step_engine3


# ------------------------------------------------------------------------------------------------ what goes wrong

def gone(pc):
    pc.server.status[f"/m3/{ONE}"] = 404


def all_gone(pc):
    pc.server.status.update({path: 404 for path in pc.server.files if path == "/3.zip" or path.startswith("/m3/")})


def changed(pc):
    pc.server.files[f"/m3/{ONE}"] = b"another file"


def line_lost(pc):   # half of this file comes, then nothing more, of it or of any file after it
    cuts = [len(pc.server.files[f"/m3/{ONE}"]) // 2]

    class Lost(dict):
        def get(self, path, default=None):   # the bytes after which Server closes this answer
            if path != f"/m3/{ONE}" and cuts[0]:
                return default
            cut, cuts[0] = cuts[0], 0
            return cut
    pc.server.every = Lost()


def server_down(pc):
    pc.server.status.update({path: 503 for path in pc.server.files if path.startswith("/m3/")})


@pytest.mark.parametrize("fault, words", [
    (gone, "publisher removed or changed"), (all_gone, "publisher removed or changed"),
    (changed, "publisher removed or changed"), (line_lost, "download did not finish"),
    (server_down, "download did not finish")])
@pytest.mark.parametrize("update", [False, True])
def test_an_install_without_the_whole_new_engine_ends_well(pc, monkeypatch, fault, words, update):
    """The install ends with exit 0 and the older engine ready; runtime.json, doctor's notes and the install's own
    lines name what is missing; doctor does not count it as damage; the next run fetches only what is missing."""
    if update:
        pc.install_051()
        key = pc.old_key()
    fault(pc)
    assert pc.install() == 0
    assert pc.old_key()["engineVersion"] == "two" and (not update or pc.old_key() == key)
    record = pc.runtime["engine3"]
    held = {rel for rel in pc.models if (pc.engine / "models3" / rel).is_file()}
    assert record["ready"] is False
    assert set(record["missing"]) == {f"models3/{rel}" for rel in set(pc.models) - held} | (
        {"src3 (it is not here)"} if fault is all_gone else set())
    assert fault is server_down or fault is all_gone or f"models3/{ONE}" in record["missing"]
    (warning,) = pc.runtime["warnings"]
    assert words in warning and 'charts your songs with "The one from 0.5"' in warning and "the guitar model" in warning, warning
    assert ("the program" in warning) is (fault is all_gone)
    assert pc.doctors_notes == [warning] and f"warning: {warning}" in pc.said
    assert not any("can no longer be installed" in line for line in pc.said)   # what a fatal one says
    assert pc.doctor(monkeypatch) == []
    # doctor again later, by itself: a note, not a problem
    monkeypatch.setenv("SONGCHARTER_HOME", str(pc.home))
    monkeypatch.setattr(R, "bad_models", lambda home: [])
    problems, notes = device.findings({"components": {"models": device._models()}})
    assert warning in notes and not any("model files" in p for p in problems)
    # the next run, with the files back
    pc.server.status.clear()
    pc.server.every = {}
    pc.server.files[f"/m3/{ONE}"] = pc.models[ONE]
    assert pc.install() == 0
    assert pc.whole() and pc.runtime["engine3"] == READY and pc.runtime["warnings"] == [] == pc.doctors_notes
    wanted = {f"/m3/{rel}" for rel in set(pc.models) - held if rel not in LICENCES}
    assert sorted(pc.asked) == sorted(wanted | ({"/3.zip"} if fault is all_gone else set()))
    if fault is line_lost:   # and that one from where it stopped
        assert (f"/m3/{ONE}", f"bytes={len(pc.models[ONE]) // 2}-") in pc.server.requests


def test_offline_the_install_ends_well_too(pc, monkeypatch):
    pc.install_051()
    monkeypatch.setenv("SONGCHARTER_OFFLINE", "1")
    assert pc.install() == 0 and pc.asked == []
    assert pc.runtime["engine3"]["missing"][0] == "src3 (it is not here)" and len(pc.runtime["warnings"]) == 1


class Checkout:
    """eval/tools/autochart/setup.sh in a checkout, for people who build from the repository: a stand-in npm, and git with
    a small repository in the older engine's place. The new engine's models are there already (their hosts are constants),
    its program is not."""

    def __init__(self, pc: PC, tmp: Path):
        self.pc, self.bin, self.log = pc, tmp / "bin", tmp / "commands"
        self.engine = pc.engine = pc.app / "eval" / "tools" / "autochart"
        (pc.app / "songcharter").symlink_to(ROOT / "songcharter")
        for rel, data in pc.models.items():
            if rel not in LICENCES:
                (self.engine / "models3" / rel).parent.mkdir(parents=True, exist_ok=True)
                (self.engine / "models3" / rel).write_bytes(data)
        modules = self.engine / "node_modules"
        self.marker = modules / ".setup-lock.json"
        self.binding = modules / "onnxruntime-node/bin/napi-v6/linux/x64/onnxruntime_binding.node"
        self.provider = self.binding.with_name("libonnxruntime_providers_cuda.so")
        self.old = tmp / "the older engine"
        self.git("init", "-q", str(self.old))
        (self.old / "engine.txt").write_text("the pinned one")
        self.git("-C", str(self.old), "add", ".")
        self.git("-C", str(self.old), "commit", "-qm", "pinned")
        commit = self.git("-C", str(self.old), "rev-parse", "HEAD")
        (self.old / "engine.txt").write_text("a later one")
        self.git("-C", str(self.old), "commit", "-qam", "later")
        script, n = re.subn(r"(?m)^COMMIT=.*$", f"COMMIT={commit}",
                            (ROOT / "eval/tools/autochart/setup.sh").read_text(encoding="utf-8"))
        assert n == 1
        (self.engine / "setup.sh").write_text(script, encoding="utf-8")
        self.stand_in(self.engine / "fetch_models.sh", 'echo "fetch_models" >> "$LOG"; [ "$MODELS" != fail ]')
        # npm ci: node_modules is emptied, then filled; NPM=fails stops it half way, NPM=skips leaves the provider out
        self.stand_in(self.bin / "npm", f'''echo "npm $1" >> "$LOG"
rm -rf node_modules; mkdir -p "{self.binding.parent.relative_to(self.engine)}"
[ "$NPM" != fails ] || exit 1
echo binding > "{self.binding.relative_to(self.engine)}"
[ "$NPM" = skips ] || echo provider > "{self.provider.relative_to(self.engine)}"''')
        # git: a clone comes from the stand-in; CLONE=killed ends it and setup.sh outright, as a power cut would
        self.stand_in(self.bin / "git", f'''[ "$1" = clone ] || exec "{shutil.which("git")}" "$@"
echo "git clone" >> "$LOG"
[ "$CLONE" != killed ] || {{ "{shutil.which("git")}" init -q "$3"; kill -9 "$PPID"; exit 1; }}
exec "{shutil.which("git")}" clone -q "{self.old}" "$3"''')

    @staticmethod
    def git(*args: str) -> str:
        return subprocess.run(["git", "-c", "user.name=somebody", "-c", "user.email=somebody@example.com", *args],
                              capture_output=True, text=True, check=True).stdout.strip()

    @staticmethod
    def stand_in(path: Path, body: str) -> None:
        path.parent.mkdir(exist_ok=True)
        path.write_text("#!/bin/bash\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)

    def setup(self, *which: str, **env: str) -> subprocess.CompletedProcess:
        self.pc.server.requests.clear()
        self.log.write_text("")
        return subprocess.run(["bash", str(self.engine / "setup.sh"), *which], capture_output=True, text=True, timeout=60,
                              env={**os.environ, "SONGCHARTER_AUTOCHART3_URL": self.pc.server.url + "/3.zip",
                                   "PYTHONDONTWRITEBYTECODE": "1", "PATH": f"{self.bin}:{os.environ['PATH']}",
                                   "LOG": str(self.log), "NPM": "", "CLONE": "", "MODELS": "", **env})

    @property
    def ran(self) -> list[str]:
        return self.log.read_text().splitlines()

    def older(self) -> bool:
        """The older engine is there at its pinned commit, and nothing half made is."""
        return ((self.engine / "src" / "engine.txt").read_text() == "the pinned one"
                and not (self.engine / "src.part").exists())


@pytest.fixture
def checkout(pc, tmp_path):
    return Checkout(pc, tmp_path)


def test_a_checkouts_setup_sh_makes_the_same_engine(pc, checkout):
    """The program and the models an install has, in the folder songcharter looks in there. Run again it fetches nothing;
    with a file damaged it does not say ok."""
    done = checkout.setup("fretformer3")
    assert done.returncode == 0 and "ok: Fretformer 3" in done.stdout, done.stderr
    assert pc.whole() and pc.asked == ["/3.zip"] and checkout.ran == ["npm ci"]
    assert not (checkout.engine / "src").exists()
    assert checkout.setup("fretformer3").returncode == 0 and pc.asked == checkout.ran == []
    (checkout.engine / "models3" / ONE).write_bytes(b"half")
    lost = checkout.setup("fretformer3", SONGCHARTER_OFFLINE="1")
    assert lost.returncode == 1 and "Fretformer 3 is not whole" in lost.stderr and "setup ok" not in lost.stdout


def test_a_checkouts_setup_sh_makes_both_engines_unless_one_is_named(pc, checkout):
    """README's own line names none."""
    done = checkout.setup()
    assert done.returncode == 0 and "setup ok" in done.stdout, done.stderr
    assert pc.whole() and checkout.older() and sorted(checkout.ran) == ["fetch_models", "git clone", "npm ci"]
    again = checkout.setup()
    assert again.returncode == 0 and pc.asked == [] and checkout.ran == ["fetch_models"]   # it checks its own files
    shutil.rmtree(checkout.engine / "src3")
    assert checkout.setup("fretformer2").returncode == 0 and not (checkout.engine / "src3").exists()


def test_a_checkouts_setup_sh_runs_again_after_a_clone_that_was_killed(pc, checkout):
    """The older engine's clone, killed outright, never passes for whole, and never keeps the new engine away. `src` as
    an earlier setup.sh could leave it is made again too."""
    checkout.git("init", "-q", str(checkout.engine / "src"))
    killed = checkout.setup(CLONE="killed")
    assert killed.returncode == -9 and "git clone" in checkout.ran and "ok: Fretformer 3" in killed.stdout
    done = checkout.setup()
    assert done.returncode == 0 and "setup ok" in done.stdout, done.stderr
    assert checkout.older() and pc.whole()
    shutil.rmtree(checkout.engine / "src")
    assert checkout.setup(CLONE="killed").returncode == -9 and not (checkout.engine / "src").exists()
    assert checkout.setup().returncode == 0 and checkout.older()


def test_a_checkouts_setup_sh_runs_npm_until_it_finished(checkout):
    """A failed npm ci stops setup.sh and is not taken for finished; nor is a folder without the marker, with another
    lock's, or without the library that both engines load."""
    failed = checkout.setup("fretformer3", NPM="fails")
    assert failed.returncode != 0 and "setup ok" not in failed.stdout and not checkout.marker.exists()
    assert checkout.setup("fretformer3").returncode == 0 and checkout.ran == ["npm ci"]
    for spoil in (checkout.marker.unlink, lambda: checkout.marker.write_text("another lock"), checkout.binding.unlink):
        spoil()
        assert checkout.setup("fretformer3").returncode == 0 and checkout.ran == ["npm ci"]
        assert checkout.binding.exists() and checkout.setup("fretformer3").returncode == 0 and checkout.ran == []


def test_a_checkouts_setup_sh_leaves_a_working_folder_alone_without_the_cuda_provider(checkout):
    """onnxruntime-node's installer ends well without its CUDA provider. That is said in one line, with how to fetch it, and
    the next run empties nothing: without a network, npm ci would leave neither engine."""
    note = "note: no CUDA provider"
    first = checkout.setup(NPM="skips")
    assert first.returncode == 0 and checkout.ran.count("npm ci") == 1 and first.stdout.count(note) == 1
    again = checkout.setup(NPM="fails")
    assert again.returncode == 0 and "npm ci" not in checkout.ran and checkout.binding.exists(), again.stderr
    [line] = [x for x in again.stdout.splitlines() if x.startswith(note)]
    assert line.endswith(f'(cd "{checkout.engine}" && npm rebuild onnxruntime-node)')
    checkout.provider.write_text("provider")
    assert note not in checkout.setup(NPM="fails").stdout


def test_a_checkouts_setup_sh_puts_the_older_engine_back_at_its_commit(checkout):
    """A src/ that holds the pinned commit but stands at another one would chart with the wrong program."""
    assert checkout.setup("fretformer2").returncode == 0
    src = str(checkout.engine / "src")
    pinned = checkout.git("-C", src, "rev-parse", "HEAD")
    checkout.git("-C", src, "checkout", "-q", "origin/HEAD")
    assert not checkout.older()
    done = checkout.setup("fretformer2")
    assert done.returncode == 0 and "git clone" not in checkout.ran, done.stderr
    assert checkout.older() and checkout.git("-C", src, "rev-parse", "HEAD") == pinned


def test_a_checkouts_setup_sh_is_not_ok_without_the_older_engines_models(checkout):
    failed = checkout.setup(MODELS="fail")
    assert "fetch_models" in checkout.ran and failed.returncode != 0 and "setup ok" not in failed.stdout


@pytest.mark.parametrize("short, in_wsl", [("the disk", False), ("the disk", True), ("drive C:", True)])
def test_a_nearly_full_disk_is_left_alone(pc, monkeypatch, tmp_path, short, in_wsl):
    """1 GB stays free. install.sh has checked the disk by then, but it may have filled since: a download that took the
    last of it would take runtime.json, and so the whole install, with it. In WSL drive C: counts too, as WSL's own disk
    grows on it and shows far more free than C: has."""
    size, c = sum(len(d) for d in pc.models.values()), tmp_path / "c"
    c.mkdir()
    monkeypatch.setattr(wsl, "MNT_C", c)
    monkeypatch.setattr(wsl, "is_wsl", lambda: in_wsl)
    free = {"the disk": 10 ** 12, "drive C:": 10 ** 12}
    monkeypatch.setattr(shutil, "disk_usage",
                        lambda path: SimpleNamespace(free=free["drive C:" if Path(path) == c else "the disk"]))
    free[short] = 10 ** 9 + size - 1
    assert pc.install() == 0
    assert not [path for path in pc.asked if path.startswith("/m3/")] and pc.old_key()["engineVersion"] == "two"
    assert f"because {short} is nearly full. Free some space" in pc.runtime["warnings"][0]
    free[short] += 1
    assert pc.install() == 0 and pc.whole()


def test_outside_wsl_or_without_drive_c_only_the_own_disk_counts(pc, monkeypatch, tmp_path):
    """A /mnt/c that is not Windows' drive says nothing, and a C: that is not there or cannot be read stops nothing."""
    monkeypatch.setattr(wsl, "MNT_C", tmp_path)

    def usage(path):
        if Path(path) == tmp_path:
            raise OSError(errno.EIO, "Input/output error")
        return SimpleNamespace(free=10 ** 12)
    monkeypatch.setattr(shutil, "disk_usage", usage)
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    assert pc.install() == 0 and pc.whole()
    monkeypatch.setattr(shutil, "disk_usage",
                        lambda path: SimpleNamespace(free=0 if Path(path) == tmp_path else 10 ** 12))
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    shutil.rmtree(pc.engine / "models3")
    assert pc.install() == 0 and pc.whole()
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    monkeypatch.setattr(wsl, "MNT_C", tmp_path / "no drive")
    shutil.rmtree(pc.engine / "models3")
    assert pc.install() == 0 and pc.whole()


def renaming(monkeypatch, pc, code):   # a downloaded model cannot be put in its place
    replace = os.replace

    def failing(src, dest):
        if Path(dest) == pc.engine / "models3" / ONE:
            raise OSError(code, os.strerror(code), str(src), None, str(dest))
        return replace(src, dest)
    monkeypatch.setattr(os, "replace", failing)


def writing(monkeypatch, pc, code):   # its bytes cannot be written while it downloads
    class Full:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *e):
            self.f.close()

        def write(self, data):
            raise OSError(code, os.strerror(code))
    part = str(pc.engine / "models3" / ONE) + ".part"
    monkeypatch.setattr(R, "open", lambda path, *a: Full(open(path, *a)) if str(path) == part else open(path, *a),
                        raising=False)


def unpacking(monkeypatch, pc, code):   # the program cannot be unpacked
    def failing(archive, dest):
        if Path(dest).name == "src3.part":
            raise OSError(code, os.strerror(code), str(dest))
        return extract(archive, dest)
    extract = R.extract_zip
    monkeypatch.setattr(R, "extract_zip", failing)


def reading(monkeypatch, pc, code):   # a model that is there cannot be read, to check it or to say what is missing
    path, sha256 = pc.engine / "models3" / ONE, R.file_sha256
    path.parent.mkdir(parents=True)
    path.write_bytes(pc.models[ONE])

    def failing(p):
        if Path(p) == path:
            raise OSError(code, os.strerror(code), str(p))
        return sha256(p)
    monkeypatch.setattr(R, "file_sha256", failing)
    renaming(monkeypatch, pc, code)


def reading_the_program(monkeypatch, pc, code):   # the same, for a file of the program
    path, sha256 = pc.engine / "src3" / "engine" / "catalog.json", R.file_sha256
    for rel, data in pc.program.items():
        (pc.engine / "src3" / rel).parent.mkdir(parents=True, exist_ok=True)
        (pc.engine / "src3" / rel).write_bytes(data)

    def failing(p):
        if Path(p) == path:
            raise OSError(code, os.strerror(code), str(p))
        return sha256(p)
    monkeypatch.setattr(R, "file_sha256", failing)


@pytest.mark.parametrize("where", [renaming, writing, unpacking, reading, reading_the_program])
@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EACCES, errno.EROFS, errno.EIO])
def test_a_fault_of_this_pcs_own_disk_ends_well_and_is_called_that(pc, where, code):
    """Not a failed install, and not "the download did not finish": pasting the line again alone would not help. With
    the fault away, the next run makes the new engine whole."""
    with pytest.MonkeyPatch.context() as m:
        where(m, pc, code)
        assert pc.install() == 0
        (warning,) = pc.runtime["warnings"]
        assert pc.runtime["engine3"]["ready"] is False and pc.old_key()["engineVersion"] == "two"
        program = where in (unpacking, reading_the_program)
        assert ("the program" in warning) is program
        assert program or f"models3/{ONE}" in pc.runtime["engine3"]["missing"]
        if code == errno.ENOSPC:
            assert "because the disk is nearly full. Free some space" in warning
        else:
            assert f"because this PC could not read or save a file ({os.strerror(code)}). Restart the PC" in warning
        assert "download did not finish" not in warning and str(pc.home) not in warning
    assert pc.install() == 0 and pc.whole() and pc.runtime["warnings"] == []


def test_a_lost_line_is_not_called_the_pcs_disk(tmp_path):
    """The network's errors are OSErrors too, and OpenSSL numbers its own as the system numbers a disk's."""
    import ssl
    import urllib.error
    for lost in (ssl.SSLError(errno.EIO, "a cut"), ConnectionResetError(errno.ECONNRESET, "reset"),
                 TimeoutError("slow"), urllib.error.URLError(PermissionError(errno.EACCES, "a firewall")),
                 ValueError("another")):
        failed = R.StepFailed("could not download")
        failed.__cause__ = lost
        assert "download did not finish" in R.engine3_lost(["models3/" + ONE], failed), lost


def test_a_bug_in_the_step_is_not_called_a_lost_download(pc, monkeypatch, capsys):
    """songcharter's own mistake ends the install as one, with its traceback and exit 3."""
    pc.install_051()
    before = pc.runtime

    def bug(*a, **kw):
        raise RuntimeError("a made-up bug")
    monkeypatch.setattr(R, "fetch", bug)
    monkeypatch.setattr(R, "STEPS", [R.STEPS[-1]])
    assert R.main(["setup", "--home", str(pc.home), "--app", str(pc.app), "--lane", "cpu"]) == 3
    err = capsys.readouterr().err
    assert "RuntimeError: a made-up bug" in err and "an internal error (a bug" in err and pc.runtime == before


@pytest.mark.parametrize("rel, name", [
    (f"models3/{ONE}", "guitar model (section_step.onnx)"), ("models3/f3-bass-1/manifest.json", "bass model (manifest.json)"),
    ("models3/md-beat-1/md_beat_mel.onnx", "beat model (md_beat_mel.onnx)"),
    ("models3/melsplit-1/melsplit.onnx", "model that separates the instruments (melsplit.onnx)"),
    ("models3/licenses/cc-by-nc-4.0.txt", "licence texts (cc-by-nc-4.0.txt)"),
    ("src3/engine/catalog.json", "program")])
@pytest.mark.parametrize("damage", ["deleted", "cut short", "one byte changed"])
def test_a_deleted_or_damaged_file_is_named_and_put_back(pc, monkeypatch, rel, name, damage):
    assert pc.install() == 0
    key, path = pc.old_key(), pc.engine / rel
    data = path.read_bytes()
    if damage == "deleted":
        path.unlink()
    else:
        path.write_bytes(data[:-1] + (b"" if damage == "cut short" else bytes([data[-1] ^ 1])))
    assert pc.doctor(monkeypatch) == [f"the new engine's {name}"]
    said = []
    assert R.check(pc.home, said.append, [R.STEPS[-1]]) == 2 and said[0].startswith("the new engine: FAILED: ")
    assert pc.install() == 0
    assert pc.whole() and pc.doctor(monkeypatch) == [] and pc.old_key() == key
    assert pc.asked == ([] if "licenses" in rel else ["/3.zip"] if rel.startswith("src3") else
                        ["/m3/" + rel.removeprefix("models3/")])
    assert R.check(pc.home, said.append, [R.STEPS[-1]]) == 0


def test_doctor_counts_a_deleted_folder_once_and_leaves_an_older_install_alone(pc, monkeypatch):
    pc.install_051()
    assert pc.doctor(monkeypatch) == []   # never installed: not missing
    assert pc.install() == 0
    shutil.rmtree(pc.engine / "models3" / "f3-guitar-1")
    assert pc.doctor(monkeypatch) == ["the new engine's guitar model (11 files)"]


# ------------------------------------------------------------------------------------------------ the disk, in install.sh

NEW_BYTES = sum(size for name in (R.ENGINE3_LIST, R.MODELS3_LIST) for _, size in R.read_list(ROOT / name).values())


def install_sh(function: str) -> float:
    out = subprocess.run(["bash", "-c", f'source "{ROOT}/packaging/linux/install.sh"; {function}'], check=True,
                         capture_output=True, text=True).stdout
    return float(out)


def test_the_space_and_download_figures_are_the_files():
    """What a lane needs, and what it downloads, as install.sh says before it asks: with the new engine's real sizes."""
    installed, work, before = 2.8, 5, {"cpu": 8, "cu126": 15, "cu132": 15}   # 0.5.1's figures, without the new engine
    assert 1.01 < NEW_BYTES / 1e9 < 1.02
    assert install_sh("need_gb cpu") >= installed + work + NEW_BYTES / 1e9
    for lane, gb in before.items():
        assert abs(install_sh(f"need_gb {lane}") - gb - NEW_BYTES / 1e9) < 0.1, lane   # rounded figures
    assert abs(install_sh("echo $REST_GB") - 1 - NEW_BYTES / 1e9) < 0.1


def test_an_update_with_too_little_disk_stops_before_it_changes_anything(tmp_path):
    """The room 0.5.1 needed is there, but not the new engine's: the update stops in step 3, 0.5.1 as it was."""
    i = Install(tmp_path)
    assert i.run("--from", str(i.dist)).returncode == 0
    sparse(i.share / "runtime" / "autochart" / "models" / "m.onnx", 3)
    (i.share / "library").mkdir()
    (i.share / "library" / "a made-up song.json").write_text("{}", encoding="utf-8")
    before = tree(i.home)
    i.release("0.0.2")

    def free(gigabytes: float) -> subprocess.CompletedProcess:
        (i.fake / "bin" / "df").write_text(f"#!/bin/sh\nprintf 'Avail\\n{int(gigabytes * 1e9)}\\n'\n", encoding="utf-8")
        return i.run("--from", str(i.dist))

    p = free(5.9)
    assert p.returncode == 2 and "not enough free disk: lane cpu needs about 9 GB, of which 3.0 GB is here" in last(p)
    assert "== [6/10]" not in p.stdout and tree(i.home) == before
    assert free(6.1).returncode == 0 and [x.name for x in (i.share / "app").iterdir()] == ["0.0.2"]


@pytest.mark.parametrize("lane, installed", [("cu132", 7.4), ("cpu", 2.8)])   # as measured: docs/reports/release-gate.md, CI
def test_the_owners_sheet_asks_for_the_room_the_installer_wants(tmp_path, lane, installed):
    """0.6.0 over 0.5.1 with the room that the owner's sheet names is not refused, and leaves what the page wants free
    before it charts; with too little, the installer says what the sheet quotes, and nothing is changed (break: the
    sheet's 2 GB, the download alone). The size it announces is the sheet's too. This test goes when the sheet does."""
    sheet = " ".join((ROOT / "docs/work-orders/new-engine-pc-check.md").read_text(encoding="utf-8").split())
    [room] = {int(gb) for gb in re.findall(r"about (\d+) GB free", sheet)}
    download = int(re.search(r"it should download about (\d+) GB", sheet)[1])
    i = Install(tmp_path)

    def update(gigabytes: float) -> subprocess.CompletedProcess:
        (i.fake / "bin" / "df").write_text(f"#!/bin/sh\nprintf 'Avail\\n{int(gigabytes * 1e9)}\\n'\n", encoding="utf-8")
        return i.run("--from", str(i.dist), "--lane", lane)

    assert update(100).returncode == 0
    sparse(i.share / "runtime" / "autochart" / "models" / "m.onnx", installed)
    i.release("0.0.2")
    p = update(install_sh(f"need_gb {lane}") - installed - 0.1)
    assert p.returncode == 2 and "not enough free disk" in last(p) and "`not enough free disk`: nothing was changed" in sheet
    assert [x.name for x in (i.share / "app").iterdir()] == [VERSION]
    p = update(room)
    assert p.returncode == 0, p.stderr
    assert [x.name for x in (i.share / "app").iterdir()] == ["0.0.2"]
    assert room - download >= device.MIN_FREE / 1e9
    if lane != "cpu":
        low, high = map(int, re.search(r"whole install \((\d+) to (\d+) GB with an NVIDIA card\)", sheet).groups())
        assert low <= float(re.search(r"^about ([\d.]+) GB: ", p.stdout, re.M)[1]) <= high


def test_the_sheets_commands_print_no_names(tmp_path):
    """What a session on the owner's PC sends back holds no title, file or account name, so the commands of rows 0, 1 and 4
    print none. On what doctor, the installer and a chart write, with made-up names. This test goes
    when the sheet does."""
    rows = {row[2]: re.findall(r"`([^`]+)`", row.split(" | ")[2].replace("\\|", "|"))
            for row in (ROOT / "docs/work-orders/new-engine-pc-check.md").read_text(encoding="utf-8").splitlines()
            if re.match(r"\| \d ", row)}
    share, bin_ = tmp_path / "somebody" / "share", tmp_path / "bin"
    for folder in ("logs", "runtime/autochart/src3", "runtime/autochart/models3"):
        (share / folder).mkdir(parents=True)
    bin_.mkdir()
    lines = device.summary({
        "songcharter": "0.6.0", "build": "abcdef0123", "python": {"version": "3.12", "executable": "/home/me/python"},
        "wsl": {"documents": {"windows": r"C:\Users\<name>\Documents"}, "windows_build": "10.0"},
        "new_engine": {"ready": True}, "problems": ["somebody's disk is full"]})
    (bin_ / "songcharter").write_text("#!/bin/sh\ncat <<'END'\n" + "\n".join([*lines, "doctor: 1 problem"]) + "\nEND\n")
    (bin_ / "songcharter").chmod(0o755)
    (share / "logs/install-1.log").write_text("lane cpu needs about 12 GB (unpacked)\nfree: 90 GB in /home/me\n"
                                              "about 2.8 GB: the Python packages\nContinue? [Y/n] \n")
    (share / "logs/job-1.log").write_text(
        "[1/7] decode: First Song, 1.0 s.mp3\n[1/7] decode: 240.96 s of audio in decode.wav (cached), 2.4 s\n"
        "[6/7] assemble: gate OK (0 errors), /home/me/library/Somebody - First Song, 39.4 s\n")

    def said(row: str, command: str) -> list[str]:
        [line] = [x for x in rows[row] if x.startswith(command)]
        return subprocess.run(["bash", "-c", line], capture_output=True, text=True, check=True, cwd=tmp_path,
                              env={**os.environ, "H": str(share), "PATH": f"{bin_}:{os.environ['PATH']}"}).stdout.splitlines()
    assert said("0", "songcharter doctor |") == ["build: abcdef0123", "the new engine: ready", "doctor: 1 problem"]
    assert said("4", "sed ") == ["[1/7] decode 2.4 s", "[6/7] assemble 39.4 s"]
    assert [x.split("\t")[1] for x in said("1", "(cd $H/runtime/autochart ")] == ["src3", "models3"]
    assert said("1", "grep ") == ["lane cpu needs about 12 GB (unpacked)", "about 2.8 GB: the Python packages"]
    assert not any(x.startswith("du ") for x in rows["1"]) and "; (cd $H && du -sm runtime)" in rows["1"][0]


# ------------------------------------------------------------------------------------------------ the pins, the licences

def test_the_lists_are_the_engines_catalogue():
    """What the real lists hold: each file from the repository the engine's own catalogue names (the list's comments, by
    make_engine_list.py), the models of guitar and bass only, with the beat finder's
    two files for a graphics card, without which the engine takes it for missing on the processor too."""
    text = (ROOT / R.MODELS3_LIST).read_text(encoding="utf-8")
    repos = {folder: f"https://huggingface.co/{hub}/resolve/{revision}"
             for hub, revision, names in re.findall(r"^# (Dvaro/[\w-]+)@([0-9a-f]{40}): (.+)$", text, re.M)
             for folder in names.split()}
    assert {folder: (url,) for folder, url in repos.items()} == R.MODELS3_URLS
    assert {rel.split("/")[0] for rel in MODELS} == {*R.MODELS3_URLS, "licenses"} == {*R.ENGINE3_NAMES} - {"src3"}
    assert sum(size for _, size in MODELS.values()) == 998_456_081 and len(MODELS) == 33
    assert not any("drums" in rel or "vocals" in rel for rel in MODELS)
    assert {rel for rel in MODELS if rel.startswith("md-beat-1/")} == {f"md-beat-1/{n}" for n in (
        "manifest.json", "md_beat_core.onnx", "md_beat_core_cpu.onnx", "md_beat_frontend.onnx",
        "md_beat_frontend_cpu.onnx", "md_beat_mel.onnx")}
    program = R.read_list(ROOT / R.ENGINE3_LIST)
    assert len(program) == 715 and f"autochart {R.AUTOCHART3_COMMIT}:" in (ROOT / R.ENGINE3_LIST).read_text("utf-8")
    assert {rel: program[f"engine/{rel}"] for rel in LICENCES} == {rel: MODELS[rel] for rel in LICENCES}
    assert not any(rel.lower().endswith((".onnx", ".npz")) for rel in program)   # no weights but the ones above
    assert f"autochart {R.AUTOCHART_COMMIT}:" in (ROOT / R.ENGINE_LIST).read_text("utf-8")   # the older engine's stays


def test_the_module_that_runs_the_engine_needs_nothing_the_install_leaves_out():
    """fretformer3.py's needed() says which files a run needs, relative to the engine folder: each is one the install
    puts there. The module is another order's: whichever lands second makes this run."""
    engine = pytest.importorskip("songcharter.engines.fretformer3", reason="the module has not landed yet")
    installed = {"src3/" + rel for rel in R.read_list(ROOT / R.ENGINE3_LIST)} | {"models3/" + rel for rel in MODELS}
    needed = {str(rel) for rel in engine.needed() if str(rel).startswith(("src3/", "models3/"))}
    assert needed and needed <= installed, sorted(needed - installed)


def test_the_licence_texts_are_installed_and_notice_names_every_new_model(pc):
    assert pc.install() == 0
    assert [f"licenses/{p.name}" for p in sorted((pc.engine / "models3" / "licenses").iterdir())] == LICENCES
    assert [Path(rel).name for rel in LICENCES] == [
        "beat-this-mit.txt", "cc-by-nc-4.0.txt", "fretformer-3-model-license-1.0.txt", "fretformer-3-notice.txt",
        "model-components-attribution.txt", "msst-mit.txt"]
    notice = (ROOT / "packaging" / "NOTICE.txt").read_text(encoding="utf-8")
    blocks = [" ".join(block.split()) for block in notice.split("\n\n")]
    terms = {"f3-guitar-1": ["Fretformer 3 Model License, version 1.0", "non-commercial use only"],
             "f3-bass-1": ["Fretformer 3 Model License, version 1.0", "non-commercial use only"],
             "mel-80-1": ["Fretformer 3 Model License, version 1.0", "non-commercial use only"],
             "melsplit-1": ["Fretformer 3 Model License 1.0", '"whose original license is unknown"', "MIT"],
             "md-beat-1": ["CC BY-NC 4.0", "non-commercial use", "what the model predicts"]}
    assert set(terms) == set(URLS3)
    for model, words in terms.items():
        (block,) = [b for b in blocks if f"({model})" in b]
        for word in (*words, "Licence:", "How:"):
            assert word in block, (model, word)
    whole = " ".join(notice.split())
    assert "Built with Autochart: https://github.com/dvar0/autochart" in whole
    assert "The charts you make are yours. A chart whose beats come from md_beat_this (one made with Fretformer 3) is " \
        "for non-commercial use only" in whole
    assert f"at {R.AUTOCHART3_COMMIT[:7]} " in whole and R.ENGINE3_LIST in whole
    for urls in set(URLS3.values()):
        hub, revision = re.search(r"co/(Dvaro/[\w-]+)/resolve/(\w{8})", urls[0]).groups()
        assert f"{hub} at {revision}" in whole
    for rel in LICENCES:
        assert Path(rel).name in whole, rel
