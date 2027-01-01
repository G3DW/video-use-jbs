#!/usr/bin/env python3
"""Scene-style episode video: full-screen designed scenes timed to the spoken words.

    scene_video.py check-plan --episode-dir DIR [--html edit/scene-plan.html]
        Stage 1 (free, no video needed): validate storyboard-plan.json and its anchor phrases.
    scene_video.py build --episode-dir DIR [--check-only] [--render]
        Stage 2, after `generate_broll.py stage`: write hf-broll/public/index.html (and, with
        --render, hf-broll/output.mp4). Then run `generate_broll.py finalize` as before.

Storyboard (storyboard-plan.json in Stage 1, copied to hf-broll/storyboard.json by `build`):
    {"style": "scenes", "sourceTranscript": "...",
     "opener": {"headline": "Invisible\\n*to AI?*", "question": "..."},
     "intro": [scene], "scenes": [scene], "outro": [scene],      # intro/outro: added in Stage 2
     "end": {"at": "...", "question": "...", "line": "..."}}      # added in Stage 2
Every scene has "type" and "at" (words copied from the transcript). Items may have "at" too;
without it they appear one after another. In text, *stars* mean accent colour, \\n a new line.
See SCENE_TYPES.md next to this file.
"""
import argparse
import datetime
import difflib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pictures
from logo_lookup import stage_logo

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "hf-broll-assets"
HYPERFRAMES = "hyperframes@0.10.82"  # the version this layout was checked with
W, H, FPS = 1920, 1080, 24


# ---------------------------------------------------------------------- colour
# JBS brand colours only (Joe, 2027-01-01): navy, slate and light gray surfaces; teal, sky and
# periwinkle accents. The set alternates by date; the cover workflow uses the same rule
# (CommandCenter server/lib/coverVertical.js). On light gray the accents are darkened to stay legible.
NAVY, SLATE, LIGHT, WHITE = "#1b2a3b", "#0f1c2b", "#ebf0f5", "#ffffff"
TEAL, SKY, PERI = "#4dd9c0", "#5bcfea", "#8b9fd4"


def _surfaces(accent, dark_accent):
    return {"dark": {"bg": NAVY, "card": SLATE, "fg": WHITE, "ac": accent, "pop": SKY, "dot": "#a8b8cc38"},
            "light": {"bg": LIGHT, "card": WHITE, "fg": NAVY, "ac": dark_accent, "pop": "#2d7f99", "dot": "#1b2a3b29"}}


# The board style (Joe, 2027-01-01): circuit-board motifs on a drafting sheet. One colour per title.
THEMES = {"teal": _surfaces(TEAL, "#1f7a6c"), "violet": _surfaces(PERI, "#4a5f9e")}
CYCLE = ("dark",)  # one board: a light sheet sliding past hides the captions mid-move


def theme_name(episode, board=None):
    """"theme" in the storyboard wins; otherwise the episode date picks."""
    if (board or {}).get("theme") in THEMES:
        return board["theme"]
    found = re.search(r"\d{4}-\d{2}-\d{2}", f'{(board or {}).get("date")} {Path(episode).name}')
    day = datetime.date.fromisoformat(found[0]) if found else datetime.date.today()
    return "violet" if (day - datetime.date(1970, 1, 1)).days % 2 == 0 else "teal"


def surfaces(theme, types):
    """One colour surface per scene. Art and the two logo screens stay on the dark one."""
    out, n = [], 0
    for t in types:
        if t in ("opener", "art", "end"):
            out.append(THEMES[theme]["dark"])
        else:
            out.append(THEMES[theme][CYCLE[n % len(CYCLE)]])
            n += 1
    return out


def colours(surface):
    return f'--bg:{surface["bg"]};--card:{surface["card"]};--fg:{surface["fg"]};--ac:{surface["ac"]};--pop:{surface["pop"]};--dot:{surface["dot"]}'


# The camera travels across one board from scene to scene (Joe, 2027-01-01): the next scene sits
# beside the current one and both slide together. A bus trace crosses the seam.
LEAD, TRAIL = 0.45, 0.4  # a move starts this long before a scene boundary and ends this long after
ROUTE = ((1, 0), (1, 0), (0, 1), (1, 0), (0, -1))  # right, right, down, right, up


def move(js, n, t, width, height, direction):
    """Pan from scene n-1 to scene n, which begins at t."""
    dx, dy = direction
    ease = f'duration:{LEAD + TRAIL:.2f},ease:"power2.inOut"'
    js.append(f'tl.fromTo("#s{n}p",{{x:{dx * width},y:{dy * height}}},{{x:0,y:0,{ease},immediateRender:false}},{t - LEAD:.3f});')
    js.append(f'tl.to("#s{n - 1}p",{{x:{-dx * width},y:{-dy * height},{ease}}},{t - LEAD:.3f});')


def bus(come, go):
    """Stubs of the board's bus at the edges the camera arrives from and leaves by."""
    def stub(d, leaving):
        if d is None:
            return ""
        dx, dy = d if leaving else (-d[0], -d[1])  # the edge this stub reaches
        x1, y1, x2, y2 = ((1810 if dx > 0 else 110, 212, 1920 if dx > 0 else 0, 212) if dx
                          else (1500, 985 if dy > 0 else 72, 1500, 1080 if dy > 0 else 0))
        return f'<path d="M{x1} {y1}L{x2} {y2}"/><circle cx="{x1}" cy="{y1}" r="11"/>'
    return f'<svg class="bus" viewBox="0 0 1920 1080" width="1920" height="1080">{stub(come, False)}{stub(go, True)}</svg>'


def root_ink(surface, t):
    """The logo, captions and progress bar sit above the scenes, so they follow by time."""
    return f'tl.set("#root",{{"--ink":"{surface["fg"]}","--hi":"{surface["ac"]}"}},{t:.3f});'


# ------------------------------------------------------------------ validation
class Problems(list):
    def text(self, where, value, chars, lines=1, required=True):
        if not value:
            if required:
                self.append(f"{where}: missing text")
            return
        parts = str(value).replace("*", "").split("\n")
        if len(parts) > lines:
            self.append(f"{where}: {len(parts)} lines, at most {lines}")
        for p in parts:
            if len(p) > chars:
                self.append(f'{where}: "{p}" is {len(p)} characters, at most {chars} a line')

    def number(self, where, value, spec, chars):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            self.append(f"{where}: needs a number, zero or more")
        elif len(amount(value, spec)) > chars:
            self.append(f'{where}: "{amount(value, spec)}" is longer than {chars} characters')

    def count(self, where, value, most, least=1):
        if not isinstance(value, list) or not least <= len(value) <= most:
            self.append(f"{where}: needs {least} to {most} entries")
            return []
        return value


def amount(value, spec, shown=None):
    """12480 -> "12,480", with the scene's prefix and suffix and the target's decimals."""
    decimals = len(str(value).partition(".")[2].rstrip("0"))
    return f'{spec.get("prefix", "")}{value if shown is None else shown:,.{decimals}f}{spec.get("suffix", "")}'


def check_panel(p, where, spec, compare=False):
    kind = spec.get("kind")
    if kind == "page":
        p.text(f"{where}.address", spec.get("address"), 34)
        p.text(f"{where}.title", spec.get("title"), 24, required=False)
        for i, r in enumerate(p.count(f"{where}.rows", spec.get("rows"), 3)):
            p.text(f"{where}.rows[{i}]", r.get("text"), 30)
        p.text(f"{where}.note", spec.get("note"), 40, required=False)
    elif kind == "code":
        p.text(f"{where}.label", spec.get("label"), 34)
        for i, r in enumerate(p.count(f"{where}.lines", spec.get("lines"), 6)):
            p.text(f"{where}.lines[{i}]", r.get("text"), 28)
    elif kind == "chat":
        p.text(f"{where}.prompt", spec.get("prompt"), 100)
        p.text(f"{where}.reply", spec.get("reply"), 70, required=False)
    elif kind == "box":
        p.text(f"{where}.label", spec.get("label"), 30, required=False)
        p.text(f"{where}.text", spec.get("text"), 60)
    elif kind == "bubbles" and not compare:
        for i, r in enumerate(p.count(f"{where}.items", spec.get("items"), 3)):
            p.text(f"{where}.items[{i}]", r.get("text"), 30)
        p.text(f"{where}.note", spec.get("note"), 40, required=False)
    elif kind == "grid" and not compare:
        pass
    else:
        p.append(f"{where}.kind: unknown or not allowed here: {kind!r}")


