#!/usr/bin/env python3
"""Copy speaker labels from a well-diarized transcript onto an edited one.

Use when the wording of a humanized/claim-fixed transcript is settled but its
speaker_id labels are bad (e.g. made from the local pitch engine). The text is
never changed: only each word's speaker_id.

Matching: words are aligned by normalized text (difflib). A matched word takes
the reference word's speaker. Unmatched words (swapped or rewritten phrases)
take the reference speaker at their own time, shifted by the median offset of
matched words.

Usage:
    relabel_speakers.py --base humanized.json --reference scribe.json --out relabeled.json
Prints a summary (words relabeled, share changed) to stderr.
"""
import argparse, bisect, difflib, json, re, statistics, sys
from pathlib import Path

norm = lambda t: re.sub(r"[^a-z0-9']", "", t.lower())


def words_of(d):
    return [w for w in d["words"] if w.get("type", "word") == "word"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--reference", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    base = json.loads(Path(a.base).read_text())
    ref = json.loads(Path(a.reference).read_text())
    bw, rw = words_of(base), words_of(ref)
    sm = difflib.SequenceMatcher(a=[norm(w["text"]) for w in bw], b=[norm(w["text"]) for w in rw], autojunk=False)
    match = {}
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            match[blk.a + k] = blk.b + k
    offs = [rw[j]["start"] - bw[i]["start"] for i, j in match.items()]
    off = statistics.median(offs) if offs else 0.0
    starts = [w["start"] for w in rw]
    ends = [w["end"] for w in rw]

    def at_time(t):
        k = bisect.bisect_right(starts, t) - 1
        k = max(0, min(k, len(rw) - 1))
        if k + 1 < len(rw) and t - ends[k] > starts[k + 1] - t:
            k += 1
        return rw[k]["speaker_id"]

    changed = 0
    for i, w in enumerate(bw):
        new = rw[match[i]]["speaker_id"] if i in match else at_time((w["start"] + w["end"]) / 2 + off)
        if new != w.get("speaker_id"):
            changed += 1
        w["speaker_id"] = new
    # Snap: a speaker change that lands mid-sentence and covers only the last
    # 1-3 words of that sentence is a rewritten-phrase artifact; give those
    # words back to the previous speaker.
    END = re.compile(r'[.?!…]["\'”’)\]]*$')
    snapped = 0
    i = 1
    while i < len(bw):
        prev, cur = bw[i - 1], bw[i]
        if cur["speaker_id"] != prev["speaker_id"] and not END.search(prev["text"].strip()):
            j = i
            while j < len(bw) and bw[j]["speaker_id"] == cur["speaker_id"] and not END.search(bw[j]["text"].strip()):
                j += 1
            if j < len(bw) and bw[j]["speaker_id"] == cur["speaker_id"] and j - i + 1 <= 3:
                for k in range(i, j + 1):
                    bw[k]["speaker_id"] = prev["speaker_id"]
                snapped += j - i + 1
                i = j + 1
                continue
        i += 1
    changed += 0
    # spacing / audio_event entries follow the previous word's speaker
    last = None
    for w in base["words"]:
        if w.get("type", "word") == "word":
            last = w["speaker_id"]
        elif last is not None:
            w["speaker_id"] = last
    Path(a.out).write_text(json.dumps(base, ensure_ascii=False, indent=1))
    print(f"{len(match)}/{len(bw)} words matched by text, offset {off:+.2f}s; "
          f"{changed} speaker labels changed, {snapped} snapped to sentence end", file=sys.stderr)


if __name__ == "__main__":
    main()
