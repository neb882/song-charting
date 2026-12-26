# Songcharter 0.6.0 on your PC

*0.6.0 was released on 2026-12-25, before this was done. The files of `songcharter-0.6.0-try` with build 108ff83fbd are the
released ones, so these steps still hold.*

0.6.0 charts the guitar and bass with a new engine. In our tests it came closer to charts made by people. Whether its
charts are better to play is what you are asked to find out, before anybody else gets it.

This page has two parts: what **you** do (below), and what a **session connected to your PC** measures, if you connect
one (further down, not for you to read). At the end: how the files you were given are made.

## What you do

You were given a folder named `songcharter-0.6.0-try` with four files in it, and with it a **build**: ten letters and
digits. Put the folder in your **Downloads**.

Step 3 needs about 10 GB free on C:, and the copies you make in steps 1 and 2 take some room before it. To see what is
free: File Explorer, This PC.

Choose two or three songs that you charted with songcharter 0.5.1 and still have in Clone Hero, and have their song
files ready: **the same files** as then. Songs you know well are best, one of them fast.

To paste a line: copy it, right-click in the Ubuntu window, press Enter.

1. **Keep a copy of what songcharter has.** Let songcharter finish its list, then close its window. Open Ubuntu from the
   Start menu and paste:

   ```
   mkdir -p ~/songcharter-before-0.6 && cp -a ~/.local/share/songcharter/{library,state} ~/songcharter-before-0.6/ && echo Copied
   ```

   You should see: `Copied`.

2. **Keep a copy of your Clone Hero songs.** In Windows, find your Clone Hero **Songs** folder, right-click it, Copy,
   then paste it on the Desktop. You should see: a second Songs folder there. (Not enough room? Copy only the folders of
   the songs you chose.)

3. **Put 0.6.0 on.** Look at C: again first: it should still have about 10 GB free. Then, in the Ubuntu window, paste:

   ```
   cd "$(dirname "$(ls /mnt/c/Users/*/Downloads/songcharter-0.6.0-try/install.sh 2>/dev/null | head -n 1)")" && sha256sum -c SHA256SUMS && bash install.sh --from "$PWD"
   ```

   It asks "Continue? [Y/n]": press Enter. Just above that it names the size of a whole install (5 to 6 GB with an
   NVIDIA card), but most of it is on your PC already: it should download about 1 GB. You should see, near the end:
   `songcharter 0.6.0 is installed`. If not:
   - `No such file`: the folder is not in Downloads, or has another folder inside it.
   - `not enough free disk`: nothing was changed. Free some space on C:, then paste the line again.
   - Anything else: paste the same line again. It goes on from there.

4. **Open songcharter** from the Start menu (not by typing it in Ubuntu), and look at the very bottom of its page. You should see:
   `songcharter 0.6.0, build` and the ten letters and digits you were given. Other ones? Stop here and say so.

5. **Chart your songs again, one at a time.** Close Clone Hero and other games first. Drop a song file on the page, leave
   **New** ticked, and in the box **Title** add the word **NEW** at the end. Then press "Chart it". You should see, when
   it is done: `Guitar and bass: New.` Then press "Install into Clone Hero". It should not ask about replacing
   anything. If it does, the title has no NEW in it: press "Leave it", and chart the song again with it.

6. **Play both.** In Clone Hero, scan your songs again. Each song is there twice: as it was (0.5.1), and with NEW
   (0.6.0). Play one after the other, guitar and then bass, and look for:
   - notes that come late or early;
   - a stretch with no notes where the instrument plays;
   - notes while the guitar or the bass is not playing (before it comes in, or while it rests);
   - a run that is boring, or that nobody can play;
   - held notes that are missing, or that should not be held;
   - the bass: does it follow the song?

   **A song came out badly?** It is worth a second try, as each try comes out a little different: under "Your charts", press
   "Chart it differently" at its NEW chart, then "New (as now)". When you install that one, songcharter asks whether it may
   replace the first NEW chart: here, press "Replace it". The first one stays under "Your charts".

7. **Say what you found.** On songcharter's page, under "Your charts", open "How did it play?" at each chart, the old and
   the NEW one: give it 1 to 5, and mark the bad spots with the time that Clone Hero shows. You should see your rating in
   the chart's line.

8. **Send it.** At the bottom of the page press "Diagnostics", and send that file, with one sentence: would you want your
   songs charted this way? The file has the names of your songs and your notes in it, no music.

**How long it takes** on your PC is not known: nobody has run 0.6.0 on one like it. The new engine works on the
processor, also in a PC with a graphics card, so a song can take longer than you are used to, and it needs more memory (up to
about 4 GB for the engine alone). That is why no game should run the first time. The page says how long it thinks it needs, and corrects itself. Write down how long a song
took: "Charted in ..." on its screen.

**If songcharter says that "New" cannot be chosen,** some of its files did not arrive: close songcharter and paste the
line of step 3 again. Where songcharter speaks of "the install line", it means that line while you try 0.6.0.

### Back to 0.5.1

Whenever you like. Let songcharter finish its list first (0.5.1 cannot chart a song that still waits for the new engine:
it says that the song did not finish), close its window, open Ubuntu and paste:

```
cd ~ && curl -fsSLO https://github.com/neb882/song-charting/releases/download/v0.5.1/install.sh && echo "1e2afcc5332fd7f7a83b97437e9f9ad52e783eb63695b41c762da6e99c2e9259  install.sh" | sha256sum -c - && bash install.sh
```

You should see: `songcharter 0.5.1 is installed`. Your charts, also the NEW ones, your ratings and your Clone Hero songs
stay as they are. "Chart it differently" there is always the old engine, also on a chart that the new one made. The page
will not say which engine made a chart any more: the word NEW does. One exception: press "Chart it differently" there at
a NEW chart, and what you get is called NEW too, but the old engine made it.

