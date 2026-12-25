"""What the page remembers from one song to the next (ui/remembered.py, DESIGN.md 4.5): the options form's habits, on
the server, with the line that says so and the way back to the defaults; and a song file's corrected title and artist
from its last chart (server.corrected). The page itself in a real browser is in tests/test_ui_browser.py. Made-up
songs only; the chart program is a stand-in."""
import dataclasses
import errno
import json
import os
import re
import sys
import types
from html.parser import HTMLParser
from pathlib import Path

import pytest

from songcharter.ui import remembered as R
from songcharter.ui import server as S

sys.path.insert(0, str(Path(__file__).parent))
from test_ui_feedback import (DOCTOR, by_id, call, get, lib, named, post, upload_song, wait_idle,  # noqa: E402,F401
                              wav_bytes)

GPU = {**DOCTOR, "device": {"chosen": "cuda", "reason": None}, "guitar_device": "cuda"}
DEFAULTS = {"instruments": ["guitar", "bass", "drums"], "levels": ["expert"], "one_audio": False, "stems": False,
            "engine": R.OLD, "how": "quick"}
# the options as the page sends them (app.js readOptions), every one of them, for a song charted Best on two parts
SENT = {"title": "A Made-Up Title", "artist": "A Made-Up Band", "album": "Zib", "year": "1999", "genre": "Zob",
        "instruments": ["guitar", "drums"], "levels": ["expert", "hard"], "solos": ["Zib Solo"], "takes": 4,
        "device": "cpu", "preview": False, "stems": True, "one_audio": True, "lyrics": "zib zab\n",
        "album_art": "a" * 16, "background": "b" * 16}


def first_engine(monkeypatch, engine: str) -> None:
    """The form as remembered.FIRST_ENGINE = `engine` makes it."""
    monkeypatch.setattr(R, "CHOICES", tuple(dataclasses.replace(c, default=engine) if c.key == "engine" else c
                                            for c in R.CHOICES))


@pytest.fixture(autouse=True)
def the_old_engine_first(monkeypatch):
    """The tests here are written for the old engine first, and hold when that one line changes; those that say so
    take both."""
    first_engine(monkeypatch, R.OLD)


def kept(home: Path) -> dict:
    return json.loads((home / "state" / "choices.json").read_text(encoding="utf-8"))


def test_only_the_habits_are_kept(tmp_path):
    """Before any song the form has the defaults and says nothing; a song's options come back as last time's, with a
    line that names what is not the default, in plain words; what belongs to the song, and the device, is not in the
    file (breaks: the device kept, which makes every later song slow; lyrics or a picture written; the line missing a
    choice)."""
    assert R.form(tmp_path) == {"values": DEFAULTS, "defaults": DEFAULTS, "words": ""}
    R.keep(tmp_path, SENT)
    assert kept(tmp_path) == {"instruments": ["guitar", "drums"], "levels": ["expert", "hard"], "one_audio": True,
                              "stems": True, "how": "best"}
    assert R.form(tmp_path) == {"values": {**kept(tmp_path), "engine": R.OLD}, "defaults": DEFAULTS, "words": (
        "Guitar and Drums, Expert and Hard, one audio file, the separated instruments saved too, Best chart")}
    R.keep(tmp_path, {"instruments": ["drums"]})   # what is not sent is its default (jobs.parse_options)
    assert R.form(tmp_path)["words"] == "Drums only"
    R.keep(tmp_path, {})
    assert R.form(tmp_path)["words"] == ""
    R.keep(tmp_path, {"one_audio": True})
    assert R.form(tmp_path)["words"] == "One audio file"   # a line of its own: a capital
    R.keep(tmp_path, None)
    assert R.form(tmp_path) == {"values": DEFAULTS, "defaults": DEFAULTS, "words": ""}


