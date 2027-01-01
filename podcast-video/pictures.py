"""Animated picture scenes for scene_video.py: drawn objects that move and change with the voice.

Colours come from CSS variables set per scene (--bg --card --fg --ac), so one drawing works on
every surface. Each picture is an SVG laid out for 16:9 or for the vertical column.
"""
import html
import math
import re
import shutil
from pathlib import Path

OBJECTS = Path(__file__).resolve().parent / "hf-broll-assets" / "objects"  # 3D stills, see objects-src/
_SCENE = None  # the scene being drawn

BAD = "#e8806a"  # brand danger coral, used sparingly

CSS = """
.pic{position:absolute;left:0;top:0}.pic text{font-family:Nunito;font-weight:900;fill:var(--fg)}
.pic .m{font-family:Mono;font-weight:700}
.k{fill:var(--card);stroke:var(--ac);stroke-width:5}.l{fill:none;stroke:var(--fg);stroke-width:5;stroke-linecap:round;stroke-linejoin:round}
.a{fill:none;stroke:var(--ac);stroke-width:6;stroke-linecap:round;stroke-linejoin:round}.s{fill:var(--ac)}.f{fill:var(--fg)}.b{fill:var(--bg)}
.c{fill:var(--card)}.bad{fill:#e8806a}.sky{fill:#5bcfea}.peri{fill:#8b9fd4}.teal{fill:#4dd9c0}.amber{fill:#e8c26a}
"""

