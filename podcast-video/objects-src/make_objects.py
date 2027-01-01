#!/usr/bin/env python3
"""Render the 3D objects the picture scenes use (Joe, 2027-01-01). Run by hand when an object is added
or changed; the daily run only reads the PNGs. Needs the sandboxed Bob at ~/.local/share/jbs-bob/bob.

    .venv/bin/python3 podcast-video/objects-src/make_objects.py [name ...]
"""
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

HOME = Path.home() / ".local/share/jbs-bob"
OUT = Path(__file__).resolve().parent.parent / "hf-broll-assets/objects"
HEAD = '''
TEAL="#4dd9c0"
SKY="#5bcfea"
PERI="#8b9fd4"
NAVY="#243a4f"
LIGHT="#ebf0f5"
SLATE="#a8b8cc"
AMBER="#e8c26a"
CORAL="#e8806a"
def slab(w,h,d=0.22,r=0.14) = extrude2d(rect2d(w,h) | fillet2d(r), 0, d) | rot(90,0,0) | move(0,d/2,0) | bevel(all,0.025,segs=3)
def bar(x,z,w,h=0.1,y=-0.16) = box(w,0.08,h) | bevel(all,0.02) | move(x,y,z)
def rod(a,b,r=0.07) = tube([a,b], r=r)
'''
# front faces -y. One statement per line: a part has one colour.
OBJECTS = {
    "person": 'torso = revolve([(0,0),(0.62,0),(0.7,0.2),(0.6,0.75),(0.42,1.1),(0.18,1.22),(0,1.22)], segs=64) | smooth() | mat("fabric", color="#4dd9c0")\nneck = cyl(0.17,0.3,z0=1.1,segs=48) | mat("skin", color="#e0ac8a")\nhead = sphere(0.62,segs=96) | scale(0.95,0.92,1.02) | move(0,0,1.9) | mat("skin", color="#e8b594", roughness=0.6)\nears = sphere(0.13) | scale(0.6,0.8,1) | move(0.6,0,1.86) | add(sphere(0.13) | scale(0.6,0.8,1) | move(-0.6,0,1.86)) | mat("skin", color="#e0ac8a")\nhair = sphere(0.66,segs=96) | scale(0.97,0.95,1.0) | move(0,0.05,1.98) | cut(box(1.6,1.0,1.0) | rot(20,0,0) | move(0,-0.62,1.68)) | mat("plastic", color="#243a4f", roughness=0.7)\neyes = sphere(0.075) | move(0.2,-0.555,1.9) | add(sphere(0.075) | move(-0.2,-0.555,1.9)) | mat("plastic", color="#1b2a3b", roughness=0.2)\nbrows = tube([(0.1,-0.57,2.06),(0.22,-0.58,2.09),(0.32,-0.53,2.06)], r=0.025) | add(tube([(-0.1,-0.57,2.06),(-0.22,-0.58,2.09),(-0.32,-0.53,2.06)], r=0.025)) | mat("plastic", color="#243a4f")\nnose = sphere(0.075) | move(0,-0.59,1.75) | mat("skin", color="#dca282")\nmouth = tube(spline([(-0.17,-0.54,1.6),(0,-0.575,1.55),(0.17,-0.54,1.6)],8), r=0.028) | mat("plastic", color="#8a4b45")\narms = tube(spline([(0.55,0,0.85),(0.85,-0.1,0.55),(0.78,-0.45,0.35)],8), r=0.14) | add(tube(spline([(-0.55,0,0.85),(-0.85,-0.1,0.55),(-0.78,-0.45,0.35)],8), r=0.14)) | mat("fabric", color="#4dd9c0")\nhands = sphere(0.17) | move(0.76,-0.52,0.34) | add(sphere(0.17) | move(-0.76,-0.52,0.34)) | mat("skin", color="#e8b594")',
    "phone": 'body = slab(1.3,2.4) | P(NAVY)\nscreen = slab(1.14,2.2,0.06,0.09) | move(0,-0.12,0) | P(LIGHT)\nnotch = bar(0,0.98,0.4,0.09) | P(NAVY)\nr1 = bar(0,0.45,0.86,0.3) | P(TEAL)\nr2 = bar(0,0,0.86,0.3) | P(PERI)\nr3 = bar(0,-0.45,0.86,0.3) | P(SKY)',
    "laptop": 'lid = slab(2.5,1.6,0.14,0.1) | move(0,0.55,0.86) | P(NAVY)\nscreen = slab(2.3,1.4,0.05,0.05) | move(0,0.46,0.86) | P(LIGHT)\nbase = box(2.5,1.4,0.14) | bevel(all,0.04,segs=3) | move(0,-0.14,0) | P(SLATE)\nkeys = box(2.0,0.7,0.03) | move(0,0.02,0.08) | P(NAVY)\nl1 = bar(-0.35,1.15,1.3,0.14,0.41) | P(TEAL)\nl2 = bar(-0.15,0.85,1.7,0.14,0.41) | P(PERI)\nl3 = bar(-0.5,0.55,1.0,0.14,0.41) | P(SKY)',
    "document": 'page = slab(1.6,2.2,0.14,0.06) | P(LIGHT)\nhead = bar(-0.15,0.7,1.0,0.18,-0.1) | P(TEAL)\nl1 = bar(0,0.25,1.2,0.1,-0.1) | P(PERI)\nl2 = bar(0,-0.1,1.2,0.1,-0.1) | P(PERI)\nl3 = bar(0,-0.45,1.2,0.1,-0.1) | P(PERI)\nl4 = bar(-0.25,-0.8,0.7,0.1,-0.1) | P(PERI)',
    "checklist": 'board = slab(1.8,2.3) | P(NAVY)\npage = slab(1.55,1.95,0.06,0.06) | move(0,-0.12,-0.08) | P(LIGHT)\nclip = slab(0.7,0.28,0.18,0.08) | move(0,-0.14,1.1) | P(SLATE)\nb1 = bar(-0.5,0.45,0.26,0.26,-0.19) | P(TEAL)\nb2 = bar(-0.5,-0.1,0.26,0.26,-0.19) | P(TEAL)\nb3 = bar(-0.5,-0.65,0.26,0.26,-0.19) | P(PERI)\nl1 = bar(0.17,0.45,0.8,0.11,-0.19) | P(NAVY)\nl2 = bar(0.17,-0.1,0.8,0.11,-0.19) | P(NAVY)\nl3 = bar(0.17,-0.65,0.8,0.11,-0.19) | P(NAVY)',
    "chat": 'bubble = slab(2.3,1.5,0.35,0.4) | move(0,0,0.25) | P(TEAL)\ntail = extrude2d([(-0.75,0),(-0.2,0),(-0.85,-0.55)],0,0.35) | rot(90,0,0) | move(0,0.17,-0.42) | P(TEAL)\nd1 = sphere(0.14) | move(-0.55,-0.2,0.25) | P(NAVY)\nd2 = sphere(0.14) | move(0,-0.2,0.25) | P(NAVY)\nd3 = sphere(0.14) | move(0.55,-0.2,0.25) | P(NAVY)',
    "mail": 'env = slab(2.4,1.6,0.24,0.1) | P(LIGHT)\nflap1 = rod((-1.1,-0.14,0.68),(0,-0.14,-0.05),0.07) | P(PERI)\nflap2 = rod((1.1,-0.14,0.68),(0,-0.14,-0.05),0.07) | P(PERI)\nseal = sphere(0.2) | move(0,-0.14,-0.05) | P(TEAL)',
    "folder": 'tab = slab(0.9,0.4,0.14,0.08) | move(-0.6,0.12,0.82) | P("#6d82bd")\nback = slab(2.3,1.6,0.14,0.1) | move(0,0.12,0) | P("#6d82bd")\npaper = slab(1.9,1.4,0.06,0.04) | move(0,0,0.2) | P(LIGHT)\nfront = slab(2.3,1.3,0.14,0.1) | move(0,-0.14,-0.17) | P(PERI)',
    "server": 'u1 = slab(2.1,0.62,0.9,0.08) | move(0,0,0.72) | P(NAVY)\nu2 = slab(2.1,0.62,0.9,0.08) | P(NAVY)\nu3 = slab(2.1,0.62,0.9,0.08) | move(0,0,-0.72) | P(NAVY)\na = sphere(0.09) | move(-0.75,-0.48,0.72) | P(TEAL)\nb = sphere(0.09) | move(-0.75,-0.48,0) | P(TEAL)\nc = sphere(0.09) | move(-0.75,-0.48,-0.72) | P(AMBER)\nv1 = bar(0.3,0.72,1.0,0.09,-0.47) | P(SLATE)\nv2 = bar(0.3,0,1.0,0.09,-0.47) | P(SLATE)\nv3 = bar(0.3,-0.72,1.0,0.09,-0.47) | P(SLATE)',
    "database": 'd1 = cyl(0.95,0.55,segs=64) | bevel(all,0.07,segs=3) | move(0,0,0.66) | P(TEAL)\nd2 = cyl(0.95,0.55,segs=64) | bevel(all,0.07,segs=3) | P(SKY)\nd3 = cyl(0.95,0.55,segs=64) | bevel(all,0.07,segs=3) | move(0,0,-0.66) | P(PERI)',
    "calendar": 'body = slab(2.2,2.0,0.3,0.14) | P(LIGHT)\ntop = slab(2.2,0.5,0.34,0.1) | move(0,-0.02,0.76) | P(TEAL)\nk1 = rod((-0.6,-0.2,0.85),(-0.6,-0.2,1.25),0.08) | P(NAVY)\nk2 = rod((0.6,-0.2,0.85),(0.6,-0.2,1.25),0.08) | P(NAVY)\n_d = box(0.34,0.08,0.3) | bevel(all,0.03)\ndays = _d | move(-0.6,-0.17,0.15) | add(_d | move(0,-0.17,0.15)) | add(_d | move(0.6,-0.17,0.15)) | add(_d | move(-0.6,-0.17,-0.4)) | add(_d | move(0.6,-0.17,-0.4)) | P(PERI)\ntoday = _d | move(0,-0.19,-0.4) | P(CORAL)',
    "clock": 'rim = cyl(1.15,0.35,axis=y,segs=96) | bevel(all,0.08,segs=3) | P(TEAL)\nface = cyl(0.95,0.06,axis=y,segs=96) | move(0,-0.19,0) | P(LIGHT)\nh = rod((0,-0.26,0),(0,-0.26,0.68),0.065) | P(NAVY)\nm = rod((0,-0.26,0),(0.45,-0.26,-0.18),0.065) | P(NAVY)\nhub = sphere(0.12) | move(0,-0.27,0) | P(NAVY)',
    "money": 'c3 = cyl(0.95,0.22,segs=64) | bevel(all,0.05,segs=3) | move(0.35,0.5,-0.55) | P("#c9a552")\nc2 = cyl(0.95,0.22,segs=64) | bevel(all,0.05,segs=3) | move(0.35,0.5,-0.3) | P(AMBER)\ncoin = cyl(0.9,0.24,axis=y,segs=64) | bevel(all,0.06,segs=3) | move(-0.35,-0.5,0.1) | P(AMBER)\ns = tube(spline([(-0.1,-0.66,0.45),(-0.6,-0.66,0.5),(-0.62,-0.66,0.18),(-0.1,-0.66,0.05),(-0.08,-0.66,-0.28),(-0.6,-0.66,-0.26)],6), r=0.075) | P(LIGHT)\nline = rod((-0.35,-0.66,-0.48),(-0.35,-0.66,0.72),0.05) | P(LIGHT)',
    "search": 'ring = torus(0.72,0.17,segs=96) | rot(90,0,0) | move(-0.25,0,0.3) | P(TEAL)\nglass = cyl(0.62,0.08,axis=y,segs=96) | move(-0.25,0,0.3) | mat("ceramic", color=SKY)\nhandle = rod((0.3,0,-0.24),(0.98,0,-0.92),0.18) | P(NAVY)',
    "gear": 'body = cyl(0.85,0.34,axis=y,segs=64) | P(PERI)\nteeth = box(0.34,0.34,0.3) | bevel(all,0.04) | move(0,0,0.92) | radial(10,axis=y) | P(PERI)\nhole = cyl(0.32,0.4,axis=y,segs=64) | P(NAVY)',
    "chip": 'body = box(1.5,0.28,1.5) | bevel(all,0.05,segs=3) | P(NAVY)\ndie = box(0.72,0.1,0.72) | bevel(all,0.03,segs=2) | move(0,-0.17,0) | P(TEAL)\n_p = box(0.3,0.08,0.11)\npins = _p | move(0.88,0,-0.48) | add(_p | move(0.88,0,-0.16)) | add(_p | move(0.88,0,0.16)) | add(_p | move(0.88,0,0.48)) | radial(4,axis=y) | P(SLATE)',
    "image": 'frame = slab(2.3,1.8,0.24,0.1) | P(LIGHT)\nsky = slab(2.0,1.5,0.05,0.04) | move(0,-0.13,0) | P(NAVY)\nsun = sphere(0.22) | move(-0.5,-0.2,0.3) | P(AMBER)\nm1 = extrude2d([(-0.95,0),(-0.35,0.75),(0.25,0)],0,0.1) | rot(90,0,0) | move(0,-0.12,-0.72) | P(TEAL)\nm2 = extrude2d([(-0.2,0),(0.4,0.95),(0.95,0)],0,0.1) | rot(90,0,0) | move(0,-0.16,-0.72) | P(PERI)',
    "cube": 'c = box(1.6) | bevel(all,0.09,segs=4) | rot(0,0,-28) | P(TEAL)',
    "shop": 'walls = box(2.1,1.2,1.4) | bevel(all,0.03) | move(0,0,-0.25) | P(LIGHT)\ndoor = bar(-0.4,-0.5,0.55,0.9,-0.62) | P(NAVY)\nwin = bar(0.48,-0.28,0.7,0.5,-0.62) | P(SKY)\nsign = box(2.3,1.3,0.28) | bevel(all,0.05) | move(0,0,0.6) | P(NAVY)\n_a = cyl(0.24,0.42,axis=y,segs=32)\nawn = _a | move(-0.82,-0.62,0.42) | add(_a | move(0,-0.62,0.42)) | add(_a | move(0.82,-0.62,0.42)) | P(TEAL)\nawn2 = _a | move(-0.41,-0.62,0.42) | add(_a | move(0.41,-0.62,0.42)) | P(LIGHT)',
    "truck": 'cargo = box(1.7,1.0,1.2) | bevel(all,0.08,segs=3) | move(-0.45,0,0.2) | P(TEAL)\ncab = box(0.85,1.0,0.85) | bevel(all,0.18,segs=4) | move(0.9,0,0.02) | P(NAVY)\nwin = bar(1.0,0.15,0.45,0.35,-0.52) | P(SKY)\n_w = cyl(0.33,0.22,axis=y,segs=48) | bevel(all,0.05,segs=2)\nwheels = _w | move(-0.85,-0.5,-0.5) | add(_w | move(0.85,-0.5,-0.5)) | P("#1b2a3b")\nhubs = cyl(0.13,0.26,axis=y) | move(-0.85,-0.52,-0.5) | add(cyl(0.13,0.26,axis=y) | move(0.85,-0.52,-0.5)) | P(SLATE)',
    "wrench": '_head = cyl(0.62,0.3,axis=y,segs=64) | cut(box(0.46,0.5,0.8) | move(0,0,0.42)) | bevel(all,0.04)\nhead = _head | rot(0,45,0) | move(0.62,0,0.62) | P(SLATE)\nshaft = rod((0.42,0,0.42),(-0.85,0,-0.85),0.16) | P(SLATE)\ngrip = rod((-0.35,0,-0.35),(-0.9,0,-0.9),0.21) | P(TEAL)',
    "pin": 'top = sphere(0.72) | move(0,0,0.45) | P(CORAL)\ntip = cone(0.02,0.62,0.9) | move(0,0,-0.45) | P(CORAL)\ndot = sphere(0.28) | move(0,-0.6,0.5) | P(LIGHT)',
    "star": 'st = extrude2d([(1.2*cos(radians(90+36*i)) if i%2==0 else 0.54*cos(radians(90+36*i)), 1.2*sin(radians(90+36*i)) if i%2==0 else 0.54*sin(radians(90+36*i))) for i in range(10)],0,0.42) | rot(90,0,0) | move(0,0.21,0) | bevel(all,0.06,segs=2) | P(AMBER)',
    "bell": 'dome = revolve([(0,1.45),(0.35,1.35),(0.6,1.0),(0.68,0.45),(0.95,0.12),(0.95,0),(0,0)],segs=64) | smooth() | move(0,0,-0.6) | P(AMBER)\nrim = torus(0.92,0.09,segs=64) | move(0,0,-0.55) | P("#c9a552")\nknob = sphere(0.16) | move(0,0,0.95) | P("#c9a552")\nclap = sphere(0.22) | move(0,0,-0.78) | P(NAVY)',
    "lock": 'shackle = torus(0.55,0.15,segs=64) | rot(90,0,0) | move(0,0,0.35) | P(SLATE)\nbody = slab(1.75,1.35,0.6,0.22) | move(0,0,-0.35) | P(TEAL)\nkey = cyl(0.17,0.1,axis=y) | move(0,-0.33,-0.25) | P(NAVY)\nslot = bar(0,-0.52,0.12,0.36,-0.33) | P(NAVY)',
    "question": 'disc = cyl(1.15,0.35,axis=y,segs=96) | bevel(all,0.09,segs=3) | P(PERI)\nhook = tube(spline([(-0.35,-0.28,0.25),(-0.25,-0.28,0.6),(0.2,-0.28,0.65),(0.38,-0.28,0.35),(0.2,-0.28,0.08),(0,-0.28,-0.08),(0,-0.28,-0.28)],6), r=0.12) | P(LIGHT)\ndot = sphere(0.15) | move(0,-0.28,-0.62) | P(LIGHT)',
    "check": 'disc = cyl(1.15,0.35,axis=y,segs=96) | bevel(all,0.09,segs=3) | P(TEAL)\nmark = tube([(-0.55,-0.25,0.02),(-0.15,-0.25,-0.4),(0.6,-0.25,0.4)], r=0.14) | P(LIGHT)',
    "cross": 'disc = cyl(1.15,0.35,axis=y,segs=96) | bevel(all,0.09,segs=3) | P(CORAL)\nx1 = rod((-0.45,-0.25,0.45),(0.45,-0.25,-0.45),0.14) | P(LIGHT)\nx2 = rod((0.45,-0.25,0.45),(-0.45,-0.25,-0.45),0.14) | P(LIGHT)',
    "code": 'win = slab(2.5,1.8,0.24,0.14) | P(NAVY)\nlt = tube([(-0.45,-0.2,0.42),(-0.9,-0.2,0),(-0.45,-0.2,-0.42)], r=0.09) | P(TEAL)\ngt = tube([(0.45,-0.2,0.42),(0.9,-0.2,0),(0.45,-0.2,-0.42)], r=0.09) | P(TEAL)\nsl = rod((0.18,-0.2,0.5),(-0.18,-0.2,-0.5),0.09) | P(LIGHT)',
    "chart": 'base = box(2.4,0.9,0.14) | bevel(all,0.04) | move(0,0,-0.9) | P(NAVY)\nb1 = box(0.5,0.5,0.7) | bevel(all,0.06,segs=3) | move(-0.72,0,-0.48) | P(PERI)\nb2 = box(0.5,0.5,1.2) | bevel(all,0.06,segs=3) | move(0,0,-0.23) | P(SKY)\nb3 = box(0.5,0.5,1.75) | bevel(all,0.06,segs=3) | move(0.72,0,0.04) | P(TEAL)',
    "video": 'board = box(2.0,0.14,1.15,z0=0) | bevel(all,0.03,segs=2) | mat("plastic", color="#243a4f")\nbase = box(2.0,0.16,0.24,z0=1.15) | bevel(all,0.02) | P(LIGHT)\nbs = box(0.2,0.18,0.24,z0=1.15) | move(-0.72,0,0) | array(4,(0.48,0,0)) | P(NAVY)\ntop = box(2.0,0.16,0.24,z0=1.41) | bevel(all,0.02) | rot(0,-22,0,origin=(-1.0,0,1.41)) | P(LIGHT)\nts = box(0.2,0.18,0.24,z0=1.41) | move(-0.72,0,0) | array(4,(0.48,0,0)) | rot(0,-22,0,origin=(-1.0,0,1.41)) | P(TEAL)\nhinge = cyl(0.09,0.22,axis=y) | move(-0.94,0,1.40) | mat("steel")',
}


