"""Approval gate for paid ElevenLabs generation (dialogue, intro, re-transcription).

Daily-episode production may only spend ElevenLabs credits after Joe has
approved Stage 2 on the Command Center. The approve route sets the review
entry's status to "production_running"; until then (pending_review,
revision_requested, declined, ...) every paid step in this folder refuses to run.

The episode date is taken from any CLI argument or the working directory that
contains "<YYYY-MM-DD>-podcast", or from the PODCAST_DATE env var. Runs that are
not tied to a daily episode (ad-hoc audio) are not gated.

Override for a deliberate manual run: ELEVENLABS_APPROVAL_OVERRIDE=1
"""
import json
import os
import re
import sys
from pathlib import Path

REVIEW_DIR = Path(os.environ.get(
    "PODCAST_REVIEW_DIR",
    "/Users/joey_makes_stuff/Documents/AgenticOS/CommandCenter/data/morning-pulse/podcast-review",
))
_IN_PATH = re.compile(r"(\d{4}-\d{2}-\d{2})-podcast")
_PLAIN = re.compile(r"\d{4}-\d{2}-\d{2}")


def episode_date(argv=None):
    env = os.environ.get("PODCAST_DATE", "").strip()
    if _PLAIN.fullmatch(env):
        return env
    for text in [*(argv if argv is not None else sys.argv[1:]), os.getcwd()]:
        m = _IN_PATH.search(str(text))
        if m:
            return m.group(1)
    return None


def require_approval(step, argv=None):
    if os.environ.get("ELEVENLABS_APPROVAL_OVERRIDE") == "1":
        print(f"[approval-guard] {step}: ELEVENLABS_APPROVAL_OVERRIDE=1, skipping the approval check", file=sys.stderr)
        return
    date = episode_date(argv)
    if not date:
        return
    entry_path = REVIEW_DIR / f"{date}.json"
    status, revising = None, False
    try:
        entry = json.loads(entry_path.read_text())
        status = entry.get("status")
        revising = (entry.get("revision") or {}).get("state") == "running"
    except (OSError, ValueError):
        pass
    if status == "production_running" and not revising:
        return
    why = f'status is "{status}"' if status else f"no review entry at {entry_path}"
    if revising:
        why = "a claims revision is still running"
    print(
        f"[approval-guard] BLOCKED {step} for {date}: {why}. "
        "ElevenLabs credits are only spent after Stage 2 is approved on the Command Center "
        "(status production_running). Nothing was generated. "
        "For a deliberate manual run set ELEVENLABS_APPROVAL_OVERRIDE=1.",
        file=sys.stderr,
    )
    sys.exit(3)
