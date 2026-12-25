"""songcharter: make Clone Hero charts from audio."""

__version__ = "0.6.0"

# The commit a built songcharter was made from: `git archive` (packaging/release/build.sh) writes it here, as
# .gitattributes says; a checkout keeps the placeholder, and BUILD is "". doctor and the page show it, as two builds
# of one version (a candidate and the release) are told apart by nothing else.
_COMMIT = "$Format:%H$"
BUILD = "" if _COMMIT.startswith("$") else _COMMIT[:10]