@pytest.mark.parametrize("saved, values", [
    ({"instruments": ["kazoo"], "levels": ["expert", "hard"]}, {"levels": ["expert", "hard"]}),
    ({"instruments": ["drums", "kazoo"]}, {"instruments": ["drums"]}),   # what is still there of a list
    ({"instruments": "drums", "stems": True}, {"stems": True}),
    ({"instruments": [["drums"], None, 5]}, {}), ({"how": "slowest", "one_audio": 1, "stems": "yes"}, {}),
    ({"how": ["best"], "levels": None, "instruments": {}}, {}), ({"what later versions keep": True}, {}),
    ([1, 2], {}), ("{broken", {}),
])
def test_what_is_no_longer_offered_falls_back_to_the_default(tmp_path, saved, values):
    """A value this version does not know, or a file that does not read: the default, never an error, and the other
    choices as they were (breaks: a KeyError or a TypeError; one bad value taking the rest with it)."""
    path = tmp_path / "state" / "choices.json"
    path.parent.mkdir()
    path.write_text(saved if isinstance(saved, str) else json.dumps(saved), encoding="utf-8")
    assert R.form(tmp_path)["values"] == {**DEFAULTS, **values}
    R.keep(tmp_path, {"stems": True})   # and it can be written over
    assert R.form(tmp_path)["values"] == {**DEFAULTS, "stems": True}


def test_a_pc_without_a_gpu_does_not_offer_best(tmp_path):
    """Best remembered, then the guitar charts on the CPU (the graphics card away): the form starts with Quick and the
    line says nothing of it; songs sent meanwhile leave Best as it was kept, for when the card is back (breaks: Best
    ticked in a form that does not show it; the choice lost for a day without the card)."""
    R.keep(tmp_path, {"takes": 4})
    cpu = {"how": ("quick",)}
    assert R.form(tmp_path, cpu) == {"values": DEFAULTS, "defaults": DEFAULTS, "words": ""}
    R.keep(tmp_path, {"instruments": ["guitar", "bass"]}, cpu)
    assert R.form(tmp_path, cpu)["words"] == "Guitar and Bass"
    assert R.form(tmp_path)["words"] == "Guitar and Bass, Best chart"
    # what a later engine's "how" might drop for good: a default no longer offered is the first that is
    assert R.form(tmp_path, {"how": ("best",)})["defaults"]["how"] == "best"


def test_best_is_not_filled_in_without_the_guitar(tmp_path):
    """Best is more guitar takes: remembered with instruments that leave the guitar out (a song charted while the
    graphics card was away), the form starts with Quick and the line says nothing of it; Best is back with the guitar
    (break: a form that is refused as it was filled in)."""
    R.keep(tmp_path, {"takes": 4})
    R.keep(tmp_path, {"instruments": ["drums"], "stems": True}, {"how": ("quick",)})
    assert R.form(tmp_path) == {"values": {**DEFAULTS, "instruments": ["drums"], "stems": True}, "defaults": DEFAULTS,
                                "words": "Drums only, the separated instruments saved too"}
    R.keep(tmp_path, {}, {"how": ("quick",)})
    assert R.form(tmp_path)["words"] == "Best chart"


def test_a_number_of_takes_typed_is_neither_quick_nor_best(tmp_path):
    """3 guitar takes, typed under More options, leave Quick or Best as it was; 1 and 4 are the two (break: 3 kept as
    Quick, after Best)."""
    R.keep(tmp_path, {"takes": 4})
    R.keep(tmp_path, {"takes": 3, "stems": True})
    assert R.form(tmp_path)["words"] == "The separated instruments saved too, Best chart"
    R.keep(tmp_path, {"takes": 1})
    assert R.form(tmp_path)["words"] == ""


def test_the_spots_instrument_and_the_choices_share_the_file(tmp_path):
    """Each writes its own key and leaves the other's; an instrument the file should not have is none (break: a song
    sent forgetting the spot's instrument)."""
    assert R.spot_part(tmp_path) is None
    R.keep_spot_part(tmp_path, "drums")
    R.keep(tmp_path, {"stems": True})
    R.keep_spot_part(tmp_path, "bass")
    assert R.spot_part(tmp_path) == "bass" and R.form(tmp_path)["values"]["stems"] is True
    (tmp_path / "state" / "choices.json").write_text('{"spot_part": ["bass"]}', encoding="utf-8")
    assert R.spot_part(tmp_path) is None
    assert [p.name for p in (tmp_path / "state").iterdir()] == ["choices.json"]   # no temporary file left