def validate(board, need_end, episode=None):
    p = Problems()
    if board.get("style") != "scenes":
        p.append('"style" must be "scenes"')
    opener = board.get("opener") or {}
    p.text("opener.headline", opener.get("headline"), 13, lines=3)
    p.text("opener.question", opener.get("question"), 60, required=False)
    if not board.get("scenes"):
        p.append('"scenes" is empty')
    for group in ("intro", "scenes", "outro"):
        for n, s in enumerate(board.get(group) or []):
            where, t = f"{group}[{n}]", s.get("type")
            if not s.get("at"):
                p.append(f'{where}: missing "at"')
            if t == "title":
                if s.get("side"):
                    p.text(f"{where}.title", s.get("title"), 14, lines=3)
                    p.text(f"{where}.sub", s.get("sub"), 30, lines=2, required=False)
                    check_panel(p, f"{where}.side", s["side"])
                else:
                    p.text(f"{where}.title", s.get("title"), 13, lines=3)
                    p.text(f"{where}.sub", s.get("sub"), 40, lines=2, required=False)
            elif t == "list":
                p.text(f"{where}.title", s.get("title"), 34)
                for i, r in enumerate(p.count(f"{where}.items", s.get("items"), 3)):
                    p.text(f"{where}.items[{i}].title", r.get("title"), 38)
                    p.text(f"{where}.items[{i}].hint", r.get("hint"), 55, required=False)
                p.text(f"{where}.note", s.get("note"), 70, required=False)
            elif t == "statement":
                p.text(f"{where}.text", s.get("text"), 24, lines=2)
                p.text(f"{where}.note", s.get("note"), 80, required=False)
            elif t == "compare":
                p.text(f"{where}.title", s.get("title"), 34)
                check_panel(p, f"{where}.left", s.get("left") or {}, compare=True)
                check_panel(p, f"{where}.right", s.get("right") or {}, compare=True)
                p.text(f"{where}.note", s.get("note"), 80, required=False)
            elif t == "search":
                p.text(f"{where}.title", s.get("title"), 34, required=False)
                p.text(f"{where}.query", s.get("query"), 44)
                for i, r in enumerate(s.get("results") or []):
                    p.text(f"{where}.results[{i}]", r.get("text"), 40)
                if len(s.get("results") or []) > 4:
                    p.append(f"{where}.results: at most 4")
                if s.get("answer"):
                    p.text(f"{where}.answer.who", s["answer"].get("who"), 20)
                    p.text(f"{where}.answer.text", s["answer"].get("text"), 50, lines=3)
                    if s.get("results"):
                        p.append(f"{where}: use results or answer, not both")
                p.text(f"{where}.note", s.get("note"), 60, required=False)
            elif t == "art":
                p.text(f"{where}.title", s.get("title"), 11, lines=3)
                p.text(f"{where}.sub", s.get("sub"), 30, lines=2, required=False)
            elif t == "chart":
                p.text(f"{where}.title", s.get("title"), 34)
                for i, r in enumerate(p.count(f"{where}.bars", s.get("bars"), 4, least=2)):
                    p.text(f"{where}.bars[{i}].label", r.get("label"), 10)
                    p.number(f"{where}.bars[{i}].value", r.get("value"), s, 6)
                p.text(f"{where}.note", s.get("note"), 50, required=False)
            elif t == "stat":
                p.number(f"{where}.value", s.get("value"), s, 9)
                p.text(f"{where}.label", s.get("label"), 34, lines=2)
                p.text(f"{where}.chip", s.get("chip"), 18, required=False)
            elif t in pictures.TYPES:
                pictures.validate(p, where, s, episode)
            else:
                p.append(f"{where}: unknown type {t!r}")
    end = board.get("end")
    if end or need_end:
        end = end or {}
        p.text("end.question", end.get("question"), 24, lines=2)
        p.text("end.line", end.get("line"), 60, required=False)
        if not end.get("at"):
            p.append('end: missing "at"')
    return p


# --------------------------------------------------------------------- anchors
def norm(word):
    return re.sub(r"[^a-z0-9]", "", word.lower())


def load_words(path):
    data = json.loads(Path(path).read_text())
    return [w for w in data["words"] if w.get("type", "word") == "word" and w.get("start") is not None]


class Anchors:
    def __init__(self, words):
        self.words = [norm(w["text"]) for w in words]
        self.times = [w["start"] for w in words]
        self.missing = []

    def find(self, phrase, after, where):
        """Index of the first word of `phrase` at or after word `after`, else None."""
        want = [x for x in (norm(w) for w in str(phrase).split()) if x]
        n = len(want)
        if not n:
            return None
        for i in range(after, len(self.words) - n + 1):
            if self.words[i:i + n] == want:
                return i
        best, score = None, 0.0  # the re-voiced transcript can differ by a word
        joined = " ".join(want)
        for i in range(after, len(self.words) - n + 1):
            r = difflib.SequenceMatcher(None, joined, " ".join(self.words[i:i + n])).ratio()
            if r > score:
                best, score = i, r
        if score >= 0.82:
            return best
        self.missing.append(f'{where}: "{phrase}" not found after {self.times[min(after, len(self.times)-1)]:.1f}s')
        return None


def timed_scenes(board, anchors):
    """[(where, scene, start_seconds, word_index)] in spoken order."""
    out, pos = [], 0
    for group in ("intro", "scenes", "outro"):
        for n, s in enumerate(board.get(group) or []):
            i = anchors.find(s["at"], pos, f"{group}[{n}]")
            if i is None:
                continue
            out.append((f"{group}[{n}]", s, max(anchors.times[i] - 0.15, 0.0), i))
            pos = i + 1
    if board.get("end"):
        i = anchors.find(board["end"]["at"], pos, "end")
        if i is not None:
            out.append(("end", dict(board["end"], type="end"), anchors.times[i] - 0.15, i))
    return out


# --------------------------------------------------------------------- drawing
def mark(text):
    t = html.escape(str(text))
    t = re.sub(r"\*(.+?)\*", r"<em>\1</em>", t, flags=re.S)
    return t.replace("\n", "<br>")


class Scene:
    """Collects one scene's markup and GSAP calls."""

    def __init__(self, sid, where, start, end, index, anchors):
        self.sid, self.where, self.start, self.end = sid, where, start, end
        self.index, self.anchors = index, anchors
        self.js, self.n, self.auto = [], 0, 0
        self.surface, self.theme, self.variant = THEMES["violet"]["dark"], "violet", 0

    def id(self):
        self.n += 1
        return f"{self.sid}e{self.n}"

    def when(self, at=None, default=None):
        if at:
            i = self.anchors.find(at, self.index, f"{self.where} item")
            if i is not None:
                return round(min(max(self.anchors.times[i] - 0.1, self.start + 0.1), self.end - 0.9), 3)
        if default is None:
            default = self.start + 0.5 + 0.9 * self.auto
            self.auto += 1
        return round(min(default, self.end - 0.9), 3)

    def show(self, el, t, y=30):
        self.js.append(f'tl.from("#{el}",{{y:{y},opacity:0,duration:.46,ease:"power3.out"}},{t});')

    def to(self, el, t, props, d=0.45):
        self.js.append(f'tl.to("#{el}",{{{props},duration:{d}}},{t});')

    def typed(self, el, text, t, seconds):
        seconds = max(min(seconds, self.end - t - 0.5), 0.6)
        for i in range(len(text) + 1):
            part = text[:i] + ("|" if i < len(text) else "")
            self.js.append(f'tl.set("#{el}",{{textContent:{json.dumps(part)}}},{round(t + seconds * i / len(text), 3)});')

    def counting(self, el, value, spec, t, seconds):
        """Ease-out count from zero, one text change per frame so every render matches."""
        seconds = max(min(seconds, self.end - t - 0.5), 0.4)
        steps = max(round(seconds * FPS), 1)
        for i in range(steps + 1):
            shown = value * (1 - (1 - i / steps) ** 3)
            self.js.append(f'tl.set("#{el}",{{textContent:{json.dumps(amount(value, spec, shown))}}},{round(t + seconds * i / steps, 3)});')

    def chart(self, spec, height):
        """Bars rise one after another from the baseline; the marked one turns orange."""
        top = max(max(b["value"] for b in spec["bars"]), 1e-9)
        cols, last = [], self.start
        for n, b in enumerate(spec["bars"]):
            t = self.when(b.get("at"), self.start + 0.6 + 0.35 * n)
            bar, number = self.id(), self.id()
            self.js.append(f'tl.from("#{bar}",{{scaleY:0,transformOrigin:"bottom",duration:.9,ease:"back.out(1.4)"}},{t});')
            self.show(number, t, 12)
            self.counting(number, b["value"], spec, t, 0.8)
            last = max(last, t)
            if b.get("highlight"):
                mark_bar = (bar, number)
            cols.append(f'<div class="col-bar"><b id="{number}">{amount(b["value"], spec, 0)}</b>'
                        f'<i id="{bar}" style="height:{max(round(height * b["value"] / top), 6)}px"></i><span>{mark(b["label"])}</span></div>')
        if any(b.get("highlight") for b in spec["bars"]):
            when = round(min(last + 1.1, self.end - 0.6), 3)
            self.to(mark_bar[0], when, f'backgroundColor:"{self.surface["pop"]}"')
            self.to(mark_bar[1], when, f'color:"{self.surface["pop"]}"')
        return f'<div class="chart">{"".join(cols)}</div>'

    def block(self, cls, inner, style="", at=None, default=None, el=None):
        el = el or self.id()
        t = self.when(at, default)
        self.show(el, t)
        return f'<div class="{cls}" id="{el}" style="{style}">{inner}</div>'

    def effect(self, el, item, t):
        kind = item.get("mark")
        if not kind:
            return ""
        at = self.when(item.get("markAt"), t + 0.7)
        if kind == "highlight":
            self.to(el, at, 'backgroundColor:"#e8c26a",color:"#1b2a3b"')
        elif kind == "strike":
            line = self.id()
            self.js.append(f'tl.from("#{line}",{{scaleX:0,transformOrigin:"left",duration:.4}},{at});')
            return f'<i class="x" id="{line}"></i>'
        elif kind == "dim":
            self.to(el, at, "opacity:.3")
        return ""

    def rows(self, items, cls, key="text"):
        out = []
        for item in items:
            el, t = self.id(), self.when(item.get("at"))
            self.show(el, t, 14)
            extra = self.effect(el, item, t)
            out.append(f'<div class="{cls}" id="{el}">{mark(item[key]) or "&nbsp;"}{extra}</div>')
        return "".join(out)


