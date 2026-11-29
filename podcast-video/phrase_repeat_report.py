#!/usr/bin/env python3
"""
Phrase Repeat Report — Stage 1 companion to humanize_transcript.py.

The humanizer swaps a fixed list of known scaffold phrases. This script finds
what it does NOT know about: any run of words in today's transcript that also
appeared in recent episodes, so Joe can see the leftover template before he
approves the dub. It also checks that the episode gives the listener something
to DO (at least two concrete action items between the transcript and outro).

Report only. It never edits a transcript.

History: previous episodes are archived to Google Drive and are online-only on
this Mac, so the script keeps its own plain-text cache in phrase_history/
(<date>.txt). Run with --save once per episode (Stage 1 does) and the cache
fills itself. It also reads any local <Content>/<date>-podcast/edit/transcript.md.

Usage:
  python3 phrase_repeat_report.py --transcript edit/source_transcript/transcripts/<stem>.humanized.json \\
      --date 2026-10-16 [--outro outro.txt] [--format html|md|json] [--save]
"""

import argparse
import html
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
HISTORY_DIR = SCRIPT_DIR / "phrase_history"
CONTENT_ROOT = Path.home() / "Documents" / "AgenticOS" / "JoeBuildsSystems" / "Content"
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")

STOP = set("""a an the and or but so if then than that this these those it its it's i i'm i've you you're
your we we're our they them their he she is are was were be been being am do does did done to of in on at for
with as by from up out into about just like yeah right okay oh um uh really very not no yes can could would
should will have has had what when where who how why which there here more most some any all one""".split())

ACTION_CUES = re.compile(
    r"\b(try this|do this|here'?s what to do|start by|open (up )?(your|a|the)|you can (ask|open|set|turn|paste|type|"
    r"start|try|use|add|write|run|check)|go (to|into)|paste|type in|this week|tonight|first thing|step (one|1|two|2)|"
    r"before you (send|run|publish|install)|ask it to|set (up|a)|turn on|turn off|make a (list|copy)|"
    r"takes? (about )?(five|ten|10|5|two|2|three|3) minutes)\b",
    re.IGNORECASE,
)


def load_text(path: Path) -> str:
    raw = path.read_text()
    if path.suffix == ".json":
        data = json.loads(raw)
        return "".join(w.get("text", "") for w in data.get("words", []))
    # transcript.md: drop the heading/metadata block before "## Transcript"
    if "## Transcript" in raw:
        raw = raw.split("## Transcript", 1)[1]
    return raw


def tokens(text: str) -> list[str]:
    text = re.sub(r"\[[^\]]*\]", " ", text)
    return re.findall(r"[a-z0-9']+", text.lower())


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text)) if s.strip()]


def load_history(current_date: str, recent: int) -> dict[str, list[str]]:
    found: dict[str, Path] = {}
    if HISTORY_DIR.exists():
        for p in HISTORY_DIR.glob("*.txt"):
            m = DATE_RE.search(p.name)
            if m:
                found[m.group(1)] = p
    if CONTENT_ROOT.exists():
        for d in CONTENT_ROOT.glob("*-podcast"):
            m = DATE_RE.search(d.name)
            t = d / "edit" / "transcript.md"
            if m and m.group(1) not in found and t.exists():
                found[m.group(1)] = t
    dates = sorted(k for k in found if k < current_date)[-recent:]
    out = {}
    for k in dates:
        try:
            out[k] = tokens(load_text(found[k]))
        except Exception as e:  # online-only or unreadable file: skip it, say so
            print(f"[warn] could not read history for {k}: {e}", file=sys.stderr)
    return out


def repeated_runs(cur: list[str], history: dict[str, list[str]], n: int):
    """Maximal runs of today's tokens covered by an n-gram that also appears in a prior episode."""
    grams: dict[tuple, set] = defaultdict(set)
    for date, toks in history.items():
        for i in range(len(toks) - n + 1):
            grams[tuple(toks[i:i + n])].add(date)
    covered = [None] * len(cur)
    for i in range(len(cur) - n + 1):
        g = tuple(cur[i:i + n])
        if g in grams:
            for j in range(i, i + n):
                covered[j] = covered[j] or set()
                covered[j] |= grams[g]
    runs, i = [], 0
    while i < len(cur):
        if covered[i] is None:
            i += 1
            continue
        j = i
        dates = set()
        while j < len(cur) and covered[j] is not None:
            dates |= covered[j]
            j += 1
        phrase = cur[i:j]
        content = [w for w in phrase if w not in STOP]
        if len(content) >= 2:
            runs.append({"phrase": " ".join(phrase), "episodes": sorted(dates), "words": len(phrase)})
        i = j
    return runs