# 200 x 200 objects. Present-day things only.
ICONS = {
    "person": '<circle class="k" cx="100" cy="62" r="40"/><path class="k" d="M30 180c0-52 30-76 70-76s70 24 70 76z"/>',
    "phone": '<rect class="k" x="52" y="12" width="96" height="176" rx="20"/><path class="a" d="M84 32h32"/><path class="l" d="M74 72h52M74 100h52M74 128h32"/>',
    "laptop": '<rect class="k" x="34" y="36" width="132" height="98" rx="10"/><path class="a" d="M12 160h176"/><path class="l" d="M58 66h60M58 90h84M58 112h40"/>',
    "document": '<path class="k" d="M48 14h72l40 40v132H48z"/><path class="a" d="M120 14v40h40"/><path class="l" d="M72 90h62M72 120h62M72 150h40"/>',
    "checklist": '<rect class="k" x="36" y="18" width="128" height="168" rx="14"/><path class="a" d="M58 62l12 12 20-22M58 108l12 12 20-22M58 154l12 12 20-22"/><path class="l" d="M106 66h36M106 112h36M106 158h36"/>',
    "chat": '<path class="k" d="M24 34h152v104H92l-42 36v-36H24z"/><path class="l" d="M56 72h88M56 102h56"/>',
    "mail": '<rect class="k" x="18" y="44" width="164" height="116" rx="12"/><path class="a" d="M24 54l76 60 76-60"/>',
    "folder": '<path class="k" d="M18 42h62l20 22h82v100H18z"/><path class="a" d="M18 88h164"/>',
    "server": '<rect class="k" x="38" y="16" width="124" height="52" rx="10"/><rect class="k" x="38" y="74" width="124" height="52" rx="10"/><rect class="k" x="38" y="132" width="124" height="52" rx="10"/><path class="a" d="M60 42h8M60 100h8M60 158h8"/><path class="l" d="M96 42h42M96 100h42M96 158h42"/>',
    "database": '<path class="k" d="M40 44v112c0 14 27 26 60 26s60-12 60-26V44"/><ellipse class="k" cx="100" cy="44" rx="60" ry="26"/><path class="a" d="M40 100c0 14 27 26 60 26s60-12 60-26"/>',
    "calendar": '<rect class="k" x="26" y="36" width="148" height="146" rx="14"/><path class="a" d="M26 76h148M62 18v36M138 18v36"/><path class="l" d="M56 108h20M92 108h20M128 108h20M56 146h20M92 146h20"/>',
    "clock": '<circle class="k" cx="100" cy="100" r="80"/><path class="a" d="M100 50v52l36 22"/>',
    "money": '<circle class="k" cx="100" cy="100" r="80"/><path class="a" d="M126 74c-6-12-46-18-50 4-4 24 50 18 48 44-2 22-42 22-52 6M100 46v18M100 136v18"/>',
    "search": '<circle class="k" cx="84" cy="84" r="58"/><path class="a" d="M128 128l50 50"/>',
    "gear": '<circle class="k" cx="100" cy="100" r="52"/><circle class="a" cx="100" cy="100" r="18"/><path class="a" d="M100 20v24M100 156v24M20 100h24M156 100h24M43 43l17 17M140 140l17 17M43 157l17-17M140 60l17-17"/>',
    "chip": '<rect class="k" x="46" y="46" width="108" height="108" rx="16"/><path class="a" d="M70 46V20M100 46V20M130 46V20M70 180v-26M100 180v-26M130 180v-26M46 70H20M46 100H20M46 130H20M180 70h-26M180 100h-26M180 130h-26"/><circle class="s" cx="100" cy="100" r="22"/>',
    "video": '<rect class="k" x="16" y="40" width="168" height="120" rx="14"/><path class="s" d="M82 70l52 30-52 30z"/>',
    "image": '<rect class="k" x="18" y="34" width="164" height="132" rx="12"/><circle class="s" cx="66" cy="76" r="16"/><path class="a" d="M26 150l52-48 34 30 28-34 36 44"/>',
    "cube": '<path class="k" d="M100 16l76 42v84l-76 42-76-42V58z"/><path class="a" d="M24 58l76 42 76-42M100 100v84"/>',
    "shop": '<path class="k" d="M32 90v90h136V90"/><path class="k" d="M20 50l14-30h132l14 30v14c0 24-36 24-36 0 0 24-44 24-44 0 0 24-44 24-44 0 0 24-36 24-36 0z"/><path class="a" d="M82 180v-50h36v50"/>',
    "truck": '<rect class="k" x="12" y="56" width="108" height="92" rx="8"/><path class="k" d="M120 84h38l30 34v30h-68z"/><circle class="k" cx="54" cy="154" r="22"/><circle class="k" cx="152" cy="154" r="22"/>',
    "wrench": '<path class="k" d="M132 24c-32 0-52 32-40 60l-66 66c-10 20 12 40 30 30l66-66c28 12 62-10 58-42l-30 28-30-8-8-30z"/>',
    "pin": '<path class="k" d="M100 186C50 126 38 104 38 78a62 62 0 01124 0c0 26-12 48-62 108z"/><circle class="s" cx="100" cy="78" r="22"/>',
    "star": '<path class="k" d="M100 18l25 53 57 7-42 40 11 57-51-28-51 28 11-57-42-40 57-7z"/>',
    "bell": '<path class="k" d="M42 142c22-20 8-94 58-94s36 74 58 94z"/><path class="a" d="M82 164c6 18 30 18 36 0M100 48V28"/>',
    "lock": '<rect class="k" x="42" y="88" width="116" height="94" rx="14"/><path class="a" d="M66 88V62a34 34 0 0168 0v26"/><circle class="s" cx="100" cy="134" r="14"/>',
    "question": '<circle class="k" cx="100" cy="100" r="80"/><path class="a" d="M74 78c0-34 54-34 54-2 0 22-28 20-28 46"/><circle class="s" cx="100" cy="150" r="8"/>',
    "check": '<circle class="k" cx="100" cy="100" r="80"/><path class="a" d="M62 104l26 26 52-56"/>',
    "cross": '<circle class="k" cx="100" cy="100" r="80"/><path class="a" d="M68 68l64 64M132 68l-64 64"/>',
    "code": '<rect class="k" x="16" y="34" width="168" height="132" rx="14"/><path class="a" d="M72 76l-30 24 30 24M128 76l30 24-30 24M112 66l-24 68"/>',
    "chart": '<path class="a" d="M22 20v158h160"/><rect class="k" x="46" y="112" width="30" height="66"/><rect class="k" x="94" y="80" width="30" height="98"/><rect class="k" x="142" y="44" width="30" height="134"/>',
}
TYPES = ("flow", "hub", "inspect", "change", "many", "stack", "drawing")
CUES = ("show", "hide", "move", "pulse", "circle")
BRAND = {"#1b2a3b", "#0f1c2b", "#4dd9c0", "#5bcfea", "#8b9fd4", "#ffffff", "#a8b8cc", "#ebf0f5", "#e8806a", "#e8c26a", "#243a4f"}


# ------------------------------------------------------------------ validation
def _thing(p, where, item, chars=18, need_label=True):
    item = item or {}
    if item.get("icon") not in ICONS:
        p.append(f'{where}.icon: "{item.get("icon")}" is not one of {", ".join(ICONS)}')
    p.text(f"{where}.label", item.get("label"), chars, lines=2, required=need_label)