def panel(sc, spec, box, public):
    left, top, w, h = box
    kind, el = spec["kind"], sc.id()
    at = sc.when(spec.get("at"), sc.start + 0.25)
    pos = f"left:{left}px;top:{top}px;width:{w}px;height:{h}px"
    if kind == "box":
        sc.show(el, at)
        label = f'<small>{mark(spec["label"])}</small>' if spec.get("label") else ""
        return f'<div class="box{" go" if spec.get("accent") else ""}" id="{el}" style="{pos};height:auto">{label}{mark(spec["text"])}</div>'
    if kind == "bubbles":
        out = []
        for i, item in enumerate(spec["items"]):
            out.append(sc.block("bubble", mark(item["text"]), f"left:{left}px;top:{300 + 150 * i}px", item.get("at")))
        if spec.get("note"):
            out.append(sc.block("note", mark(spec["note"]), f"left:{left}px;top:770px"))
        return "".join(out)
    if kind == "grid":
        out = []
        step = max(min((sc.end - at - 1.5) / 24, 0.45), 0.08)
        for i in range(24):
            t = sc.id()
            sc.show(t, round(at + step * i, 3), 18)
            out.append(f'<div class="tile" id="{t}" style="left:{930 + (i % 6) * 138}px;top:{240 + (i // 6) * 152}px"><i></i><i></i><i></i></div>')
        return "".join(out)
    sc.show(el, at)
    light, label, body = panel_body(sc, spec, at, public)
    return f'<div class="panel{light}" id="{el}" style="{pos}"><div class="ptab">● ● ● &nbsp; {html.escape(label)}</div><div class="pbody">{body}</div></div>'


def panel_body(sc, spec, at, public):
    """(extra class, tab label, inner html) of a page, code or chat window."""
    kind, light = spec["kind"], ""
    if kind == "page":
        light = " light"
        label = spec["address"]
        body = (f'<div class="ptitle">{mark(spec["title"])}</div>' if spec.get("title") else "") + sc.rows(spec["rows"], "item")
        if spec.get("note"):
            body += f'<div class="note2">{mark(spec["note"])}</div>'
    elif kind == "code":
        label = spec["label"]
        body = f'<div class="code">{sc.rows(spec["lines"], "cl")}</div>'
    else:  # chat
        label = spec.get("who", "Claude")
        icon = stage_logo(spec.get("who", "Claude"), public)
        img = f'<img src="{icon}">' if icon else ""
        q, t = sc.id(), sc.when(spec.get("promptAt"), at + 0.6)
        sc.typed(q, spec["prompt"], t, len(spec["prompt"]) / 16)
        body = f'<div class="who">{img}Your prompt</div><div class="prompt" id="{q}"></div>'
        if spec.get("reply"):
            body += sc.block("reply", mark(spec["reply"]), at=spec.get("replyAt"), default=sc.end - 2.5)
    return light, label, body


def text_size(text, biggest, width):
    longest = max(len(line) for line in str(text).replace("*", "").split("\n"))
    return min(biggest, int(width / (max(longest, 1) * 0.5)))


def half(sc, spec, x, height, public):
    """One side of a comparison: an area marked by corner brackets, no window chrome."""
    kind, el = spec["kind"], sc.id()
    at = sc.when(spec.get("at"), sc.start + 0.25)
    sc.show(el, at)
    if kind == "box":
        label = f'<small>{mark(spec["label"])}</small>' if spec.get("label") else ""
        inner = f'{label}<div class="say-big">{mark(spec["text"])}</div>'
    else:
        _, label, body = panel_body(sc, spec, at, public)
        inner = body if kind == "chat" else f'<small>{html.escape(label)}</small>{body}'
    return f'<div class="half brk {kind}" id="{el}" style="left:{x}px;height:{height}px">{inner}</div>'


def side_panel(sc, spec, public):
    """The object beside a title."""
    kind = spec["kind"]
    if kind == "grid":
        return panel(sc, spec, (0, 0, 0, 0), public)
    at = sc.when(spec.get("at"), sc.start + 0.25)
    if kind == "box":
        label = f'<small>{mark(spec["label"])}</small>' if spec.get("label") else ""
        return sc.block("slab brk", f'{label}<div>{mark(spec["text"])}</div>', "", spec.get("at"), at)
    if kind == "bubbles":
        out = [sc.block("say", mark(item["text"]), at=item.get("at")) for item in spec["items"]]
        if spec.get("note"):
            out.append(sc.block("talk-note", mark(spec["note"])))
        return f'<div class="talk">{"".join(out)}</div>'
    el = sc.id()
    sc.show(el, at)
    light, label, body = panel_body(sc, spec, at, public)
    if kind == "chat":
        return f'<div class="talk chat" id="{el}">{body}</div>'
    return f'<div class="sheet {kind}" id="{el}"><small>{html.escape(label)}</small>{body}</div>'


def draw(sc, s, public, art):
    t = s["type"]
    out = []
    def head():
        """The title block, top left, with a trace running out of it."""
        trace = sc.id()
        sc.js.append(f'tl.from("#{trace}",{{strokeDashoffset:100,duration:.7,ease:"power2.out"}},{sc.start + 0.3:.3f});')
        return sc.block("mid", mark(s["title"]) + '<svg class="lead" viewBox="0 0 240 70"><path id="' + trace + '" pathLength="100" '
                        'd="M9 60H70L110 20H225"/><circle cx="9" cy="60" r="8"/><circle cx="225" cy="20" r="8"/></svg>',
                        default=max(sc.start - 0.35, 0))
    if t in pictures.TYPES:
        picture = pictures.draw(sc, s, False, sc.episode)
        return picture + head()
    if t == "title":
        lines = s["title"].replace("*", "").split("\n")
        size = 132 if max(map(len, lines)) <= 12 else 112
        sub = sc.block("sub", mark(s["sub"]), at=s.get("subAt"), default=sc.start + 1.4) if s.get("sub") else ""
        wide = "" if s.get("side") else " wide"
        if wide:
            size = text_size(s["title"], 180, 1500)
        out.append(sc.block(f"left{wide}", f'<div style="font-size:{size}px;line-height:1">{mark(s["title"])}</div>{sub}', at=None, default=max(sc.start - 0.35, 0)))
        if s.get("side"):
            out.append(side_panel(sc, s["side"], public))
    elif t == "list":
        out.append(head())
        note = s.get("note")
        path = sc.variant % 2 == 1 and len(s["items"]) > 1
        wide = 1760 // len(s["items"])
        if path:
            out.append(f'<div class="line" style="left:{80 + wide // 2}px;width:{wide * (len(s["items"]) - 1)}px"></div>')
        else:
            out.append(f'<div class="spine" style="height:{200 * (len(s["items"]) - 1)}px"></div>')
        for n, item in enumerate(s["items"]):
            el, at = sc.id(), sc.when(item.get("at"))
            sc.show(el, at)
            hint = f'<div class="hint">{mark(item["hint"])}</div>' if item.get("hint") else ""
            text = f'<div><div class="bt">{mark(item["title"])}</div>{hint}</div>'
            if path:
                out.append(f'<div class="step" id="{el}" style="left:{80 + wide * n}px;width:{wide}px"><div class="dot">{n + 1}</div>{text}</div>')
            else:
                out.append(f'<div class="band" id="{el}" style="top:{250 + 200 * n}px"><span class="n">{n + 1}</span>{text}</div>')
        if note:
            out.append(sc.block("note warn", mark(note), "left:140px;top:870px", s.get("noteAt"), sc.end - 3))
    elif t == "statement":
        size = text_size(s["text"], 185, 1600)
        out.append(sc.block("giant", mark(s["text"]), f"font-size:{size}px", s.get("textAt"), sc.start + 0.2 if s.get("textAt") else max(sc.start - 0.35, 0)))
        if s.get("note"):
            out.append(sc.block("under", mark(s["note"]), "", s.get("noteAt"), sc.start + 1.2))
    elif t == "compare":
        out.append(head())
        height = 570 if s.get("note") else 640
        out.append(half(sc, s["left"], 110, height, public))
        out.append(half(sc, s["right"], 990, height, public))
        if s.get("note"):
            out.append(sc.block("note", mark(s["note"]), "left:140px;top:870px", s.get("noteAt"), sc.start + 1.5))
    elif t == "search":
        low = not (s.get("results") or s.get("answer"))
        top = 400 if low else 215
        if s.get("title") and low:
            out.append(head())
        q, at = sc.id(), sc.when(s.get("queryAt"), sc.start + 0.3)
        sc.typed(q, s["query"], at, len(s["query"]) / 14)
        out.append(f'<div class="ask" style="top:{top}px"><span class="lens"></span><span id="{q}"></span></div>')
        if s.get("results"):
            rows = []
            for n, item in enumerate(s["results"]):
                el = sc.id()
                sc.show(el, sc.when(item.get("at"), at + 2.2 + 0.35 * n))
                rows.append(f'<div class="result" id="{el}"><span>{n + 1}</span>{mark(item["text"])}</div>')
            out.append(f'<div class="results">{"".join(rows)}</div>')
        if s.get("answer"):
            a = s["answer"]
            icon = stage_logo(a["who"], public)
            img = f'<img src="{icon}">' if icon else ""
            out.append(sc.block("answer", f'<div class="who">{img}{html.escape(a["who"])} might say…</div><div class="quote">{mark(a["text"])}</div>',
                                at=a.get("at"), default=at + 2.0))
        if s.get("strike"):
            line = sc.id()
            sc.js.append(f'tl.from("#{line}",{{scaleX:0,transformOrigin:"left",duration:.4}},{sc.when(s.get("strikeAt"), at + 2.6)});')
            out.append(f'<div class="strike" id="{line}" style="top:{top + 74}px"></div>')
        if s.get("note"):
            out.append(sc.block("note big-note", mark(s["note"]), "left:180px;top:640px", s.get("noteAt"), sc.start + 3))
    elif t == "chart":
        out.append(head())
        out.append(f'<div class="chart-wide">{sc.chart(s, 390)}</div>')
        if s.get("note"):
            out.append(sc.block("note warn", mark(s["note"]), "left:140px;top:866px", s.get("noteAt"), sc.start + 3))
    elif t == "stat":
        at = sc.when(s.get("valueAt"), sc.start + 0.3)
        number = sc.id()
        sc.show(number, at)
        sc.counting(number, s["value"], s, at, 1.6)
        out.append(f'<div class="stat-num" id="{number}">{amount(s["value"], s, 0)}</div>')
        out.append(sc.block("stat-label", mark(s["label"]), at=s.get("labelAt"), default=at + 1.4))
        if s.get("chip"):
            out.append(f'<div class="stat-chip-row">{sc.block("chip", mark(s["chip"]), at=s.get("chipAt"), default=at + 2.1)}</div>')
    elif t == "art":
        if art:
            el = sc.id()
            sc.show(el, sc.start + 0.05, 0)
            out.append(f'<img class="art" id="{el}" src="{art}">')
        sub = f'<div class="sub">{mark(s["sub"])}</div>' if s.get("sub") else ""
        out.append(sc.block("left", f'<div style="font-size:130px;line-height:1">{mark(s["title"])}</div>{sub}', default=sc.start + 0.3))
    elif t == "end":
        out.append(sc.block("endlogo", "", default=sc.start + 0.1))
        out.append(sc.block("endq", mark(s["question"]), default=sc.start + 1.3))
        out.append(sc.block("endn", mark(s.get("line", "Comment below · Joe Builds Systems")), default=sc.start + 3))
    return "".join(out)


