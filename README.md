# songcharter

songcharter makes Clone Hero charts from a song file: guitar, bass and drums.
You give it an MP3 (or any other audio file); it finds the beat, the notes, the sections and the solos by itself.
You get a song folder to play in Clone Hero, on Expert or on every difficulty.

**It is a pre-release,** for Windows (through WSL, the Linux that comes with Windows) and for Linux. Expect rough
edges: a chart is a good start, not a finished one.

The first song charted with it is "Beast Monster Thing (Love Isn't Love Enough)" by Car Seat Headrest.

## Install it

Open the newest release on the [releases page](https://github.com/neb882/song-charting/releases) and follow it from
the top: it sets up WSL once, then has one line to paste. The line downloads the installer, checks it and runs it.

On Linux (64-bit, Intel or AMD), skip the WSL part and paste the same line in a terminal: the installer leaves the
Windows steps out. It needs `curl`, `tar`, `xz` and `sha256sum`, which most systems have.

An NVIDIA graphics card makes part of the work much faster: separating the instruments, the drums and the sections. The
guitar and bass are charted on the processor. Without a card it works too, slowly.

## Using it

Type `songcharter` (on Windows, or open it from the Start menu): its page opens in your browser. Drop a song there. Or
chart one from the command line:

```sh
songcharter chart "song.mp3" --out "Songs/Artist - Title"
```

- **Charting a song again** replaces the chart in the output folder, your edits of its notes or song.ini included.
  A folder with files or pictures of your own in it is refused. `--keep-earlier DIR` moves the earlier folder into
  DIR instead, unless nobody touched its files and the new chart comes out the same.
- **Expert only by default:** `--levels all` writes every difficulty.
- **Who charts the guitar and bass:** the page offers two engines, "New" and "The one from 0.5" (`--engine
  fretformer3` or `fretformer2`). Without a choice it is the new one, and every chart says who made it. If the new
  one's files are not on the computer, the page says so and charts with the one from 0.5; the command stops and says
  what to do. The new one finds more of the notes a person would
  chart, above all in fast guitar parts. Its guitar moves along the neck more like a person's chart, and its bass has
  fewer extra notes. It can leave a gap in a song, though, and it runs on the CPU, also on a PC with a graphics card.
- **Guitar takes,** for the engine from 0.5: one try at the guitar by default. `--takes 4` makes four and joins the
  best of them (with `--engine fretformer2`), which is slower and only sometimes better.
- **A take that fails on the GPU** (only the engine from 0.5 charts the guitar there) is run again on the CPU, once per chart, and the page says so;
  `--no-cpu-retry` turns that off.
- **Solos** go on the sections the section model labels as solos. `--solos "Solo 1,Solo 2"` names them yourself,
  and `--solos off` turns them off.
- **A preview** of how the chart fits the audio is written next to the work files: the run's summary prints its
  path. `--no-preview` turns it off.
- **Lyrics:** `--lyrics lyrics.txt` times the song's lyrics to its vocal stem and writes them into the chart, for
  Clone Hero's lyrics display. Paste them into a text file yourself, a line per phrase and a blank line between
  sections; songcharter never looks lyrics up. The aligner (`songcharter[lyrics]`, which the app includes) downloads
  its weights (1.26 GB) on first use, the installed app's included (`SONGCHARTER_OFFLINE=1` forbids it); without
  them the chart is made without lyrics, with a warning. The text goes
  into the chart and nowhere else: the reports count the words, they never hold them.
- **Title, artist and album** come from the song file's tags. With no artist tag, a file named "Artist - Title"
  (or "01 - Artist - Title") gives both; otherwise the file's name is the title. `--title`, `--artist`, `--album`,
  `--year` and `--genre` set them yourself, and the page fills its fields with what it found, for you to change.
  With no album tag, the album is "<title> - (Single)", as charters write it for a single.
- **Album art and a background:** the song file's own cover picture, when it has one, becomes the chart's album art
  (`album.jpg`, cut to a 512x512 square). `--album-art FILE` gives another one, and `--background FILE` a picture for
  behind the highway (`background.jpg`, scaled down to fit 1920x1080), which Clone Hero shows when Settings >
  Gameplay > Use Song Backgrounds is on. JPEG, PNG or WebP, up to 20 MB; every picture is re-encoded, so no EXIF (a
  photo's GPS position) is kept.
- **The work files** (the decode, the stems, each engine's output) go to a per-user cache, `~/.cache/songcharter`:
  on Windows that is inside Ubuntu, whose disk grows on C:. The cache is pruned to 5 GB, and `--work DIR` puts the
  work files elsewhere.
- **Model weights** are downloaded on first use and checked against pinned hashes.
- **The page:** `songcharter ui` opens a local page in the browser: drop a song, keep or change the options (paste the
  lyrics and choose the pictures, if you want them), watch each stage and cancel. Then look at the preview, install
  the song into Clone Hero's Songs folder or save it as a zip. Chart a song again and the earlier chart is kept,
  whole, in `~/.local/share/songcharter/replaced/`, unless nobody touched its files and the new chart comes out the
  same. `songcharter chart --events` writes the same progress as JSON lines for other programs.
- **Updates:** the page says when a newer version is out and what is new in it, with its install line and a Copy
  button: paste it in Ubuntu as the first time. Your charts, your Clone Hero folder and the downloads are kept. The
  page asks GitHub's list of releases at most once a day (an hour after a check that failed), naming only songcharter
  and its version; nothing updates by itself, and `SONGCHARTER_OFFLINE=1` turns the check off.
- **When something goes wrong:** `songcharter diagnostics --out FILE.zip` (or the page's Diagnostics link) makes
  one file to send. This file holds logs and settings, the names of the songs you charted lately or rated, your
  ratings and notes, and the chart's notes around each spot you marked; no audio, no lyrics and no pictures.

## What does not live here

- **The song audio** is the artist's copyrighted recording, so it is never committed (see `.gitignore`). To play
  or rebuild a chart, put your own copy of the song in the song folder.
- **No stems, reference charts or model weights** are committed either.

## Licence

songcharter's own code is MIT (`LICENSE`), except `songcharter/engines/adtof.py`, treated as CC BY-NC-SA 4.0.
What it downloads has its own licences, some of them non-commercial (Fretformer 2, Fretformer 3 and its beat model,
the ADTOF weights, htdemucs_6s): `packaging/NOTICE.txt`, also at the root of each release's tarball. A chart made
with the new engine (Fretformer 3) is for non-commercial use only.

The guitar and bass engines: [Built with Autochart](https://github.com/dvar0/autochart).

## Development

You need [uv](https://docs.astral.sh/uv/) 0.13.5 (`pyproject.toml` pins it) and Node 24.

```sh
uv sync --frozen --extra cpu --extra app --extra dev   # for an NVIDIA GPU: cu132 (or cu126) instead of cpu
(cd tools/scan-chart && npm ci)   # the offline chart check (scan-chart, as used by Chorus Encore)
bash eval/tools/autochart/setup.sh   # the guitar and bass engines and their models, 2 GB; run again, it fetches only what is missing
uv run songcharter chart "song.mp3" --out "Songs/Artist - Title"
```

Without `setup.sh`, add `--instruments drums` for the drums alone, or `--instruments bass,drums --engine fretformer2`: the
engine from 0.5 leaves the bass to songcharter's own rules, which need no download.

The tests:

```sh
SONGCHARTER_SCAN_CHART=$PWD/tools/scan-chart/scan.cjs uv run python -m pytest -q
```

`node tools/scan-chart/scan.cjs <song folder> --notes` prints what Clone Hero will read from a song folder:
whether it is playable, any issues, and every note with its time.

- `docs/DESIGN.md`: the design, and the evidence behind each choice.
- `docs/PROGRESS.json`: where things stand and what is next.
- `docs/CHANGES.md`: what changed in each version, for the player.
- `docs/guide/windows-wsl.md`: the template of each release's guide, which `packaging/release/build.sh` fills in.

## How timing stays exact

Everything is measured against one gapless decode of the input. `song.ogg` is encoded from those same samples,
with lead-in silence in front so tick 0 is a measure line, then decoded back and checked against them window by
window. A package is only written when the offset is under one sample.
