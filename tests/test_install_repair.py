"""An install that repairs itself (order 9, part B): install.sh's sync_env with the real uv on a small made-up project
(wheels made here, an index on 127.0.0.1 that is then shut down, a cache of the test's own), broken as an install
closed while uv links its packages leaves it. Then runtime.damaged_packages alone. The whole install is killed and
pasted again in CI (packaging/ci/linux.d/30-install.sh)."""
import base64
import hashlib
import io
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from test_runtime import Server

from songcharter import runtime as R

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "packaging" / "linux" / "install.sh"
UV = shutil.which("uv")
FILES = 300   # in the big package


def wheel(name: str, version: str, files: dict[str, bytes]) -> bytes:
    info, rows, buf = f"{name}-{version}.dist-info", [], io.BytesIO()
    meta = {f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n".encode(),
            f"{info}/WHEEL": b"Wheel-Version: 1.0\nGenerator: made up\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            f"{info}/entry_points.txt": f"[console_scripts]\n{name} = {name}:main\n".encode()}
    with zipfile.ZipFile(buf, "w") as z:
        for path, data in {**files, **meta}.items():
            z.writestr(path, data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            rows.append(f"{path},sha256={digest},{len(data)}")
        z.writestr(f"{info}/RECORD", "\n".join([*rows, f"{info}/RECORD,,", ""]))
    return buf.getvalue()


def packages(version: str) -> dict[str, dict[str, bytes]]:
    """A package of many files, as torch is, and two that bring the same path with other sizes, as real ones do."""
    return {"bigpkg": {"bigpkg/__init__.py": b"def main(): print('big')\n",
                       **{f"bigpkg/d{i % 9}/f{i}.py": f"x = {i}  # {version}\n".encode() for i in range(FILES)}},
            "one": {"one/__init__.py": f"# {version}\n".encode(), "tests/__init__.py": b""},
            "two": {"two/__init__.py": f"# {version}\n".encode(), "tests/__init__.py": b"# two's\n"}}


class Project:
    """The project at version 1.0 and at 2.0, each locked, and sync_env of it. uv is the real one behind a stand-in
    that drops the pinned Python (install.sh's --managed-python would download one) and logs its arguments."""

    def __init__(self, tmp: Path, server: Server):
        self.tmp, self.server, self.env = tmp, server, tmp / "env"
        for version in ("1.0", "2.0"):
            for name, files in packages(version).items():
                server.files[f"/simple/{name}/{name}-{version}-py3-none-any.whl"] = wheel(name, version, files)
        for name in packages("1.0"):
            server.files[f"/simple/{name}/"] = "".join(
                f'<a href="{name}-{v}-py3-none-any.whl">{name}-{v}-py3-none-any.whl</a>' for v in ("1.0", "2.0")).encode()
        (tmp / "bin").mkdir()
        (tmp / "bin" / "uv").write_text(f"""#!/bin/bash
args=()
while [ $# -gt 0 ]; do
  case $1 in --managed-python) shift ;; --python) shift 2 ;; *) args+=("$1"); shift ;; esac
done
echo "${{args[*]}}" >>"{tmp}/uv.log"
e=$UV_PROJECT_ENVIRONMENT   # sync_env's own rule, once more: this uv is real, and so is the Python an env links to
if [ -e "$e" ] && ! grep -q "^home = /" "$e/pyvenv.cfg"; then echo "no environment: $e" >&2; exit 99; fi
if [ "${{args[0]}}" = sync ]; then args+=(--python "{sys.executable}" --no-python-downloads); fi
exec "{UV}" "${{args[@]}}"
""", encoding="utf-8")
        (tmp / "bin" / "uv").chmod(0o755)
        self.environ = {"PATH": "/usr/bin:/bin", "HOME": str(tmp / "home"), "UV_CACHE_DIR": str(tmp / "uv-cache"),
                        "NO_PROXY": "127.0.0.1", "LC_ALL": "C.UTF-8", "UV_HTTP_RETRIES": "0"}
        for version in ("1.0", "2.0"):
            folder = tmp / version
            folder.mkdir()
            wants = ", ".join(f'"{name}=={version}"' for name in packages(version))
            (folder / "pyproject.toml").write_text(
                f'[project]\nname = "songcharter"\nversion = "{version}"\nrequires-python = ">=3.11"\n'
                f"dependencies = [{wants}]\n[project.optional-dependencies]\ncpu = []\n[tool.uv]\npackage = false\n"
                f'[[tool.uv.index]]\nname = "x"\nurl = "{server.url}/simple"\ndefault = true\n', encoding="utf-8")
            p = subprocess.run([UV, "lock", "--project", str(folder), "--python", sys.executable], text=True,
                               env=self.environ, capture_output=True, timeout=120)
            assert p.returncode == 0, p.stderr

    def sync(self, version: str = "1.0") -> subprocess.CompletedProcess:
        script = (f'source "{INSTALL}"; step=environments lane=cpu app="{ROOT}" uv="{self.tmp}/bin/uv"; '
                  f"trap 'on_error $? \"$BASH_COMMAND\"' ERR; "
                  f'sync_env "the environment" "{self.tmp}/{version}" "{self.env}"')
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=120, env=self.environ)

    def uv_log(self) -> list[str]:
        log = (self.tmp / "uv.log").read_text(encoding="utf-8").splitlines()
        (self.tmp / "uv.log").write_text("", encoding="utf-8")
        return log

    @property
    def site(self) -> Path:
        return next((self.env / "lib").glob("python3*")) / "site-packages"

    def whole(self, version: str = "1.0") -> bool:
        """Every file of every package as its wheel has it (tests/ is either package's), and no other version there."""
        for name, files in packages(version).items():
            if any((self.site / p).read_bytes() != data for p, data in files.items() if not p.startswith("tests/")):
                return False
            if [p.name for p in self.site.glob(f"{name}-*.dist-info")] != [f"{name}-{version}.dist-info"]:
                return False
            subprocess.run([str(self.env / "bin" / "python"), "-c", f"import {name}"], check=True)
        return True


@pytest.fixture
def project(tmp_path, server):
    if UV is None:
        pytest.skip("no uv")
    return Project(tmp_path, server)


@pytest.fixture
def server():
    s = Server()
    yield s
    s.httpd.shutdown()


def tree(folder: Path) -> dict:
    return {str(p): (p.lstat().st_size, p.lstat().st_mtime_ns, p.lstat().st_ino) for p in sorted(folder.rglob("*"))
            if "__pycache__" not in p.parts}


def close(server: Server) -> None:
    """No network from here: nothing listens at the index's address."""
    server.httpd.shutdown()
    server.httpd.server_close()


def test_an_environment_closed_while_it_was_linked_is_whole_after_the_next_paste_offline(project, server):
    """uv has the package's dist-info there and part of its files: `uv sync` alone says "Checked 3 packages" for good.
    The next paste names it and links it again from uv's cache, with no network at all. Pasted again, nothing
    changes."""
    p = project.sync()
    assert p.returncode == 0 and project.whole(), p.stderr
    assert "installing again" not in p.stdout   # two packages with the same path of other sizes are not damage
    close(server)
    for i in range(FILES // 2):
        (project.site / "bigpkg" / f"d{i % 9}" / f"f{i}.py").unlink()
    (project.env / "bin" / "one").unlink()
    alone = subprocess.run([UV, "sync", "--project", str(project.tmp / "1.0"), "--frozen", "--extra", "cpu",
                            "--python", sys.executable, "--no-python-downloads"],
                           env={**project.environ, "UV_PROJECT_ENVIRONMENT": str(project.env)}, capture_output=True)
    assert alone.returncode == 0 and not (project.site / "bigpkg" / "d0" / "f0.py").exists()   # why this is needed
    project.uv_log()
    p = project.sync()
    assert p.returncode == 0 and project.whole() and (project.env / "bin" / "one").is_file(), p.stderr
    assert "the environment: an earlier install was stopped before it was whole; installing again: bigpkg one" in \
        p.stdout.splitlines()
    log = project.uv_log()
    assert len(log) == 2 and log[1].endswith("--offline --reinstall-package bigpkg --reinstall-package one"), log
    before = tree(project.env)
    p = project.sync()
    assert p.returncode == 0 and tree(project.env) == before and len(project.uv_log()) == 1, p.stderr


def test_an_update_closed_while_it_replaced_a_package_is_whole_after_the_next_paste(project, server):
    """Stopped while uv removes 1.0: its dist-info stays with no RECORD, beside 2.0's, and uv neither removes it nor
    repairs over it. Offline too, with both versions in the cache."""
    assert project.sync("2.0").returncode == 0 and project.sync("1.0").returncode == 0
    close(server)
    info = project.site / "bigpkg-1.0.dist-info"
    (info / "RECORD").unlink()
    for i in range(20):
        (project.site / "bigpkg" / f"d{i % 9}" / f"f{i}.py").unlink()
    p = project.sync("2.0")
    assert p.returncode == 0 and project.whole("2.0") and not info.exists(), p.stdout + p.stderr


def cut_record(info: Path) -> None:
    """The dist-info's RECORD as a uv killed while it wrote it leaves it: sorted, so METADATA's row is there, and cut
    in the middle of a later row, whose files are all on the disk."""
    record = info / "RECORD"
    text = record.read_text(encoding="utf-8")
    assert text.splitlines() == sorted(text.splitlines()) and text.index("/METADATA,") < len(text) // 3   # uv's order
    record.write_text(text[:text.index("sha256=", len(text) // 2) + 20], encoding="utf-8")


@pytest.mark.parametrize("version", ["1.0", "2.0"])
def test_a_package_whose_record_was_cut_short_is_installed_again(project, server, version):
    """Every file it lists is there. The same version's line called it whole, and the next update ended at every paste
    in uv's own "RECORD file is invalid", before anything was looked at."""
    assert project.sync("2.0").returncode == 0 and project.sync("1.0").returncode == 0
    close(server)
    cut_record(project.site / "bigpkg-1.0.dist-info")
    if version == "2.0":   # why the look comes before giving up
        copy = project.tmp / "copy"
        shutil.copytree(project.env, copy, symlinks=True)
        assert (copy / "pyvenv.cfg").read_text(encoding="utf-8").startswith("home = /")   # never uv on another folder
        alone = subprocess.run([UV, "sync", "--project", str(project.tmp / "2.0"), "--frozen", "--extra", "cpu", "--python",
                                sys.executable, "--no-python-downloads"], text=True, capture_output=True,
                               env={**project.environ, "UV_PROJECT_ENVIRONMENT": str(copy)})
        assert alone.returncode != 0 and "RECORD" in alone.stderr, alone.stderr
    p = project.sync(version)
    assert p.returncode == 0 and project.whole(version), p.stdout + p.stderr
    assert "the environment: an earlier install was stopped before it was whole" in p.stdout and "bigpkg" in p.stdout
    before = tree(project.env)
    p = project.sync(version)
    assert p.returncode == 0 and "stopped" not in p.stdout and tree(project.env) == before, p.stdout


def test_a_sync_that_fails_for_another_reason_is_said_at_once(project, server):
    """No package there is damaged, so uv is not asked again."""
    assert project.sync().returncode == 0
    close(server)
    project.uv_log()
    p = project.sync("2.0")   # not in the cache, and no network
    assert p.returncode == 2 and "songcharter: environments failed: uv sync of the environment exited " in p.stderr
    assert len(project.uv_log()) == 1


def test_a_damaged_file_in_uvs_cache_too_is_downloaded_again(project, server):
    """An installed file is the cache's own (a hard link), so one cut short on the disk is cut short in both: the first
    reinstall brings it back as it is, and then the package goes from the cache as well."""
    assert project.sync().returncode == 0
    file = project.site / "bigpkg" / "d1" / "f1.py"
    assert file.stat().st_nlink > 1
    os.truncate(file, 3)
    p = project.sync()
    assert p.returncode == 0 and project.whole(), p.stdout + p.stderr
    assert "the environment: installing all of it again (still not whole: bigpkg)" in p.stdout.splitlines()


def test_a_half_linked_package_that_left_uvs_cache_is_downloaded_again(project, server):
    """The cache is emptied when a release changes a lock, so it need not hold what an install left half linked (breaks:
    only the offline reinstall, which then fails at every paste)."""
    assert project.sync().returncode == 0 and project.whole()
    for i in range(FILES // 2):
        (project.site / "bigpkg" / f"d{i % 9}" / f"f{i}.py").unlink()
    shutil.rmtree(project.tmp / "uv-cache")
    p = project.sync()
    assert p.returncode == 0 and project.whole(), p.stdout + p.stderr


@pytest.mark.parametrize("left", ["no pyvenv.cfg", "an empty pyvenv.cfg", "a pyvenv.cfg of zeros", "no python"])
def test_a_folder_that_is_no_environment_is_made_again(tmp_path, left):
    """uv takes a folder with a Python link and no pyvenv.cfg for the Python it links to, and replaces *its* packages
    (seen); one with files and no Python it refuses for good. Neither reaches uv. (A stand-in uv and a stand-in Python:
    the real ones would do it to this machine's.)"""
    env = tmp_path / "env"
    (env / "bin").mkdir(parents=True)
    (env / "lib").mkdir()
    if left != "no python":
        python = tmp_path / "python3.13"
        python.write_text("#!/bin/sh\n", encoding="utf-8")
        python.chmod(0o755)
        (env / "bin" / "python").symlink_to(python)
    if left != "no pyvenv.cfg":
        (env / "pyvenv.cfg").write_text({"an empty pyvenv.cfg": "", "a pyvenv.cfg of zeros": "\0" * 60}.get(
            left, "home = /x\n"), encoding="utf-8")
    uv = tmp_path / "uv"
    uv.write_text(f"""#!/bin/sh
[ -e "$UV_PROJECT_ENVIRONMENT" ] && echo there >"{tmp_path}/saw"
mkdir -p "$UV_PROJECT_ENVIRONMENT/bin" && echo "home = /x" >"$UV_PROJECT_ENVIRONMENT/pyvenv.cfg"
printf '#!/bin/sh\\n' >"$UV_PROJECT_ENVIRONMENT/bin/python" && chmod 755 "$UV_PROJECT_ENVIRONMENT/bin/python"
""", encoding="utf-8")
    uv.chmod(0o755)
    script = f'source "{INSTALL}"; step=environments lane=cpu app=/x uv="{uv}"; sync_env x /p "{env}"'
    for times in range(2):   # the second time the folder is an environment, and stays
        p = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60,
                           env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
        assert p.returncode == 0 and (tmp_path / "saw").exists() == bool(times), p.stderr


def test_files_that_are_gone_right_after_they_were_installed_end_the_install_in_words(tmp_path):
    """Never a loop, and never "installed" over it: a failing disk, or a program that deletes them."""
    env = tmp_path / "env"
    for name, body in (("uv", f'''echo "$*" >>"{tmp_path}/uv.log"; mkdir -p "{env}/bin"; echo "home = /x" >"{env}/pyvenv.cfg"
cp "{tmp_path}/python" "{env}/bin/python"'''), ("python", "echo torch numpy")):
        (tmp_path / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        (tmp_path / name).chmod(0o755)
    p = subprocess.run(["bash", "-c", f'source "{INSTALL}"; step=environments lane=cpu app=/x uv="{tmp_path}/uv"; '
                                      f'sync_env "the environment" /p "{env}"; echo went on'],
                       capture_output=True, text=True, timeout=60, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    assert p.returncode == 2 and "went on" not in p.stdout
    assert p.stderr.splitlines()[-1] == (
        "songcharter: environments failed: files of the environment are missing right after they were installed (torch "
        "numpy): the disk may be failing, or another program deletes them. Run the same command again to continue.")
    assert [line.split()[0] + " " + line.split()[-1] for line in (tmp_path / "uv.log").read_text().splitlines()] == [
        "sync cpu", "sync numpy", "cache numpy", "sync --reinstall"]


# ------------------------------------------------------------------------------------------------ the check alone

def installed(env: Path, name: str, version: str, files: dict[str, bytes]) -> Path:
    """A package in `env` as uv links it; its dist-info."""
    site = env / "lib" / "python3.13" / "site-packages"
    with zipfile.ZipFile(io.BytesIO(wheel(name, version, files))) as z:
        z.extractall(site)
    return site / f"{name}-{version}.dist-info"


def test_damaged_packages_reads_every_record(tmp_path):
    env = tmp_path / "env"
    assert R.damaged_packages(env) == []   # no environment
    for name, files in packages("1.0").items():
        installed(env, name, "1.0", files)
    site = env / "lib" / "python3.13" / "site-packages"
    assert R.damaged_packages(env) == []
    (site / "tests" / "__init__.py").write_bytes(b"")   # either package's
    assert R.damaged_packages(env) == []
    (site / "tests" / "__init__.py").write_bytes(b"neither's")
    assert R.damaged_packages(env) == ["one", "two"]
    (site / "tests" / "__init__.py").write_bytes(b"")
    (site / "bigpkg" / "d1" / "f1.py").write_bytes(b"x")   # cut short
    assert R.damaged_packages(env) == ["bigpkg"]
    installed(env, "bigpkg", "1.0", packages("1.0")["bigpkg"])
    (site / "bigpkg-1.0.dist-info" / "METADATA").unlink()
    assert R.damaged_packages(env) == ["bigpkg"]
    info = installed(env, "bigpkg", "1.0", packages("1.0")["bigpkg"])
    with open(info / "RECORD", "a", encoding="utf-8", newline="") as f:   # quoted, as csv writes a comma in a name
        f.write('"bigpkg/a,b.py",sha256=x,1\r\n')
    (site / "bigpkg" / "a,b.py").write_bytes(b"x")
    assert R.damaged_packages(env) == []


def test_a_dist_info_without_its_record_goes(tmp_path):
    """An older version's, beside the newer one's, which stays."""
    env = tmp_path / "env"
    row = b"bigpkg-1.0.dist-info/METADATA,,\n"
    for cut in (None, b"", b"bigpkg/__init__.py,sha256=x,1\n", b"\xff\xfe", row + b"bigpkg/__init__.py,sha2",
                row + b"bigpkg/__init__.py,,", row + b"bigpkg/__init__.py,\n"):
        newer = installed(env, "bigpkg", "2.0", packages("2.0")["bigpkg"])
        older = newer.with_name("bigpkg-1.0.dist-info")
        older.mkdir()
        if cut is not None:
            (older / "RECORD").write_bytes(cut)
        assert R.damaged_packages(env) == ["bigpkg"] and not older.exists() and newer.is_dir(), cut
        assert R.damaged_packages(env) == []


def test_the_packages_command_runs_on_the_standard_library_alone(tmp_path):
    """install.sh runs it with an environment's Python that may have lost anything: -S leaves site-packages out."""
    env = tmp_path / "env"
    installed(env, "one", "1.0", packages("1.0")["one"])
    installed(env, "bigpkg", "1.0", packages("1.0")["bigpkg"])
    for name in ("one/__init__.py", "bigpkg/d2/f2.py"):
        (env / "lib" / "python3.13" / "site-packages" / name).unlink()
    p = subprocess.run([sys.executable, "-PS", "-m", "songcharter.runtime", "packages", str(env)], capture_output=True,
                       text=True, env={"PYTHONPATH": str(ROOT)}, timeout=60)
    assert p.returncode == 0 and p.stdout == "bigpkg one\n", p.stderr