### When 0.6.0 is released

Paste its install line from the release's page, **even though your songcharter says 0.6.0 already**: what you tried is
the version before the last corrections, and songcharter will not tell you, as both have the same number. The build at
the bottom of the page then changes.

---

## What a session connected to the PC measures

Only if the owner connects it, after step 4 above or in place of steps 1 to 4. For whoever runs it.

**Limits.** Publish nothing. Delete nothing: not a chart, not a work folder, not a download. Change no setting of Windows
or WSL. Never run the install while a song charts. The songs are the owner's: **no title, artist, file name, folder or
account name in anything that is sent back**, committed or kept: a song is `song 1` (ordinary, 3 to 5 minutes), `song 2`
(long, 8 minutes or more). No versions of his Windows, WSL or driver either: "new enough" or not. No lyrics, no audio.
The outputs below that hold names (marked *names*) are read there and never copied.

First, in the Ubuntu window: `H=~/.local/share/songcharter; mkdir -p ~/check; cd ~/check`

| | What | Command | Write down |
|---|---|---|---|
| 0 | The right build | `songcharter doctor \| sed -nE -e '/^build:/p' -e '/^doctor:/p' -e 's/^(the new engine: [^,]+).*/\1/p'` (three lines; the whole of `songcharter doctor` is *names*) | the build, and whether it is the commit handed over; `the new engine: ready` or not; `doctor: OK`, or how many problems, each in your own words |
| 1 | Disk | before the install: `df -BM --output=avail ~ /mnt/c; (cd $H && du -sm runtime)`; after it, the same, and `(cd $H/runtime/autochart && du -sm src3 models3)`; `grep -h -e "^lane " -e "^about " $H/logs/install-*.log \| tail -n 2` | free before and after; what the new engine takes (about 1.0 GB expected); what the installer said it needs, and whether that was enough |
| 2 | The update keeps everything | before the install, songcharter closed: `(cd $H && find library state -type f -print0 \| sort -z \| xargs -0 sha256sum) > before.txt` (*names*); after it, **before** songcharter is opened: the same into `after.txt`; `cmp before.txt after.txt && wc -l < after.txt` | the same or not, and the number of files; then on the page: do the ratings, "Your charts" and a list that waited look as before, and does each old chart say "the one from 0.5" |
| 3 | Memory | in a second Ubuntu window, from before "Chart it" until Done: the loop below, once for song 1 and once for song 2; in Windows, Task Manager > Memory, the highest "In use" and what "VmmemWSL" holds | the highest use (`sort -nk3 mem.txt \| tail -n 1`), the least left (`sort -nk2 mem.txt \| head -n 1`), swap used, the graphics card's highest; expected: the engine 4.1 to 4.4 GB on a long song, the rest 1.3 to 1.8 GB. Did songcharter or Windows say anything about memory? |
| 4 | Time | the page's first estimate, its "time left" every minute, "Charted in"; afterwards `sed -nE 's/^(\[[0-9]+\/[0-9]+\] [a-z]+): .*, ([0-9.]+ s)$/\1 \2/p' "$(ls -t $H/logs/job-*.log \| head -n 1)"` (the stages with their seconds; the log itself is *names*) | song 1 and song 2: length, first estimate, the real time, each stage's seconds, and how far off "time left" was at a quarter, half and three quarters |
| 5 | With the game open | Clone Hero open in its menu, then song 1 charted again ("Chart it differently", New); then a song played while it charts | time and memory as in 3 and 4; does the game stutter, does the chart finish |
| 6 | One song end to end | song 1, as the owner's steps 5 and 6 | the Done screen says that it passed its check, and `Guitar and bass: New.`; in the game: miss the guitar on purpose and its sound stops; "Built with Autochart" is on the page's foot and the engine's box, and opens its page |
| 7 | The one from 0.5 | song 1 with "The one from 0.5" ticked, Quick; while the guitar's stage runs, `/usr/lib/wsl/lib/nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv` | the guitar's stage ran on the graphics card (the log's guitar line, and nvidia-smi busy); its time; the Done screen says `Guitar and bass: the one from 0.5.` |

The loop for 3 (Ctrl+C ends it): the seconds, the memory left and the memory in use by all programs in Ubuntu (both in
kB), the graphics card's (MB).

```
while sleep 2; do echo "$(date +%s) $(awk '/^MemAvailable/ {print $2}' /proc/meminfo) $(cat /proc/[0-9]*/smaps_rollup 2>/dev/null | awk '/^Pss:/ {s += $2} END {print s}') $(/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)"; done > mem.txt
```

Send back the table's last column, with the build. A number that was not taken is "not measured".

---

## How the candidate is made and handed over

For the orchestrator. Never a release on GitHub, no tag.

1. The commit to build is one that has main in it, with the new engine's parts not trimmed by their stem (f3-trim), as
   a candidate without that would test charts that 0.6.0 will not make. On that very commit: CI green, the golden charts
   of both engines, and one real chart through the page. It is not written here, as writing it would make another: the
   build that is handed over names it.
2. Push that commit: the licence prompt links NOTICE.txt by it.
3. `bash packaging/release/build.sh 0.6.0 songcharter-0.6.0-try`, twice, into two folders: `diff -r` finds nothing. The
   folder is what he gets, as it is: he builds nothing. The build he compares with in step 4 is the commit's first ten
   digits.
4. He gets the folder, the build and a link to this page. `install.sh --from` over 0.5.1 is an update like any other:
   the older app goes, the library, the state and the Clone Hero folder are not touched.
5. After his yes, 0.6.0 is built again from main's commit. It has the same number and another build, and the installer
   puts it over the candidate (it compares the file, not the number); the page's notice will not offer it to him.