def test_the_form_has_a_field_for_each_choice():
    """Each of CHOICES has fields of its name in index.html's form, offering its values, and the form as written has
    its default: a choice added in one of the two places alone fails here (breaks: a field renamed; a value added to
    the page alone; the page's default changed and not the server's)."""
    fields: dict[str, list] = {}

    class Form(HTMLParser):
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == "input" and a.get("type") in ("checkbox", "radio") and a.get("name"):
                fields.setdefault(a["name"], []).append((a.get("value"), "checked" in a, a["type"]))

    Form().feed(S.static_files()["index.html"].decode("utf-8"))
    for c in R.CHOICES:
        made = fields[c.key]
        if c.key == "engine":
            assert {t for _, _, t in made} == {"radio"}
        if c.values == (False, True):
            assert made == [(None, c.default, "checkbox")], c.key
            continue
        assert tuple(v for v, _, _ in made) == tuple(c.values), c.key
        on = [v for v, checked, _ in made if checked]
        if c.key == "engine":   # none is ticked in the page as written: the server's answer says which comes first
            assert on == [], c.key
            continue
        assert on == (list(c.default) if isinstance(c.default, tuple) else [c.default]), c.key
        assert {t for _, _, t in made} == {"checkbox" if isinstance(c.default, tuple) else "radio"}, c.key
    assert "device" not in {c.key for c in R.CHOICES}


# ------------------------------------------------------------------------------------------------ the server

def test_a_second_song_starts_with_last_times_choices(named):
    """Order 10's third "done when", on the server: the first song's upload answers with the defaults and no line;
    charted with other options, the next song's upload answers with those and the line that says so, after a restart
    too; an upload alone, or a song refused, changes nothing (breaks: `last` left out of the answer; kept before the
    queue took the song; kept in memory only)."""
    first = upload_song(named, wav_bytes(named.tmp), "Made-Up Band - One.wav")
    assert first["last"] == {"values": DEFAULTS, "defaults": DEFAULTS, "words": ""}
    assert post(named, "/api/jobs", {"upload": first["id"], "options": {"stems": True, "instruments": ["kazoo"]}})[
        0] == 400
    assert post(named, "/api/jobs", {"upload": "0" * 16, "options": {"stems": True}})[0] == 400
    assert not (named.home / "state" / "choices.json").exists()
    options = {"title": "One", "instruments": ["drums"], "levels": ["expert", "easy"], "device": "cpu"}
    assert post(named, "/api/jobs", {"upload": first["id"], "options": options})[0] == 202
    wait_idle(named.app)
    second = upload_song(named, wav_bytes(named.tmp, {"title": "Two"}), "Two.wav")
    assert second["last"] == {"values": {**DEFAULTS, "instruments": ["drums"], "levels": ["expert", "easy"]},
                              "defaults": DEFAULTS, "words": "Drums only, Expert and Easy"}
    assert "One" not in (named.home / "state" / "choices.json").read_text(encoding="utf-8")
    again = S.App(named.home, log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR,
                  cache_root=named.tmp / "cache")
    assert again.last() == second["last"]
    again.queue.shutdown()


def test_best_is_remembered_where_the_guitar_charts_on_the_gpu(named):
    """The server says what this PC offers from the doctor's summary: Best back with the GPU, not without it (break:
    `offered` not asked, or asked the wrong way round)."""
    named.app.remember({"takes": 4})   # sent on this PC, which has no GPU: neither of the two to keep
    assert not (named.home / "state" / "choices.json").exists() or "how" not in kept(named.home)
    named.app.doctor = lambda: GPU
    named.app.remember({"takes": 4})
    assert named.app.last()["values"]["how"] == "best" and named.app.last()["words"] == "Best chart"
    named.app.doctor = lambda: {**GPU, "guitar_device": "cpu"}
    assert named.app.last()["values"]["how"] == "quick" and named.app.last()["words"] == ""