def captions(words, duration):
    groups, g = [], []
    for w in words:
        if g and (len(g) >= 7 or sum(len(x["text"]) + 1 for x in g) + len(w["text"]) > 44
                  or g[-1]["text"].endswith((".", "?", "!")) or w["start"] - g[-1]["end"] > 0.45):
            groups.append(g)
            g = []
        g.append(w)
    groups.append(g)
    out, js = [], []
    for i, g in enumerate(groups):
        a = g[0]["start"]
        b = groups[i + 1][0]["start"] if i + 1 < len(groups) else duration
        spans = []
        for j, w in enumerate(g):
            spans.append(f'<span id="w{i}_{j}">{html.escape(w["text"])}</span> ')
            pass  # captions stay one colour (Joe, 2027-01-01)
        out.append(f'<div id="c{i}" class="clip cap" data-track-kind="captions" data-start="{a}" data-duration="{round(b - a, 4)}" data-track-index="2">{"".join(spans)}</div>')
    return out, js


def opener_art(episode, board, public):
    """The episode's own cover art. Only the `graphic` layout keeps the art clear of the headline."""
    opener = board.get("opener") or {}
    src = None
    if opener.get("art"):
        src = episode / opener["art"]
    else:
        for name in ("youtube-info-draft.md", "youtube-info.md"):
            f = episode / name
            if f.exists() and re.search(r"^1\..*layout:\s*graphic", f.read_text(), re.M | re.I):
                found = sorted(episode.glob("thumbnails/option-1.*"))
                src = found[0] if found else None
                break
    if not src or not src.exists():
        print("[info] no graphic-layout cover art: the opener is headline only")
        return None
    dest = public / "images" / ("cover-art" + src.suffix.lower())
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, dest)
    print(f"[info] opener art: {src.name}")
    return "images/" + dest.name


