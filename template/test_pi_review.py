r"""TEMPLATE — verdict-scanner regression tests.  Adapt per ../BUILD_GUIDE.md §4e.

These lock in the bug this design prevents: a REWORK review misread as SHIP because the scan picked a
non-decisive marker. Port to your test framework; keep the assertions. Run: <runtime> -m pytest -q
"""
import pi_review as p

M = p.DEFAULT_MARKERS


def test_decisive_last_marker_wins():
    # Mentions SHIP earlier but ends REWORK -> the decisive (last) marker must win.
    assert p.scan_markers("1. AREA: SHIP\n2. AREA: REWORK\nOVERALL: REWORK\n", M) == "OVERALL: REWORK"


def test_both_overall_markers_present_last_wins():
    # THE canonical case this design exists to prevent: BOTH real verdicts appear, the LAST one decides.
    # Test it both ways so the decision isn't accidentally order-independent.
    assert p.scan_markers("Looks shippable... OVERALL: SHIP\nOn reflection, no: OVERALL: REWORK\n", M) == "OVERALL: REWORK"
    assert p.scan_markers("Leaning OVERALL: REWORK\n...but the fix landed: OVERALL: SHIP\n", M) == "OVERALL: SHIP"


def test_bare_word_not_read_as_overall():
    # "AREA: SHIP" must NOT be read as the OVERALL verdict; only the real marker counts.
    assert p.scan_markers("1. AREA: SHIP\n2. AREA: SHIP\nOVERALL: REWORK\n", M) == "OVERALL: REWORK"


def test_brief_gate_markers_resolve():
    assert p.scan_markers("looks good\nREADY TO BUILD\n", M) == "READY TO BUILD"
    assert p.scan_markers("needs work\nREVISE FIRST\n", M) == "REVISE FIRST"


def test_no_marker_returns_none():
    assert p.scan_markers("no verdict at all", M) is None

# TODO(§4e): if you ever scan the raw transcript (not the clean sidecar), add a test that an echoed
# prompt listing BOTH markers is stripped before scanning.