def validate(p, where, s, episode=None):
    t = s.get("type")
    p.text(f"{where}.title", s.get("title"), 34)
    if t == "flow":
        for i, r in enumerate(p.count(f"{where}.steps", s.get("steps"), 4, least=2)):
            _thing(p, f"{where}.steps[{i}]", r)
    elif t == "hub":
        _thing(p, f"{where}.hub", s.get("hub"))
        for i, r in enumerate(p.count(f"{where}.items", s.get("items"), 4, least=2)):
            _thing(p, f"{where}.items[{i}]", r)
    elif t == "inspect":
        _thing(p, f"{where}.subject", s.get("subject"), need_label=False)
        for i, r in enumerate(p.count(f"{where}.flags", s.get("flags"), 3)):
            p.text(f"{where}.flags[{i}].text", r.get("text"), 22)
    elif t == "change":
        _thing(p, f"{where}.before", s.get("before"))
        _thing(p, f"{where}.after", s.get("after"))
        for i, r in enumerate(s.get("also") or []):
            p.text(f"{where}.also[{i}].text", r.get("text"), 22)
        if len(s.get("also") or []) > 3:
            p.append(f"{where}.also: at most 3")
    elif t == "many":
        _thing(p, f"{where}.thing", s.get("thing"), 34, need_label=False)
    elif t == "stack":
        for i, r in enumerate(p.count(f"{where}.layers", s.get("layers"), 4, least=2)):
            _thing(p, f"{where}.layers[{i}]", r, 22)
    elif t == "drawing":
        _check_drawing(p, where, s, episode)