CSS = """
@font-face{font-family:Nunito;src:url(fonts/Nunito-400-900.woff2);font-weight:400 900}
@font-face{font-family:Mono;src:url(fonts/JetBrainsMono.ttf)}
*{box-sizing:border-box}body{margin:0;background:#0f1c2b;color:#fff;font:900 52px/1.12 Nunito,sans-serif}
#root{position:relative;width:1920px;height:1080px;overflow:hidden}
.scene{position:absolute;inset:0;color:var(--fg)}em{font-style:normal;color:inherit}
.pan{position:absolute;inset:0;overflow:hidden;background:var(--bg) radial-gradient(var(--dot) 2px,transparent 2px) 0 0/40px 40px}
.bus{position:absolute;left:0;top:0}.bus path{fill:none;stroke:#8b9fd4;stroke-width:5}.bus circle{fill:var(--bg);stroke:#8b9fd4;stroke-width:5}
.frame{position:absolute;left:50px;top:50px;width:1820px;height:980px;border:3px solid #8b9fd4;z-index:4;pointer-events:none}
.pins{position:absolute;right:90px;top:1018px;width:224px;height:24px;z-index:4;background:repeating-linear-gradient(90deg,#8b9fd4 0 12px,transparent 12px 28px)}
.brk{--k:var(--ac);background:linear-gradient(var(--k),var(--k)) 0 0/56px 5px,linear-gradient(var(--k),var(--k)) 0 0/5px 56px,linear-gradient(var(--k),var(--k)) 100% 0/56px 5px,linear-gradient(var(--k),var(--k)) 100% 0/5px 56px,linear-gradient(var(--k),var(--k)) 0 100%/56px 5px,linear-gradient(var(--k),var(--k)) 0 100%/5px 56px,linear-gradient(var(--k),var(--k)) 100% 100%/56px 5px,linear-gradient(var(--k),var(--k)) 100% 100%/5px 56px;background-repeat:no-repeat}
.logo{position:absolute;top:84px;right:90px;width:130px;height:90px;z-index:5;background:var(--ink);opacity:.8;mask:url(images/jbs-monogram.png) center/contain no-repeat}
.cap{position:absolute;top:952px;width:100%;text-align:center;font:750 46px/1.2 Nunito;color:var(--ink)}
#progress{position:absolute;bottom:0;height:7px;background:var(--hi);width:100%}
.left{position:absolute;left:140px;top:250px;width:760px;letter-spacing:-6px}.left.wide{width:1640px;top:280px}
.sub{font-size:44px;font-weight:700;line-height:1.3;letter-spacing:0;margin-top:38px;opacity:.8}
.mid{position:absolute;left:50px;top:50px;height:120px;padding:0 52px;font-size:58px;letter-spacing:-1px;line-height:114px;white-space:nowrap;background:var(--card);border:3px solid #8b9fd4}
.lead{position:absolute;left:100%;top:58px;width:240px;height:70px;margin-left:-9px;overflow:visible}.lead path{fill:none;stroke:#8b9fd4;stroke-width:5;stroke-dasharray:100}.lead circle{fill:var(--bg);stroke:#8b9fd4;stroke-width:5}
.giant{position:absolute;left:140px;top:200px;line-height:1.05;letter-spacing:-6px;white-space:nowrap}
.under{position:absolute;left:140px;top:720px;width:1640px;font:800 50px/1.25 Nunito;opacity:.8}
.spine{position:absolute;left:190px;top:300px;width:5px;background:var(--ac)}
.band{position:absolute;left:150px;display:flex;align-items:center;gap:56px;height:100px}
.band .n,.dot{flex:none;display:flex;align-items:center;justify-content:center;border-radius:50%;background:var(--bg);border:5px solid var(--ac);font-family:Mono}
.band .n{width:86px;height:86px;font-size:40px}.band .bt{font-size:60px;letter-spacing:-1px}
.hint{font:500 32px Mono;opacity:.8;margin-top:10px}
.line{position:absolute;top:455px;height:5px;background:var(--ac)}
.step{position:absolute;top:400px;text-align:center;padding:0 24px}
.dot{position:relative;margin:0 auto;width:116px;height:116px;font-size:52px}
.step .bt{font-size:48px;margin-top:46px;line-height:1.15}
.half{position:absolute;top:240px;width:820px;padding:64px 70px;overflow:hidden}
.half em{color:inherit}.half small{display:block;font:500 34px Mono;opacity:.75;margin-bottom:30px}
.say-big{font-size:80px;line-height:1.12;letter-spacing:-3px}
.half .prompt{height:auto;min-height:150px;font-size:46px}.half .reply{font-size:40px}
.slab{position:absolute;left:1000px;top:230px;width:780px;height:650px;padding:70px;font-size:74px;line-height:1.18;letter-spacing:-2px;display:flex;flex-direction:column;justify-content:center}
.slab em{color:inherit}.slab small,.sheet small{display:block;font:500 30px Mono;opacity:.7;margin-bottom:26px}
.sheet{position:absolute;left:1000px;top:230px;width:800px;height:680px;padding:56px 60px;border:3px solid #8b9fd4;border-radius:12px;overflow:hidden}
.sheet.page{background:#fff;color:#1b2a3b;box-shadow:0 30px 80px #0003}
.sheet.code{background:#0f1c2b;color:#f7fbff}
.talk{position:absolute;left:960px;top:230px;width:840px;display:flex;flex-direction:column;gap:30px}
.say{align-self:flex-start;padding:40px 50px;border-radius:12px;background:var(--card);border:3px solid var(--ac);font-size:56px;line-height:1.18}
.say em{color:inherit}.talk-note{font:800 40px Nunito;opacity:.8}
.talk.chat .who{font:800 34px Nunito;opacity:.7}.talk.chat .who img{width:56px}
.talk.chat .prompt{margin:0;height:auto;min-height:120px;padding:40px 50px;border-radius:12px;background:var(--card);border:3px solid var(--ac);font-size:54px;line-height:1.2}
.talk.chat .reply{margin-left:80px;padding:36px 46px;border-radius:12px;border:3px solid #8b9fd4;background:var(--card);font:500 38px/1.35 Mono}
.ptitle{font-size:52px;margin-bottom:24px}
.item{position:relative;font-size:42px;padding:24px 14px;border-top:3px solid #8884;border-radius:8px}
.code{font:600 40px/1.9 monospace}.sheet.code .code,.half.code .code{font-size:38px}.cl{position:relative;white-space:pre-wrap;border-radius:8px;padding:0 10px}
.x{position:absolute;left:8px;right:8px;top:50%;height:7px;background:#e8806a}
.note{position:absolute;font:800 38px Nunito;white-space:nowrap}.note.warn{color:var(--ac)}.note.big-note{font:900 82px Nunito}
.note2{font:700 28px Nunito;opacity:.6;margin-top:22px}
.who{display:flex;align-items:center;gap:22px;font-size:38px}.who img{width:72px;border-radius:16px;object-fit:contain}
.prompt{font-size:40px;line-height:1.35;margin-top:28px;height:170px}
.reply{font:800 34px/1.35 Nunito;border-top:3px solid #8884;padding-top:26px}
.ask{position:absolute;left:180px;width:1560px;height:150px;background:var(--card);border:4px solid var(--ac);border-radius:12px;display:flex;align-items:center;gap:34px;padding:0 58px;font-size:54px}
.lens{width:42px;height:42px;border:6px solid currentColor;border-radius:50%;position:relative}
.lens::after{content:"";position:absolute;left:31px;top:33px;width:18px;height:6px;background:currentColor;transform:rotate(45deg)}
.strike{position:absolute;left:320px;width:1180px;height:10px;background:var(--pop);border-radius:5px}
.results{position:absolute;left:235px;top:405px;width:1200px}
.result{font-size:49px;padding:21px 0;border-bottom:3px solid #8884}.result span{color:var(--ac);padding-right:40px}
.answer{position:absolute;left:235px;top:430px;width:1450px}.quote{font-size:74px;line-height:1.22;letter-spacing:-2px;margin-top:32px}
.bubble{position:absolute;padding:30px 44px;border-radius:44px 44px 8px 44px;background:var(--fg);color:var(--bg);font-size:42px;white-space:nowrap}
.tile{position:absolute;width:118px;height:132px;border-radius:12px;background:var(--ac);padding:18px 14px}
.tile i{display:block;height:11px;border-radius:5px;background:var(--bg);margin-bottom:17px}
.art{position:absolute;left:0;top:0;width:1920px;height:1080px;object-fit:cover;clip-path:inset(40px 40px 66px 0);mask-image:linear-gradient(90deg,transparent 44%,#000 55%,#000 90%,transparent 98%),linear-gradient(180deg,transparent 40px,#000 190px,#000 82%,transparent 1014px),radial-gradient(ellipse 210px 140px at 1754px 106px,transparent 75%,#000 100%);mask-composite:intersect}
.endlogo{position:absolute;left:760px;top:120px;width:400px;height:400px;background:var(--fg);mask:url(images/jbs-monogram.png) center/contain no-repeat}
.endq{position:absolute;top:555px;width:100%;text-align:center;font-size:96px;line-height:1.15;letter-spacing:-3px}
.endn{position:absolute;top:820px;width:100%;text-align:center;font:700 38px Nunito;opacity:.8}
.chart{display:flex;align-items:flex-end;justify-content:center;gap:var(--gap);border-bottom:5px solid #8886;margin-bottom:62px}
.col-bar{display:flex;flex-direction:column;align-items:center;width:var(--bar);position:relative}
.col-bar b{font-size:54px;margin-bottom:12px;white-space:nowrap;font-variant-numeric:tabular-nums}
.col-bar i{display:block;width:100%;background:var(--ac);border-radius:22px 22px 0 0}
.col-bar span{position:absolute;top:100%;margin-top:18px;font:700 34px Nunito;white-space:nowrap;opacity:.8}
.stat-num{font-variant-numeric:tabular-nums;color:var(--ac);letter-spacing:-6px;line-height:1;white-space:nowrap;text-align:center}
.stat-label{text-align:center;line-height:1.2}
.stat-chip-row{display:flex;justify-content:center}.chip{background:var(--fg);color:var(--bg);border-radius:8px;padding:16px 40px;font-size:44px;white-space:nowrap}
.chart-wide{position:absolute;left:180px;top:330px;width:1560px;--gap:90px;--bar:240px}
.stat-num{position:absolute;top:250px;width:100%;font-size:290px}
.stat-label{position:absolute;top:580px;width:100%;font-size:68px}
.stat-chip-row{position:absolute;top:790px;width:100%}
"""


def write_composition(episode, board, words, duration, public):
    anchors = Anchors(words)
    scenes = timed_scenes(board, anchors)
    public.mkdir(parents=True, exist_ok=True)
    for sub, name in (("fonts", "Nunito-400-900.woff2"), ("fonts", "JetBrainsMono.ttf"), ("images", "jbs-monogram.png"), ("vendor", "gsap.min.js")):
        (public / sub).mkdir(exist_ok=True)
        shutil.copy(ASSETS / sub / name, public / sub / name)
    art = opener_art(episode, board, public)

    first = scenes[0][2] if scenes else duration
    blocks = []
    sc = Scene("s0", "opener", 0.0, first, 0, anchors)
    op = board["opener"]
    inner = ""
    if art:
        inner += f'<img class="art" src="{art}">'
    question = ""
    if op.get("question"):
        q = sc.id()
        sc.show(q, sc.when(op.get("questionAt"), 1.65))
        question = f'<div class="sub" id="{q}" style="width:640px">“{mark(op["question"])}”</div>'
    inner += f'<div class="left" style="top:262px"><div style="font-size:150px;line-height:.95;letter-spacing:-8px">{mark(op["headline"])}</div>{question}</div>'
    blocks.append((sc, inner, 0.0, first))

    theme = theme_name(episode, board)
    looks = surfaces(theme, ["opener"] + [s["type"] for _, s, _, _ in scenes])
    sc.surface, sc.theme, sc.episode, sc.public = looks[0], theme, episode, public
    lists = 0

    for n, (where, s, start, index) in enumerate(scenes, 1):
        end = scenes[n][2] if n < len(scenes) else duration
        if end - start < 2.5:
            anchors.missing.append(f"{where}: only {end - start:.1f}s on screen, merge it or move its anchor")
        elif end - start > 40:
            print(f"[warn] {where}: {end - start:.0f}s on one scene, consider splitting it")
        sc = Scene(f"s{n}", where, start, end, index, anchors)
        sc.surface, sc.theme, sc.variant, sc.episode, sc.public = looks[n], theme, lists, episode, public
        lists += s["type"] == "list"
        blocks.append((sc, draw(sc, s, public, art), start, end))

    if anchors.missing:
        sys.exit("[error] fix these and re-run:\n  " + "\n  ".join(anchors.missing))

    body, js = [], []
    for n, (sc, inner, start, end) in enumerate(blocks):
        come = ROUTE[(n - 1) % len(ROUTE)] if n else None
        go = ROUTE[n % len(ROUTE)] if n < len(blocks) - 1 else None
        a, b = start - (LEAD if come else 0), end + (TRAIL if go else 0)
        body.append(f'<div id="{sc.sid}" class="clip scene" data-start="{a:.3f}" data-duration="{b - a:.3f}" data-track-index="{1 if n % 2 == 0 else 3}" style="{colours(sc.surface)}">'
                    f'<div class="pan" id="s{n}p" data-layout-allow-overflow>{bus(come, go)}{inner}</div></div>')
        if come:
            move(js, n, start, W, H, come)
        js.append(root_ink(sc.surface, start))
        js.extend(sc.js)
    cap, cap_js = captions(words, duration)
    js += cap_js
    js.append(f'tl.from("#progress",{{scaleX:0,transformOrigin:"left",duration:{duration},ease:"none"}},0);')
    (public / "index.html").write_text(
        f'<!doctype html><html><head><meta charset="utf-8"><title>Daily AI Pulse</title><style>{CSS}{pictures.CSS}</style>'
        f'<script src="vendor/gsap.min.js"></script></head><body>'
        f'<div id="root" data-composition-id="main" data-start="0" data-duration="{duration}" data-width="{W}" data-height="{H}">'
        f'<div class="logo" role="img" aria-label="JBS"></div><div class="frame"></div><div class="pins"></div>{"".join(body)}{"".join(cap)}<div id="progress"></div></div>'
        f'<script>window.__timelines={{}};const tl=gsap.timeline({{paused:true}});window.__timelines["main"]=tl;{"".join(js)}</script>'
        f"</body></html>")
    return blocks