def action_items(transcript_text: str, outro_text: str):
    hits = []
    for src, text in (("episode", transcript_text), ("outro", outro_text)):
        for s in sentences(text):
            if ACTION_CUES.search(s) and 4 <= len(s.split()) <= 60:
                hits.append({"where": src, "sentence": s})
    return hits


def render_html(rep: dict) -> str:
    o = ['<section class="phrase-repeat"><h3>Repeated from recent episodes</h3>']
    o.append(f"<p>Compared with {len(rep['compared_with'])} earlier episode(s): {html.escape(', '.join(rep['compared_with']) or 'none cached yet')}.</p>")
    if not rep["compared_with"]:
        o.append("<p>No history cached yet, so nothing to compare. This run is saved for tomorrow.</p>")
    elif not rep["repeats"]:
        o.append("<p>No repeated runs of 5+ words found.</p>")
    else:
        o.append("<ul>")
        for r in rep["repeats"][:15]:
            o.append(f"<li>&ldquo;{html.escape(r['phrase'])}&rdquo; &mdash; also in {len(r['episodes'])} earlier episode(s) ({html.escape(', '.join(r['episodes'][-3:]))})</li>")
        o.append("</ul>")
    a = rep["action_items"]
    status = "OK" if len(a) >= 2 else "LOW"
    o.append(f"<h3>Action items for the listener ({status}: {len(a)} found)</h3>")
    if a:
        o.append("<ul>" + "".join(f"<li>[{html.escape(x['where'])}] {html.escape(x['sentence'])}</li>" for x in a[:8]) + "</ul>")
    else:
        o.append("<p>None detected. The outro's &ldquo;Try this today&rdquo; segment should supply 2-3 concrete steps.</p>")
    o.append("<p><em>Heuristic check: it looks for action wording, it does not judge quality.</em></p></section>")
    return "\n".join(o)


def render_md(rep: dict) -> str:
    lines = ["## Repeated from recent episodes", f"Compared with: {', '.join(rep['compared_with']) or 'none cached yet'}"]
    for r in rep["repeats"][:15]:
        lines.append(f"- \"{r['phrase']}\" (also in {len(r['episodes'])}: {', '.join(r['episodes'][-3:])})")
    lines.append(f"\n## Action items ({len(rep['action_items'])} found, need >= 2)")
    for x in rep["action_items"][:8]:
        lines.append(f"- [{x['where']}] {x['sentence']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcript", required=True, help="humanized transcript .json (or transcript.md)")
    ap.add_argument("--date", required=True)
    ap.add_argument("--outro", help="outro.txt, checked for action items")
    ap.add_argument("--recent", type=int, default=10)
    ap.add_argument("--min-n", type=int, default=5, help="shortest repeated run of words to report")
    ap.add_argument("--format", choices=["html", "md", "json"], default="md")
    ap.add_argument("--save", action="store_true", help="cache this transcript's text for future comparisons")
    args = ap.parse_args()

    text = load_text(Path(args.transcript))
    outro = Path(args.outro).read_text() if args.outro and Path(args.outro).exists() else ""
    cur = tokens(text)
    history = load_history(args.date, args.recent)
    repeats = repeated_runs(cur, history, args.min_n) if history else []
    repeats.sort(key=lambda r: (-len(r["episodes"]), -r["words"]))
    rep = {
        "date": args.date,
        "compared_with": sorted(history),
        "repeats": repeats,
        "action_items": action_items(text, outro),
    }
    if args.save:
        HISTORY_DIR.mkdir(exist_ok=True)
        (HISTORY_DIR / f"{args.date}.txt").write_text(re.sub(r"\s+", " ", text).strip())
    out = {"html": render_html, "md": render_md, "json": lambda r: json.dumps(r, indent=2)}[args.format](rep)
    print(out)


if __name__ == "__main__":
    main()