def test_the_form_as_filled_in_is_taken(named):
    """The graphics card there, away for a song without the guitar, then back: the next form, sent as it stands, is
    taken (break: Best with the drums only, a 400)."""
    options = {"instruments": ["drums"], "levels": ["expert"]}
    named.app.doctor = lambda: GPU
    named.app.remember({"takes": 4})
    named.app.doctor = lambda: DOCTOR
    named.app.remember(options)
    named.app.doctor = lambda: GPU
    up = upload_song(named, wav_bytes(named.tmp), "One.wav")
    values = up["last"]["values"]
    assert (values["instruments"], values["how"]) == (["drums"], "quick")
    takes = {"quick": {}, "best": {"takes": 4}}[values["how"]]   # as app.js's choose() sends it
    status, answer = post(named, "/api/jobs", {"upload": up["id"], "options": {
        "instruments": values["instruments"], "levels": values["levels"], **takes}})
    assert status == 202, answer


def test_a_song_charts_though_its_options_cannot_be_remembered(named, monkeypatch):
    """A full disk while the choices are written: logged, and the song is in the queue all the same, answered 202
    (break: a 500 for a song that charts)."""
    logged = []
    monkeypatch.setattr(named.app, "log", lambda text, console=True: logged.append(text))

    def full(home, new):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(R, "_change", full)
    up = upload_song(named, wav_bytes(named.tmp), "One.wav")
    assert post(named, "/api/jobs", {"upload": up["id"], "options": {"stems": True}})[0] == 202
    assert [t for t in logged if t.startswith("the options could not be remembered")]


def test_a_file_charted_before_gets_its_corrected_title_back(named):
    """The same song file dropped again: the title and artist he gave its last chart are in the form, over the file's
    own name and tags; the newest chart's when it has several; a chart that kept songcharter's own title changes
    nothing, so a better one from the file is not hidden; another file is not touched (breaks: the correction lost;
    the older chart's taken; an automatic title, cut to 40 characters, taken for a correction)."""
    long = "Made Up Band - A Long Made Up Song Title For This Very Test Here.wav"
    data = wav_bytes(named.tmp, {"comment": "one"})

    def chart(when, **options):
        up = upload_song(named, data, long)
        assert post(named, "/api/jobs", {"upload": up["id"], "options": options})[0] == 202
        wait_idle(named.app)
        made = max((f / "report.json" for f in S.chart_folders(named.home)), key=lambda p: p.stat().st_mtime)
        os.utime(made, (when, when))
        up = upload_song(named, data, long)
        return {k: (up["tags"][k], up["origin"][k]) for k in ("name", "artist")}

    plain = upload_song(named, data, long)
    own = {k: (plain["tags"][k], plain["origin"][k]) for k in ("name", "artist")}
    assert own["name"][0].endswith("Title For This Very Test Here")
    assert chart(1000) == own   # charted with no title of his (a drop of several songs): nothing to correct
    given = chart(3000, title="The Right Title", artist="The Right Band")
    assert given == {"name": ("The Right Title", "given"), "artist": ("The Right Band", "given")}
    assert chart(2000, title="An Older Title", artist="The Right Band") == given   # by the chart's time, not its name
    other = upload_song(named, wav_bytes(named.tmp, {"title": "Another", "artist": "Somebody Made Up"}), "x.wav")
    assert (other["tags"]["name"], other["tags"]["artist"]) == ("Another", "Somebody Made Up")
    record = json.loads((named.home / "uploads" / plain["id"] / "upload.json").read_text(encoding="utf-8"))
    assert record["metadata"]["name"] == own["name"][0]   # the file's own stays what the folder's name comes from