# -------------------------------------------------------------------- vertical
# 1080x1920 clips reuse the episode's scenes, stacked in one column inside the
# cross-platform safe zone (top 220, bottom 420, left 110, right 120; tall phones cut ~98px per side).
PCSS = """
@font-face{font-family:Nunito;src:url(fonts/Nunito-400-900.woff2);font-weight:400 900}
@font-face{font-family:Mono;src:url(fonts/JetBrainsMono.ttf)}
*{box-sizing:border-box}body{margin:0;background:#0f1c2b;color:#fff;font:900 52px/1.14 Nunito,sans-serif}
#root{position:relative;width:1080px;height:1920px;overflow:hidden}
.scene{position:absolute;inset:0;color:var(--fg)}em{font-style:normal;color:inherit}
.pan{position:absolute;inset:0;overflow:hidden;background:var(--bg) radial-gradient(var(--dot) 2px,transparent 2px) 0 0/40px 40px}
.logo{position:absolute;top:232px;right:120px;width:120px;height:120px;z-index:5;background:var(--ink);opacity:.8;mask:url(images/jbs-monogram.png) center/contain no-repeat}
.hook{position:absolute;left:110px;top:236px;width:700px;font-size:48px;line-height:1.14;letter-spacing:-1px;color:var(--ink)}
.col{position:absolute;left:110px;top:420px;width:850px;height:800px;display:flex;flex-direction:column;justify-content:center;gap:30px}
.h{font-size:100px;line-height:1.04;letter-spacing:-3px}.h.small{font-size:58px;letter-spacing:-1px;align-self:flex-start;padding:22px 34px;background:var(--card);border:3px solid #8b9fd4}
.h.big{font-size:104px;line-height:1.24}.sub{font:700 40px/1.3 Nunito;opacity:.8}
.panel{position:relative;border-radius:36px;overflow:hidden;flex:none;background:#0f1c2b;color:#f7fbff}
.panel.light{background:#fff;color:#1b2a3b}
.ptab{padding:24px 36px 0;font:800 28px Nunito;opacity:.6}
.pbody{padding:18px 36px 30px}.ptitle{font-size:46px;margin-bottom:12px}
.item{position:relative;font-size:40px;padding:18px 12px;border-top:3px solid #8884;border-radius:8px}
.code{font:600 40px/1.55 monospace}.cl{position:relative;white-space:pre-wrap;border-radius:8px;padding:0 10px}
.x{position:absolute;left:8px;right:8px;top:50%;height:7px;background:#e8806a}
.note{font:800 36px/1.3 Nunito}.note.warn{color:var(--ac)}.note2{font:700 28px Nunito;opacity:.6;margin-top:14px}
.box{--k:var(--ac);padding:38px 44px;font-size:52px;line-height:1.2;flex:none;background:linear-gradient(var(--k),var(--k)) 0 0/48px 5px,linear-gradient(var(--k),var(--k)) 0 0/5px 48px,linear-gradient(var(--k),var(--k)) 100% 100%/48px 5px,linear-gradient(var(--k),var(--k)) 100% 100%/5px 48px;background-repeat:no-repeat}
.box em{color:inherit}.box small{display:block;font:800 30px Nunito;opacity:.7;margin-bottom:8px}
.who{display:flex;align-items:center;gap:20px;font-size:38px}.who img{width:68px;border-radius:15px;object-fit:contain}
.prompt{font-size:40px;line-height:1.3;margin-top:20px;min-height:160px}
.reply{font:800 34px/1.35 Nunito;color:#4dd9c0;border-top:3px solid #8884;padding-top:20px}.light .reply{color:#1f7a6c}
.row{position:relative;display:flex;align-items:center;gap:34px;min-height:150px;padding:18px 0;font-size:48px}
.row .num{position:relative;flex:none;width:96px;height:96px;border-radius:50%;background:var(--bg);border:5px solid var(--ac);display:flex;align-items:center;justify-content:center;font:700 44px Mono}
.hint{font:500 30px Mono;opacity:.8;margin-top:8px}
.path,.bands{position:relative}.path::before,.bands::before{content:"";position:absolute;left:46px;top:90px;bottom:90px;width:5px;background:var(--ac)}
.ask{min-height:132px;background:var(--card);border:4px solid var(--ac);border-radius:12px;display:flex;align-items:center;gap:26px;padding:22px 42px;font-size:46px}
.lens{flex:none;width:38px;height:38px;border:6px solid currentColor;border-radius:50%;position:relative}
.lens::after{content:"";position:absolute;left:28px;top:30px;width:17px;height:6px;background:currentColor;transform:rotate(45deg)}
.result{font-size:44px;padding:18px 0;border-bottom:3px solid #8884}.quote{font-size:66px;line-height:1.22;margin-top:26px}
.bubble{align-self:flex-start;padding:28px 40px;border-radius:12px;background:var(--card);border:3px solid var(--ac);font-size:44px}
.tiles{display:grid;grid-template-columns:repeat(6,1fr);gap:18px}.tile{height:150px;border-radius:12px;background:var(--ac);padding:20px 14px}
.tile i{display:block;height:11px;border-radius:5px;background:var(--bg);margin-bottom:17px}
.art{width:850px;height:620px;object-fit:cover;object-position:78% 50%;clip-path:inset(24px 0 36px 0);border-radius:28px;flex:none;mask-image:radial-gradient(ellipse 160px 110px at 798px 60px,transparent 75%,#000 100%)}
.cap{position:absolute;left:110px;top:1250px;width:850px;height:240px;display:flex;flex-wrap:wrap;justify-content:center;align-content:center;gap:4px 18px;font-size:70px;line-height:1.18;text-align:center;color:var(--ink)}

.cta{position:absolute;left:110px;top:560px;width:850px;text-align:center}
.cta .endlogo{margin:0 auto 60px;width:360px;height:360px;background:var(--fg);mask:url(images/jbs-monogram.png) center/contain no-repeat}
.cta .h{margin-bottom:30px}
.chart{display:flex;align-items:flex-end;justify-content:center;gap:var(--gap);border-bottom:5px solid #8886;margin-bottom:62px}
.col-bar{display:flex;flex-direction:column;align-items:center;width:var(--bar);position:relative}
.col-bar b{font-size:54px;margin-bottom:12px;white-space:nowrap;font-variant-numeric:tabular-nums}
.col-bar i{display:block;width:100%;background:var(--ac);border-radius:22px 22px 0 0}
.col-bar span{position:absolute;top:100%;margin-top:18px;font:700 34px Nunito;white-space:nowrap;opacity:.8}
.stat-num{font-variant-numeric:tabular-nums;color:var(--ac);letter-spacing:-6px;line-height:1;white-space:nowrap;text-align:center}
.stat-label{text-align:center;line-height:1.2}
.stat-chip-row{display:flex;justify-content:center}.chip{background:var(--fg);color:var(--bg);border-radius:8px;padding:16px 40px;font-size:44px;white-space:nowrap}
.col .chart{--gap:36px;--bar:170px;flex:none}
.col .stat-num{font-size:210px}.col .stat-label{font-size:56px}
"""


# a tall scene (two panels and a title) is shrunk to the column, so it never runs into the headline
FIT = ('document.querySelectorAll(".col").forEach(c=>{const k=[...c.children];'
       'const h=k.reduce((a,e)=>a+e.offsetHeight,0)+30*(k.length-1);'
       'if(h>770)k.forEach(e=>e.style.zoom=(770/h).toFixed(3))});')


