"""songcharter's local page (M4-04, DESIGN.md 4.5): a standard-library server on 127.0.0.1 (server.py), one chart at
a time as a child process group (jobs.py, proc.py) with how long it usually takes (estimate.py), and a vanilla-JS page
with no CDN and no build step (static/).

What the UI keeps is in $SONGCHARTER_HOME (`home`: the launcher sets it, ~/.local/share/songcharter by default):

    uploads/<16 hex>/<name><ext>, upload.json   a dropped song file (16 hex of its SHA-256), with its tags and length
    library/<16 hex>/<artist - title>/          the song folder a job builds (its .failed beside it)
    library/<16 hex>/v<N>/<artist - title>/     version N of it, charted differently (another seed, M8-14)
    logs/ui-<yyyyMMdd>.log, logs/job-<yyyyMMdd-HHmmss>.log
    doctor.json                                 the install's doctor report: the page's header
    exports/<name>.zip                          a zip the Done screen saved (M4-06)
    replaced/<stamp>/<artist - title>/          a chart that an install (M4-06) or the song charted again replaced
    ui.json                                     the page's settings: the Songs folder chosen (M4-06)
    state/update.json                           the update check's last answer, kept a day (updates.py, M5-07)
    state/queue.json, state/chart.pid           the queue's songs and the running chart (jobs.py, M8-10)
    state/feedback/<24 hex>.json                a chart's rating and marked spots, by its id (feedback.py, M8-14)
    state/versions.json                         each song's last seed that was a new number, and its engines' own (M8-14)
"""
from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    """$SONGCHARTER_HOME, else ~/.local/share/songcharter (the install's layout, M4-03)."""
    value = os.environ.get("SONGCHARTER_HOME")
    return Path(value).expanduser() if value else Path.home() / ".local" / "share" / "songcharter"