def test_a_renamed_file_gets_its_new_name(named):
    """A wrong title put right by renaming the song file: charted with the form as the page fills it (every field sent,
    so the chart cannot say which was typed), then dropped again under its new name, and again under a third: the new
    name's title and artist each time, though the last chart has the old name's; a title he typed is still given back
    under any name; and an upload.json an older songcharter wrote says what its name was (break: the old automatic
    title back over his new one, marked as given)."""
    data = wav_bytes(named.tmp)

    def drop(name):
        up = upload_song(named, data, name)
        return up["id"], (up["tags"]["name"], up["tags"]["artist"]), (up["origin"]["name"], up["origin"]["artist"])

    def chart(upload, title, artist):
        assert post(named, "/api/jobs", {"upload": upload, "options": {"title": title, "artist": artist}})[0] == 202
        wait_idle(named.app)

    wrong = "Wrong Made Up Band - A Wrong Made Up Song Title Longer Than Forty Characters.wav"   # its safe name is cut
    upload, first, _ = drop(wrong)
    record = named.home / "uploads" / upload / "upload.json"
    before = json.loads(record.read_text(encoding="utf-8"))
    del before["names"]
    record.write_text(json.dumps(before), encoding="utf-8")   # as songcharter 0.5 wrote it
    chart(upload, *first)
    auto = ("file name", "file name")
    assert drop("Right Band - Right Title.wav")[1:] == (("Right Title", "Right Band"), auto)
    assert drop("Right Band - Righter Title.wav")[1:] == (("Righter Title", "Right Band"), auto)
    assert drop(wrong)[1:] == (first, auto)
    chart(upload, "My Own Title", "Right Band")
    assert drop("Right Band - Right Title.wav")[1:] == (("My Own Title", "Right Band"), ("given", "file name"))
    assert drop("Third Band - Third Title.wav")[1:] == (("My Own Title", "Third Band"), ("given", "file name"))


# ------------------------------------------------------------------------------------------------ the engine

def test_the_engines_have_one_set_of_names():
    """The page's two engines are the command line's, "The one from 0.5" is called so by the new one's errors too, and
    one line says which comes first (breaks: a key renamed on one side; an error naming a choice the page has not)."""
    from songcharter import pipeline
    from songcharter.engines import fretformer3
    assert set(R.ENGINES) == set(pipeline.ENGINES) and R.FIRST_ENGINE in R.ENGINES
    assert fretformer3.OLD_ENGINE == f'"{R.NAMES[R.OLD]}"'


@pytest.mark.parametrize("first", ["OLD", "NEW"])
def test_one_line_says_which_engine_comes_first(tmp_path, first):
    """The module with that one line written either way: the form starts so, and nothing else needs to change (break:
    the form's default written beside it)."""
    source = Path(R.__file__).read_text(encoding="utf-8")
    line = re.compile(r"^FIRST_ENGINE = \w+", re.M)
    assert len(line.findall(source)) == 1
    module = types.ModuleType("songcharter.ui.remembered_either")
    module.__package__ = "songcharter.ui"
    sys.modules[module.__name__] = module   # where dataclass looks for it
    try:
        exec(compile(line.sub(f"FIRST_ENGINE = {first}", source), R.__file__, "exec"), module.__dict__)
        assert module.form(tmp_path)["values"]["engine"] == module.form(tmp_path)["defaults"]["engine"] == getattr(R, first)
    finally:
        del sys.modules[module.__name__]


@pytest.mark.parametrize("first, other, words", [
    (R.OLD, R.NEW, "The new one for guitar and bass"), (R.NEW, R.OLD, "The one from 0.5 for guitar and bass")])
def test_the_form_starts_with_the_first_engine_until_the_other_is_chosen(tmp_path, monkeypatch, first, other, words):
    """Both values of the one line that says which comes first: a form without a habit starts with it and says nothing;
    the other one chosen is there next time, with the line that says so; a song sent without one (by a page from before
    there were two) changes nothing (breaks: the default written somewhere else too; an old page's song undoing the
    habit)."""
    first_engine(monkeypatch, first)
    assert R.form(tmp_path)["values"]["engine"] == R.form(tmp_path)["defaults"]["engine"] == first
    assert R.form(tmp_path)["words"] == ""
    R.keep(tmp_path, {"engine": other})
    assert (R.form(tmp_path)["values"]["engine"], R.form(tmp_path)["words"]) == (other, words)
    R.keep(tmp_path, {})
    assert R.form(tmp_path)["values"]["engine"] == other
    R.keep(tmp_path, {"engine": first})
    assert R.form(tmp_path)["words"] == ""