def draw_portrait(sc, s, public, art):
    t, out = s["type"], []

    def add(cls, inner, at=None, default=None, tag="div"):
        el = sc.id()
        sc.show(el, sc.when(at, default))
        out.append(f'<{tag} class="{cls}" id="{el}">{inner}</{tag}>')

    def window(spec):
        kind = spec["kind"]
        if kind == "box":
            label = f'<small>{mark(spec["label"])}</small>' if spec.get("label") else ""
            add("box", label + mark(spec["text"]), spec.get("at"))
        elif kind == "bubbles":
            for item in spec["items"]:
                add("bubble", mark(item["text"]), item.get("at"))
            if spec.get("note"):
                add("note", mark(spec["note"]))
        elif kind == "grid":
            at = sc.when(spec.get("at"), sc.start + 0.25)
            step = max(min((sc.end - at - 1.5) / 24, 0.45), 0.08)
            tiles = []
            for i in range(24):
                el = sc.id()
                sc.show(el, round(at + step * i, 3), 18)
                tiles.append(f'<div class="tile" id="{el}"><i></i><i></i><i></i></div>')
            out.append(f'<div class="tiles">{"".join(tiles)}</div>')
        else:
            el, at = sc.id(), sc.when(spec.get("at"), sc.start + 0.25)
            sc.show(el, at)
            light, label, body = panel_body(sc, spec, at, public)
            out.append(f'<div class="panel{light}" id="{el}"><div class="ptab">{html.escape(label)}</div><div class="pbody">{body}</div></div>')

    start = sc.start + 0.1
    flat = lambda text: mark(str(text).replace("\n", " "))  # lines re-wrap in the narrow column
    if t in ("title", "art", "opener"):
        if t != "title" and art:
            add("art", "", default=start, tag="img")
            out[-1] = out[-1].replace('class="art"', f'class="art" src="{art}"').replace("></img>", ">")
        add("h", flat(s.get("title") or s.get("headline")), default=start)
        if s.get("sub"):
            add("sub", flat(s["sub"]), s.get("subAt"), sc.start + 1.2)
        if t == "opener" and s.get("question"):
            add("sub", "“" + flat(s["question"]) + "”", s.get("questionAt"), sc.start + 1.6)
        if s.get("side"):
            window(s["side"])
    elif t in pictures.TYPES:
        add("h small", flat(s["title"]), default=start)
        out.append(pictures.draw(sc, s, True, sc.episode))
    elif t == "list":
        add("h small", flat(s["title"]), default=start)
        rows = []
        path = sc.variant % 2 == 1 and len(s["items"]) > 1
        for n, item in enumerate(s["items"]):
            el = sc.id()
            sc.show(el, sc.when(item.get("at")))
            hint = f'<div class="hint">{mark(item["hint"])}</div>' if item.get("hint") else ""
            rows.append(f'<div class="row" id="{el}"><span class="num">{n + 1}</span><div><div>{mark(item["title"])}</div>{hint}</div></div>')
        out.append(f'<div class="{"path" if path else "bands"}">{"".join(rows)}</div>')
        if s.get("note"):
            add("note warn", mark(s["note"]), s.get("noteAt"), sc.end - 3)
    elif t == "chart":
        add("h small", flat(s["title"]), default=start)
        out.append(sc.chart(s, 380))
        if s.get("note"):
            add("note warn", mark(s["note"]), s.get("noteAt"), sc.start + 3)
    elif t == "stat":
        at = sc.when(s.get("valueAt"), sc.start + 0.3)
        number = sc.id()
        sc.show(number, at)
        sc.counting(number, s["value"], s, at, 1.6)
        out.append(f'<div class="stat-num" id="{number}">{amount(s["value"], s, 0)}</div>')
        add("stat-label", flat(s["label"]), s.get("labelAt"), at + 1.4)
        if s.get("chip"):
            el = sc.id()
            sc.show(el, sc.when(s.get("chipAt"), at + 2.1))
            out.append(f'<div class="stat-chip-row"><div class="chip" id="{el}">{mark(s["chip"])}</div></div>')
    elif t == "statement":
        add("h big", flat(s["text"]), s.get("textAt"), sc.start + 0.2)
        if s.get("note"):
            add("note", mark(s["note"]), s.get("noteAt"), sc.start + 1.2)
    elif t == "compare":
        add("h small", flat(s["title"]), default=start)
        window(s["left"])
        window(s["right"])
        if s.get("note"):
            add("note", mark(s["note"]), s.get("noteAt"), sc.start + 1.5)
    elif t == "search":
        if s.get("title") and not (s.get("results") or s.get("answer")):
            add("h small", flat(s["title"]), default=start)
        q, at = sc.id(), sc.when(s.get("queryAt"), sc.start + 0.3)
        box = sc.id()
        sc.typed(q, s["query"], at, len(s["query"]) / 14)
        line = ""
        if s.get("strike"):
            line = sc.id()
            sc.to(q, sc.when(s.get("strikeAt"), at + 2.6), 'textDecoration:"line-through",opacity:.6')
        out.append(f'<div class="ask" id="{box}"><span class="lens"></span><span id="{q}"></span></div>')
        for n, item in enumerate(s.get("results") or []):
            add("result", mark(item["text"]), item.get("at"), at + 2.2 + 0.35 * n)
        if s.get("answer"):
            a = s["answer"]
            icon = stage_logo(a["who"], public)
            img = f'<img src="{icon}">' if icon else ""
            add("answer", f'<div class="who">{img}{html.escape(a["who"])} might say…</div><div class="quote">{flat(a["text"])}</div>', a.get("at"), at + 2.0)
        if s.get("note"):
            add("h small", flat(s["note"]), s.get("noteAt"), sc.start + 3)
    return "".join(out)


def portrait_html(episode, board, words, chunks, t0, spoken, total, hook, cta_title, cta_sub, public):
    """One vertical clip: the episode's scenes from t0, stacked, then the call to action."""
    local = [{"start": w["start"] - t0, "text": w["text"]} for w in words]
    anchors = Anchors(local)
    scenes = [(where, s, start, i) for where, s, start, i in timed_scenes(board, anchors) if s["type"] != "end"]
    first = scenes[0][2] if scenes else spoken
    scenes.insert(0, ("opener", dict(board["opener"], type="opener"), -t0, 0))
    spans = []
    for n, (where, s, start, i) in enumerate(scenes):
        end = scenes[n + 1][2] if n + 1 < len(scenes) else total
        a, b = max(start, 0.0), min(end, spoken)
        if b > a:
            spans.append([where, s, a, b, i])
    if not spans:
        sys.exit("[error] no storyboard scene covers this clip")
    # do not open a clip on the tail of the previous topic
    # (scene starts are clamped to 0, so ask the word the scene is anchored on)
    if len(spans) > 1 and anchors.times[spans[0][4]] < -0.5 and spans[0][3] < 12.0:
        head = spans.pop(0)
        spans[0][2] = head[2]
    # a sliver at either edge goes to its neighbour
    if len(spans) > 1 and spans[0][3] - spans[0][2] < 2.0:
        head = spans.pop(0)
        spans[0][2] = head[2]
    if len(spans) > 1 and spans[-1][3] - spans[-1][2] < 2.0:
        tail = spans.pop()
        spans[-1][3] = tail[3]

    art = None
    found = sorted((episode / "hf-broll" / "public" / "images").glob("cover-art.*"))
    if found:
        art = "art" + found[0].suffix
        shutil.copy(found[0], public / art)

    theme = theme_name(episode, board)
    looks = surfaces(theme, [s["type"] for _, s, _, _, _ in spans])
    (public / "fonts").mkdir(parents=True, exist_ok=True)
    mono = public / "fonts" / "JetBrainsMono.ttf"
    if not mono.exists():  # in a clip, fonts/ links to the shared assets and already has it
        shutil.copy(ASSETS / "fonts" / "JetBrainsMono.ttf", mono)
    body, js, lists = [], [], 0
    for n, (where, s, a, b, i) in enumerate(spans):
        sc = Scene(f"s{n}", where, a, b, i, anchors)
        sc.surface, sc.theme, sc.variant, sc.episode, sc.public = looks[n], theme, lists, episode, public
        lists += s["type"] == "list"
        js.append(root_ink(looks[n], a))
        inner = draw_portrait(sc, s, public, art)
        first_in, last_out = n > 0, n < len(spans) - 1
        from_, to = a - (LEAD if first_in else 0), b + (TRAIL if last_out else 0)
        body.append(f'<div id="s{n}" class="clip scene" data-start="{from_:.3f}" data-duration="{to - from_:.3f}" data-track-index="{1 if n % 2 == 0 else 4}" style="{colours(sc.surface)}">'
                    f'<div class="pan" id="s{n}p" data-layout-allow-overflow><div class="col">{inner}</div></div></div>')
        if first_in:
            move(js, n, a, 1080, 1920, (1, 0))
        js += sc.js
    body.append(f'<div id="hook" class="clip hook" data-start="0" data-duration="{spoken:.3f}" data-track-index="3">{mark(hook)}</div>')
    for n, g in enumerate(chunks):
        a = g[0]["start"]
        b = chunks[n + 1][0]["start"] if n + 1 < len(chunks) else spoken
        inner = "".join(f'<span id="c{n}w{j}">{html.escape(w["text"].strip())}</span>' for j, w in enumerate(g))
        body.append(f'<div id="c{n}" class="clip cap" data-track-kind="captions" data-start="{a}" data-duration="{round(max(b - a, 0.05), 4)}" data-track-index="2">{inner}</div>')
        pass  # captions stay one colour
    body.append(f'<div id="ctaw" class="clip scene" data-start="{spoken:.3f}" data-duration="{total - spoken:.3f}" data-track-index="1" style="{colours(THEMES[theme]["dark"])}"><div class="cta" id="ctab">'
                f'<div class="endlogo"></div><div class="h">{mark(cta_title)}</div><div class="sub">{mark(cta_sub)}</div></div></div>')
    js.append(root_ink(THEMES[theme]["dark"], spoken))
    js.append(f'tl.from("#ctab",{{y:30,opacity:0,duration:.45}},{spoken:.3f});')
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>Short</title><style>{PCSS}{pictures.CSS}.col .pic{{position:static}}</style>'
            f'<script src="vendor/gsap.min.js"></script></head><body>'
            f'<div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1920">'
            f'<div class="logo" role="img" aria-label="JBS"></div>{"".join(body)}</div>'
            f'<script>{FIT}window.__timelines={{}};const tl=gsap.timeline({{paused:true}});window.__timelines["main"]=tl;{"".join(js)}</script></body></html>')


