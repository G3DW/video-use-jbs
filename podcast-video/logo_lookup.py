#!/usr/bin/env python3
"""Stage a tool logo from the JBS styled logo library into a HyperFrames `public/` folder.

One library, one alias table: this wraps the video-style-recut skill's `jbs_logo.py`
(the same registry the ad-hoc cover generator uses; add tools with the add-styled-logo skill).

    from logo_lookup import stage_logo
    rel = stage_logo("Claude", public_dir)   # -> "logos/claude__flat-glow.png" or None

Returns None when the tool is not in the library. Callers must then LEAVE THE LOGO OUT
(never fetch or redraw one) and the miss is recorded in MISSES so the build can report it.
Override the script location with $JBS_LOGO_PY.
"""
import os
import subprocess
import sys
from pathlib import Path

JBS_LOGO_PY = Path(os.environ.get(
    "JBS_LOGO_PY",
    Path.home() / "Documents/AgenticOS/Skills/video-style-recut/scripts/jbs_logo.py"))
MISSES = []          # tool names that were not in the library (for the build report)
_CACHE = {}


def stage_logo(tool, public_dir, style="flat-glow", wordmark=False):
    """Copy the library PNG into <public_dir>/logos/ and return its path relative to public_dir."""
    key = (str(tool).lower(), str(public_dir), style, wordmark)
    if key in _CACHE:
        return _CACHE[key]
    rel = None
    if not JBS_LOGO_PY.exists():
        print(f"[warn] logo library script not found: {JBS_LOGO_PY}", file=sys.stderr)
    else:
        dest = Path(public_dir) / "logos"
        cmd = [sys.executable, str(JBS_LOGO_PY), str(tool), "--style", style,
               "--brand", "jbs", "--copy-to", str(dest)]
        if wordmark:
            cmd.append("--wordmark")
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            rel = "logos/" + Path(r.stdout.strip().splitlines()[-1]).name
        else:
            MISSES.append(str(tool))
            print(f"[warn] logo '{tool}' not in the library, leaving it out "
                  f"(add it with the add-styled-logo skill)", file=sys.stderr)
    _CACHE[key] = rel
    return rel


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: logo_lookup.py <tool> <public_dir> [style]")
    print(stage_logo(sys.argv[1], sys.argv[2], *(sys.argv[3:4] or [])) or "NOT IN LIBRARY")