@pytest.mark.parametrize("first", R.ENGINES)
def test_an_engine_that_is_gone_is_the_old_one(tmp_path, monkeypatch, first):
    """The new one chosen, then its files are gone: the form starts with the old one and says nothing of the other, with
    either one first; songs charted meanwhile leave the choice as it was, for when the files are back (breaks: an error;
    a form with neither ticked; the choice lost)."""
    first_engine(monkeypatch, first)
    R.keep(tmp_path, {"engine": R.NEW})
    gone = {"engine": (R.OLD,)}
    form = R.form(tmp_path, gone)
    assert (form["values"]["engine"], form["defaults"]["engine"], form["words"]) == (R.OLD, R.OLD, "")
    R.keep(tmp_path, {"engine": R.OLD}, gone)
    assert R.form(tmp_path)["values"]["engine"] == R.NEW
    (tmp_path / "state" / "choices.json").write_text('{"engine": "fretformer9"}', encoding="utf-8")
    assert R.form(tmp_path)["values"]["engine"] == first


def test_quick_and_best_go_with_the_old_engine(tmp_path, monkeypatch):
    """Best is more takes of the old engine: with the new one chosen the line names no Best, a song by it leaves
    Quick or Best as it was, and the form still has Best, for when the old one is ticked in it; one line would give the
    new one the same choice (breaks: "Best chart" said of an engine without takes; Best forgotten; Quick in the form, and
    kept over Best with the next song; the line not read)."""
    R.keep(tmp_path, {"engine": R.OLD, "takes": 4})
    R.keep(tmp_path, {"engine": R.NEW})
    form = R.form(tmp_path)
    assert (form["values"]["how"], form["words"]) == ("best", "The new one for guitar and bass")
    gone = R.form(tmp_path, {"engine": (R.OLD,)})   # its files gone: the old one, and Best as it was left
    assert (gone["values"]["how"], gone["words"]) == ("best", "Best chart")
    R.keep(tmp_path, {"engine": R.OLD, "takes": 4})
    assert R.form(tmp_path)["words"] == "Best chart"
    monkeypatch.setattr(R, "TAKES_ENGINES", R.ENGINES)
    R.keep(tmp_path, {"engine": R.NEW, "takes": 4})
    assert R.form(tmp_path)["words"] == "The new one for guitar and bass, Best chart"


def test_the_drums_alone_keep_the_engine_and_do_not_name_it(tmp_path):
    """The new one chosen, then the drums alone: the form still has it, for when the guitar is ticked again, and the
    line does not name it (breaks: the choice gone from the form; "for guitar and bass" said of a drum chart)."""
    R.keep(tmp_path, {"engine": R.NEW})
    R.keep(tmp_path, {"instruments": ["drums"]})
    form = R.form(tmp_path)
    assert (form["values"]["engine"], form["words"]) == (R.NEW, "Drums only")


def test_the_choices_from_before_two_engines_are_read_as_they_are(tmp_path):
    """choices.json from before there were two engines: everything in it as it was, and the first engine (break: an error, or Best
    lost)."""
    path = tmp_path / "state" / "choices.json"
    path.parent.mkdir()
    was = {"instruments": ["guitar", "bass"], "levels": ["expert", "hard"], "one_audio": True, "stems": False,
           "how": "best", "spot_part": "guitar"}
    path.write_text(json.dumps(was, indent=1) + "\n", encoding="utf-8")
    spot = was.pop("spot_part")
    assert R.form(tmp_path)["values"] == {**was, "engine": R.OLD} and R.spot_part(tmp_path) == spot