# ---------------------------------------------------------------------- stills
def on_screen(s):
    keys = ("chip", "title", "headline", "sub", "question", "text", "note", "query", "prompt", "reply", "label", "address", "hint")
    return [str(v).replace("*", "").replace("\n", " ") for node in walk(s) for k, v in node.items()
            if k in keys and isinstance(v, str)]


def stills(args):
    """One picture per scene, for Joe to approve before anything is dubbed."""
    episode = Path(args.episode_dir).resolve()
    board = json.loads((episode / args.plan).read_text())
    problems = validate(board, need_end=False, episode=episode)
    if problems:
        sys.exit("[error] storyboard plan problems:\n  " + "\n  ".join(problems))
    words = load_words(episode / board["sourceTranscript"])
    duration = round(words[-1]["start"] + 1.5, 3)
    out, work = episode / "storyboard", episode / "storyboard" / "work"
    shutil.rmtree(out, ignore_errors=True)
    public = work / "public"
    blocks = write_composition(episode, board, words, duration, public)
    at = [round(max(end - LEAD - 0.01, start), 2) for _, _, start, end in blocks]
    subprocess.run(["npx", "--yes", HYPERFRAMES, "snapshot", "public", "--at", ",".join(map(str, at))],
                   cwd=str(work), check=True, capture_output=True)
    frames = {}
    for f in work.rglob("frame-*.png"):
        m = re.match(r"frame-(\d+)-", f.name)
        if m:
            frames[int(m.group(1))] = f
    if len(frames) < len(blocks):
        sys.exit(f"[error] only {len(frames)} of {len(blocks)} stills were captured")
    sections = []
    for n, (sc, _, start, end) in enumerate(blocks):
        sid = "opener" if n == 0 else sc.where.replace("[", "-").replace("]", "")
        s = dict(board["opener"], type="opener") if n == 0 else board["scenes"][int(sid.split("-")[1])]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(frames[n]), "-vf", "scale=960:-2", "-q:v", "4",
                        str(out / f"{sid}.jpg")], check=True)
        spoken = " ".join(w["text"] for w in words if start - 0.2 <= w["start"] < end - 0.2)
        sections.append({"id": sid, "type": s["type"], "startSec": round(start, 2), "endSec": round(end, 2),
                         "at": s.get("at"), "vo": spoken[:700], "onScreen": on_screen(s), "still": f"{sid}.jpg"})
    shutil.rmtree(work)
    (out / "board.json").write_text(json.dumps({"date": board.get("date"), "builtAt": int(__import__("time").time()),
                                                "sections": sections}, indent=1))
    print(f"[ok] {len(sections)} storyboard stills -> {out}")


# -------------------------------------------------------------------- commands
def text_only(s):
    """A scene that is words and boxes, with nothing drawn."""
    t = s.get("type")
    if t in ("statement", "list"):
        return True
    if t == "title":
        return not s.get("side") or s["side"].get("kind") == "box"
    return t == "compare" and all((s.get(k) or {}).get("kind") == "box" for k in ("left", "right"))


def too_much_text(board):
    """Joe, 2027-01-01: slides of text lose the viewer. Applies to new plans, not to old renders."""
    flags = [text_only(s) for s in board.get("scenes") or []]
    problems = [f"scenes[{n - 1}] and scenes[{n}] are both text only: draw one of them"
                for n in range(1, len(flags)) if flags[n] and flags[n - 1]]
    if sum(flags) * 4 > len(flags):
        problems.append(f"{sum(flags)} of {len(flags)} scenes are text only, at most a quarter")
    return problems


def check_plan(args):
    episode = Path(args.episode_dir).resolve()
    board = json.loads((episode / args.plan).read_text())
    problems = validate(board, need_end=False, episode=episode)
    if not problems:
        problems = too_much_text(board)
    rows = []
    if not problems:
        anchors = Anchors(load_words(episode / board["sourceTranscript"]))
        scenes = timed_scenes(board, anchors)
        for where, s, start, index in scenes:
            sc = Scene("x", where, start, start + 600, index, anchors)
            for node in walk(s):
                for key, value in node.items():
                    if key.endswith(("At", "at")) and key != "kind" and value and node is not s:
                        sc.when(value)
        problems = anchors.missing
        rows = [(start, s) for _, s, start, _ in scenes]
    if problems:
        sys.exit("[error] storyboard plan problems:\n  " + "\n  ".join(problems))
    if args.html:
        parts = [f'<p><b>Opener:</b> {mark(board["opener"]["headline"])}</p><ol>']
        for start, s in rows:
            words = [str(v) for node in walk(s) for k, v in node.items()
                     if k in ("chip", "value", "title", "sub", "text", "note", "query", "prompt", "reply", "address", "hint", "label", "icon", "svg") and isinstance(v, (str, int, float))]
            parts.append(f'<li><b>{int(start // 60)}:{int(start % 60):02d} · {html.escape(s["type"])}</b> at “{html.escape(s["at"])}”<br>'
                         f'{" / ".join(mark(str(w)) for w in words)}</li>')
        (episode / args.html).write_text("".join(parts) + "</ol><p>Times are approximate until the dub.</p>")
    print(f"[ok] {len(rows)} scenes, every anchor found")


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def build(args):
    episode = Path(args.episode_dir).resolve()
    project = episode / "hf-broll"
    public = project / "public"
    board_path = project / "storyboard.json"
    board = json.loads(board_path.read_text()) if board_path.exists() else {}
    if board.get("style") != "scenes":  # first run: replace the empty skeleton with the reviewed plan
        board = json.loads((episode / "storyboard-plan.json").read_text())
        if board.get("style") != "scenes":
            sys.exit('[error] storyboard-plan.json is not a scene plan; use generate_broll.py build')
        project.mkdir(parents=True, exist_ok=True)
        board_path.write_text(json.dumps(board, indent=2))
        print(f"[info] copied storyboard-plan.json -> {board_path}; add intro, outro and end there")
    problems = validate(board, need_end=True, episode=episode)
    if problems:
        sys.exit("[error] fix hf-broll/storyboard.json and re-run:\n  " + "\n  ".join(problems))

    transcripts = episode / "edit" / "transcripts"
    transcript = transcripts / "combined_audio.captions-final.json"
    if not transcript.exists():
        transcript = transcripts / "combined_audio.json"
    words = [{"start": w["start"], "end": w["end"], "text": w["text"].replace("JoeBuildSystems", "Joe Builds Systems")}
             for w in load_words(transcript)]
    source = public / "input-video.mp4"
    if not source.exists():
        sys.exit("[error] hf-broll/public/input-video.mp4 not found: run generate_broll.py stage first")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(source)],
                           capture_output=True, text=True, check=True)
    duration = round(float(probe.stdout), 3)

    blocks = write_composition(episode, board, words, duration, public)
    print(f"[done] wrote {public / 'index.html'}: {len(blocks)} scenes, {duration:.1f}s")
    if args.render:
        subprocess.run(["npx", "--yes", HYPERFRAMES, "render", "public", "-o", str(project / "output.mp4"),
                        "--fps", str(FPS), "--workers", "4", "--quality", "standard"],
                       cwd=str(project), check=True,
                       env={**os.environ, "HYPERFRAMES_EXTRACT_CACHE_DIR": "off"})
        print(f"[done] rendered -> {project / 'output.mp4'} (now run generate_broll.py finalize)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    c = sub.add_parser("check-plan")
    c.add_argument("--episode-dir", required=True)
    c.add_argument("--plan", default="storyboard-plan.json")
    c.add_argument("--html", default=None, help="write a review fragment here (relative to the episode)")
    t = sub.add_parser("stills")
    t.add_argument("--episode-dir", required=True)
    t.add_argument("--plan", default="storyboard-plan.json")
    b = sub.add_parser("build")
    b.add_argument("--episode-dir", required=True)
    b.add_argument("--render", action="store_true")
    th = sub.add_parser("theme", help="print the episode's colour set (pass it to its covers)")
    th.add_argument("--episode-dir", required=True)
    args = ap.parse_args()
    if args.mode == "theme":
        plan = Path(args.episode_dir).resolve() / "storyboard-plan.json"
        print(theme_name(Path(args.episode_dir).resolve(), json.loads(plan.read_text()) if plan.exists() else None))
        return
    {"check-plan": check_plan, "stills": stills, "build": build}[args.mode](args)


if __name__ == "__main__":
    main()