def paint(script):
    """`| P(TEAL)` is shorthand for a satin plastic of that colour."""
    return re.sub(r"\| P\(([^()]*)\)", r'| mat("plastic", color=\1, roughness=0.35)', script)


def render(name):
    z, fov = {"video": (1.0, 34), "person": (1.3, 40)}.get(name, (0.0, 34))
    tail = f'\ncamera((1.9,-6.2,{1.9 + z}), (0,0,{z}), fov={fov})\nrender(size=(900,900), spp=48, ground=false, transparent=true)\n'
    (HOME / "work" / f"{name}.pipe").write_text(HEAD + paint(OBJECTS[name]) + tail)
    r = subprocess.run([str(HOME / "bob"), "eval", "-q", "--render", f"{name}.png", f"{name}.pipe"], capture_output=True, text=True)
    png = HOME / "work" / f"{name}.png"
    if r.returncode or not png.exists():
        return print(f"FAIL {name}: {(r.stdout + r.stderr).strip()[:400]}")
    image = Image.open(png).convert("RGBA")
    image = image.crop(image.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())
    side = int(max(image.size) * 1.04)  # same padding for every object, so sizes match on screen
    square = Image.new("RGBA", (side, side))
    square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    square.resize((520, 520), Image.LANCZOS).save(OUT / f"{name}.png", optimize=True)
    png.unlink()
    print(f"ok   {name}")


if __name__ == "__main__":
    for n in sys.argv[1:] or OBJECTS:
        render(n)