def _check_drawing(p, where, s, episode):
    name = str(s.get("svg") or "")
    if not re.fullmatch(r"edit/drawings/[\w-]+\.svg", name):
        p.append(f'{where}.svg: must be "edit/drawings/<name>.svg"')
        return
    if episode is None:
        return
    f = Path(episode) / name
    if not f.is_file():
        p.append(f"{where}.svg: {name} does not exist")
        return
    text = f.read_text()
    if "viewBox" not in text:
        p.append(f"{where}.svg: needs a viewBox")
    if re.search(r"<script|<foreignObject|<image|\son\w+\s*=|href\s*=\s*[\"'](?!#)|url\((?!#)|@import", text, re.I):
        p.append(f"{where}.svg: no scripts, event handlers, images or outside links")
    off = sorted({c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b", text)} - BRAND)
    if off:
        p.append(f"{where}.svg: off-brand colours {', '.join(off)} (use the classes, or brand hex)")
    ids = set(re.findall(r'\bid="([\w-]+)"', text))
    for i, cue in enumerate(p.count(f"{where}.cues", s.get("cues"), 24)):
        if cue.get("do") not in CUES:
            p.append(f"{where}.cues[{i}].do: one of {', '.join(CUES)}")
        elif cue["do"] == "circle":
            if not all(isinstance(cue.get(k), (int, float)) for k in ("x", "y", "r")):
                p.append(f"{where}.cues[{i}]: circle needs x, y and r in drawing units")
        elif cue.get("id") not in ids:
            p.append(f'{where}.cues[{i}].id: "{cue.get("id")}" is not in {name}')


# --------------------------------------------------------------------- drawing
def _lines(text, chars):
    if "\n" in str(text):
        return str(text).replace("*", "").split("\n")
    out = [""]
    for word in str(text).replace("*", "").split():
        if out[-1] and len(out[-1]) + len(word) + 1 > chars:
            out.append("")
        out[-1] = f"{out[-1]} {word}".strip()
    return out


def _text(text, x, y, size, chars=18, anchor="middle", cls="m"):
    rows = "".join(f'<tspan x="{x}" dy="{0 if i == 0 else size * 1.15}">{html.escape(l)}</tspan>'
                   for i, l in enumerate(_lines(text, chars)))
    return f'<text class="{cls}" x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{rows}</text>'


def _icon(name, cx, cy, size):
    """The 3D object if there is one (it floats a little), else the flat line icon."""
    still = OBJECTS / f"{name}.png"
    if not still.exists():
        return f'<g transform="translate({cx - size / 2},{cy - size / 2}) scale({size / 200})">{ICONS[name]}</g>'
    sc = _SCENE
    (sc.public / "objects").mkdir(parents=True, exist_ok=True)
    shutil.copy(still, sc.public / "objects" / still.name)
    el, big = sc.id(), size * 1.08
    beats = int((sc.end - sc.start - 0.9) / 1.7)
    if beats > 0:
        sc.js.append(f'tl.to("#{el}",{{y:{-max(size // 30, 5)},duration:1.7,ease:"sine.inOut",yoyo:true,repeat:{beats - 1}}},{sc.start + 0.7 + (cx % 500) / 1000:.3f});')
    return f'<g id="{el}"><image href="objects/{name}.png" x="{cx - big / 2}" y="{cy - big / 2}" width="{big}" height="{big}"/></g>'


def _group(sc, inner, t, y=30):
    """A part that arrives at time t. Position lives inside, so GSAP owns the group's transform."""
    el = sc.id()
    sc.show(el, t, y)
    return f'<g id="{el}">{inner}</g>'


def _pad(x, y, colour="var(--ac)"):
    return f'<circle cx="{x}" cy="{y}" r="11" style="fill:var(--bg);stroke:{colour};stroke-width:5"/>'


def _travel(sc, x1, y1, x2, y2, t, until):
    """A circuit trace between two solder points, with a signal running along it."""
    line, out = sc.id(), []
    length = math.hypot(x2 - x1, y2 - y1)
    sc.js.append(f'tl.from("#{line}",{{attr:{{x2:{x1},y2:{y1}}},duration:.5,ease:"power2.out"}},{t});')
    out.append(f'<line id="{line}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" style="stroke:var(--ac);stroke-width:5"/>')
    out.append(_group(sc, _pad(x1, y1), t, 0))
    out.append(_group(sc, _pad(x2, y2), round(t + 0.45, 3), 0))
    dot, seconds = sc.id(), max(length / 420, 0.5)
    out.append(f'<circle id="{dot}" class="s" cx="{x1}" cy="{y1}" r="12" opacity="0"/>')
    start = t + 0.6
    while start + seconds < until - 0.3:
        sc.js.append(f'tl.fromTo("#{dot}",{{attr:{{cx:{x1},cy:{y1}}},opacity:1}},{{attr:{{cx:{x2},cy:{y2}}},opacity:1,duration:{seconds:.3f},ease:"none",immediateRender:false}},{start:.3f});')
        sc.js.append(f'tl.set("#{dot}",{{opacity:0}},{start + seconds:.3f});')
        start += seconds + 0.5
    return "".join(out)


def _tag(sc, text, x, y, w, t, bad):
    """A callout: solder point, label and an underline, like a note on a drawing."""
    colour = BAD if bad else "var(--ac)"
    return _group(sc, _pad(x + 14, y + 52, colour) + _text(text, x + 52, y + 66, 42, 99, "start")
                  + f'<path d="M{x + 14} {y + 92}H{x + w}" style="fill:none;stroke:{colour};stroke-width:4"/>', t)


def _measure(x1, x2, y):
    return f'<path d="M{x1} {y - 16}v32M{x2} {y - 16}v32M{x1} {y}H{x2}" style="fill:none;stroke:#8b9fd4;stroke-width:3"/>' + _pad(x1, y, "#8b9fd4") + _pad(x2, y, "#8b9fd4")


def _flow(sc, s, tall):
    steps, out = s["steps"], []
    n = len(steps)
    times = [sc.when(r.get("at"), sc.start + 0.4 + 1.2 * i) for i, r in enumerate(steps)]
    for i, (r, t) in enumerate(zip(steps, times)):
        if tall:
            y = 90 + i * (620 // n)
            if i:
                out.append(_travel(sc, 160, y - 620 // n + 120, 160, y - 65, max(t - 0.4, sc.start + 0.2), sc.end))
            out.append(_group(sc, _icon(r["icon"], 160, y + 20, 160) + _text(r["label"], 290, y + 36, 52, 18, "start"), t))
        else:
            wide = 1760 // n
            x = 80 + wide * i + wide // 2
            size = 310 if n < 4 else 250
            if i:
                out.append(_travel(sc, x - wide + size // 2 + 14, 530, x - size // 2 - 14, 530, max(t - 0.4, sc.start + 0.2), sc.end))
            out.append(_group(sc, _icon(r["icon"], x, 530, size) + _text(r["label"], x, 770, 42, 18)
                              + _measure(x - size // 2 - 10, x + size // 2 + 10, 860 if "\n" in r["label"] or len(r["label"]) > 18 else 815), t))
    return "".join(out)


def _hub(sc, s, tall):
    items, out = s["items"], []
    n = len(items)
    t0 = sc.when(s["hub"].get("at"), sc.start + 0.3)
    if tall:
        hx, hy = 425, 480
        spots = [(140 + i * (570 / max(n - 1, 1)), 110) for i in range(n)]
    else:
        hx, hy = 1440, 560
        spots = [(620, 570 + (i - (n - 1) / 2) * (640 / n)) for i in range(n)]
    for i, (r, (x, y)) in enumerate(zip(items, spots)):
        t = sc.when(r.get("at"), sc.start + 1.0 + 1.0 * i)
        if tall:
            out.append(_travel(sc, x, y + 140, hx + (x - hx) * 0.2, hy - 120, t + 0.2, sc.end))
            out.append(_group(sc, _icon(r["icon"], x, y, 120) + _text(r["label"], x, y + 95, 28, 12), t))
        else:
            out.append(_travel(sc, x + 100, y, hx - 180, hy + (y - hy) * 0.25, t + 0.2, sc.end))
            size = 150 if n < 4 else 120
            out.append(_group(sc, _icon(r["icon"], x, y, size) + _text(r["label"], x - size / 2 - 30, y + 14, 40, 16, "end"), t))
    out.append(_group(sc, _icon(s["hub"]["icon"], hx, hy, 280 if tall else 320)
                          + _text(s["hub"]["label"], hx, hy + (190 if tall else 225), 48, 18), t0))
    return "".join(out)


def _inspect(sc, s, tall):
    flags, out = s["flags"], []
    cx, cy, size = (425, 160, 290) if tall else (660, 525, 470)
    subject = _icon(s["subject"]["icon"], cx, cy, size)
    if s["subject"].get("label"):
        subject += _text(s["subject"]["label"], cx, cy + size / 2 + 80, 44, 24)
    out.append(_group(sc, subject, sc.start + 0.2))
    for i, r in enumerate(flags):
        t = sc.when(r.get("at"), sc.start + 1.4 + 1.6 * i)
        bad = r.get("tone") != "good"
        x, y, w = (75, 405 + 112 * i, 700) if tall else (1110, 340 + 170 * i, 700)
        if not tall:
            out.append(_travel(sc, cx + size * 0.45, cy + (i - 1) * 60, x - 20, y + 42, t, sc.end))
        out.append(_tag(sc, r["text"], x, y, w, t, bad))
    return "".join(out)


def _change(sc, s, tall):
    """The before picture is covered by tiles and comes back as the after picture."""
    cx, cy, size = (425, 165, 280) if tall else (620, 520, 420)
    t = sc.when(s["after"].get("at"), sc.start + (sc.end - sc.start) * 0.4)
    old, new = sc.id(), sc.id()
    sc.show(old, sc.start + 0.2)
    sc.js.append(f'tl.set("#{new}",{{opacity:0}},{max(sc.start - 0.5, 0):.3f});tl.set("#{old}",{{opacity:0}},{t + 0.35:.3f});tl.set("#{new}",{{opacity:1}},{t + 0.35:.3f});')
    out = []
    for el, side in ((old, s["before"]), (new, s["after"])):
        out.append(f'<g id="{el}">' + _icon(side["icon"], cx, cy, size) + _text(side["label"], cx, cy + size / 2 + 85, 46, 22) + "</g>")
    half = size / 2 + 20
    cell = half * 2 / 5
    for i in range(25):
        tile = sc.id()
        out.append(f'<rect id="{tile}" class="s" opacity="0" x="{cx - half + (i % 5) * cell}" y="{cy - half + (i // 5) * cell}" width="{cell - 4}" height="{cell - 4}" rx="8"/>')
        delay = ((i % 5) + (i // 5)) * 0.03
        sc.js.append(f'tl.to("#{tile}",{{opacity:1,duration:.1}},{t + delay:.3f});tl.to("#{tile}",{{opacity:0,duration:.14}},{t + 0.45 + delay:.3f});')
    for i, r in enumerate(s.get("also") or []):
        at = sc.when(r.get("at"), t + 0.9 + 0.8 * i)
        x, y, w = (75, 405 + 112 * i, 700) if tall else (1100, 340 + 160 * i, 700)
        out.append(_tag(sc, r["text"], x, y, w, at, r.get("tone") != "good"))
    return "".join(out)


def _many(sc, s, tall):
    cols, rows = (3, 4) if tall else (6, 3)
    step = max(min((sc.end - sc.start - 2.0) / (cols * rows), 0.35), 0.06)
    out = []
    for i in range(cols * rows):
        x = (150 + (i % cols) * 275) if tall else (235 + (i % cols) * 290)
        y = (80 + (i // cols) * 150) if tall else (340 + (i // cols) * 190)
        out.append(_group(sc, _icon(s["thing"]["icon"], x, y, 125 if tall else 170), round(sc.start + 0.3 + step * i, 3), 18))
    if s["thing"].get("label"):
        x, y = (425, 690) if tall else (960, 885)
        out.append(_group(sc, _text(s["thing"]["label"], x, y, 44, 60), sc.when(s["thing"].get("at"), sc.start + 1.0)))
    return "".join(out)


def _stack(sc, s, tall):
    layers, out = s["layers"], []
    height = 150 if tall else 145
    x, w, base = (75, 700, 680) if tall else (460, 1000, 900)
    for i, r in enumerate(layers):  # first layer is the bottom one
        t = sc.when(r.get("at"), sc.start + 0.5 + 1.4 * i)
        y = base - (i + 1) * (height + 14)
        inset = i * (24 if tall else 60)
        out.append(_group(sc, f'<rect class="k" x="{x + inset}" y="{y}" width="{w - 2 * inset}" height="{height}" rx="18"/>'
                              + _icon(r["icon"], x + inset + 90, y + height / 2, 110)
                              + _text(r["label"], x + inset + 180, y + height / 2 + 16, 44 if tall else 52, 24, "start"), t, -90))
    out.append(f'<path class="a" d="M{x - 30} {base}H{x + w + 30}"/>')
    return "".join(out)


def _drawing(sc, s, tall, episode):
    text = (Path(episode) / s["svg"]).read_text()
    box = re.search(r'viewBox="([^"]+)"', text)[1]
    inner = text[text.index(">", text.index("<svg")) + 1:text.rindex("</svg>")]
    inner = re.sub(r'\bid="', f'id="{sc.sid}-', inner)
    inner = re.sub(r'(href="|url\()#', rf"\g<1>#{sc.sid}-", inner)
    hidden, rings = set(), []
    for i, cue in enumerate(s["cues"]):
        t = sc.when(cue.get("at"), sc.start + 0.4 + 1.0 * i)
        do, el = cue["do"], f'#{sc.sid}-{cue.get("id")}'
        if do == "show":
            if el not in hidden:
                sc.js.append(f'tl.set("{el}",{{opacity:0}},{max(sc.start - 0.5, 0):.3f});')
                hidden.add(el)
            sc.js.append(f'tl.to("{el}",{{opacity:1,duration:.3}},{t});')
        elif do == "hide":
            sc.js.append(f'tl.to("{el}",{{opacity:0,duration:.25}},{t});')
        elif do == "move":
            sc.js.append(f'tl.to("{el}",{{x:{float(cue.get("x", 0))},y:{float(cue.get("y", 0))},duration:.7,ease:"power2.inOut"}},{t});')
        elif do == "pulse":
            for n in range(3):
                sc.js.append(f'tl.to("{el}",{{scale:1.08,transformOrigin:"center",duration:.22}},{t + n * 0.5:.3f});'
                             f'tl.to("{el}",{{scale:1,duration:.22}},{t + n * 0.5 + 0.24:.3f});')
        else:
            ring = sc.id()
            sc.show(ring, t, 0)
            rings.append(f'<circle id="{ring}" cx="{cue["x"]}" cy="{cue["y"]}" r="{cue["r"]}" fill="none" stroke="{BAD}" stroke-width="9" stroke-dasharray="20 14"/>')
    art = sc.id()
    sc.show(art, sc.start + 0.15, 0)
    where = 'x="0" y="60" width="850" height="620"' if tall else 'x="100" y="215" width="1720" height="715"'
    return f'<svg {where} viewBox="{box}"><g id="{art}">{inner}{"".join(rings)}</g></svg>'


def draw(sc, s, tall, episode):
    global _SCENE
    _SCENE = sc
    t = s["type"]
    if t == "drawing":
        inner = _drawing(sc, s, tall, episode)
    else:
        inner = {"flow": _flow, "hub": _hub, "inspect": _inspect, "change": _change, "many": _many, "stack": _stack}[t](sc, s, tall)
    if tall:
        return f'<svg class="pic" viewBox="0 0 850 740" width="850" height="650">{inner}</svg>'
    return f'<svg class="pic" viewBox="0 0 1920 1080" width="1920" height="1080">{inner}</svg>'
