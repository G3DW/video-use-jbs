"""Local, free replacement for the ElevenLabs Scribe call in transcribe.py.

whisper.cpp (whisper-cli) produces words + timestamps; speakers come from pitch,
which is reliable for the daily NotebookLM show (one male + one female voice).
Output is Scribe-shaped JSON (words / spacing entries with speaker_id), so
humanize_transcript.py, detect_speaker_gender.py and voice_dialogue.py work
unchanged.

Known differences from Scribe: no audio_event entries; fillers (um/uh) are
often dropped; numbers follow Whisper's style ("9th", "55"); word timings run
about 0.3 s earlier than Scribe's (measured on 2026-10-09; audio onsets suggest
Whisper is the closer of the two).

Usage:
    python helpers/transcribe_local.py <audio_or_video> --out transcript.json
    python helpers/transcribe_local.py ep.mp3 --out t.json --num-speakers 2
Env: WHISPER_MODEL (path to a ggml model), WHISPER_CLI (default: whisper-cli).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HOME = Path.home()
MODEL_CANDIDATES = [
    HOME / "Library/Application Support/com.prakashjoshipax.VoiceInk/WhisperModels/ggml-large-v3-turbo-q5_0.bin",
    HOME / ".cache/hyperframes/whisper/models/ggml-small.en.bin",
]
SR = 16000
NON_SPEECH = re.compile(r"^[\[\(].*[\]\)]$")


def find_model() -> Path:
    env = os.environ.get("WHISPER_MODEL")
    if env:
        p = Path(env).expanduser()
        if p.exists():
            return p
        sys.exit(f"WHISPER_MODEL not found: {p}")
    for p in MODEL_CANDIDATES:
        if p.exists():
            return p
    sys.exit("No whisper ggml model found. Set WHISPER_MODEL to a ggml-*.bin file.")


def extract_audio(src: Path, dest: Path) -> None:
    ffmpeg = (shutil.which("ffmpeg")
              or next((c for c in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if os.path.exists(c)), "ffmpeg"))
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR),
         "-c:a", "pcm_s16le", str(dest)],
        check=True,
    )


def run_whisper(wav: Path, model: Path, tmp: Path, language: str = "en", threads: int = 8) -> list[dict]:
    cli = (os.environ.get("WHISPER_CLI") or shutil.which("whisper-cli")
           or next((c for c in ("/opt/homebrew/bin/whisper-cli", "/usr/local/bin/whisper-cli")
                    if os.path.exists(c)), None))  # launchd/headless PATH lacks homebrew
    if not cli:
        sys.exit("whisper-cli not found (brew install whisper-cpp)")
    prefix = tmp / "whisper"
    subprocess.run(
        [cli, "-m", str(model), "-f", str(wav), "-l", language, "-oj", "-ml", "1", "-sow",
         "-of", str(prefix), "-np", "-t", str(threads)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    data = json.loads(Path(f"{prefix}.json").read_text())
    words = []
    for seg in data.get("transcription", []):
        text = seg.get("text", "").strip()
        if not text or NON_SPEECH.match(text):
            continue
        words.append({
            "text": text,
            "start": seg["offsets"]["from"] / 1000.0,
            "end": seg["offsets"]["to"] / 1000.0,
        })
    return words


def assign_speakers(words: list[dict], y: np.ndarray, num_speakers: int = 2) -> None:
    for w in words:
        w["speaker_id"] = "speaker_0"
    if num_speakers < 2 or not words:
        return
    import librosa
    hop = 320
    f0, voiced, _ = librosa.pyin(y, fmin=60, fmax=400, sr=SR, frame_length=1024, hop_length=hop)
    hop_s = hop / SR
    pitch: list[float | None] = []
    for w in words:
        i0 = int(w["start"] / hop_s)
        i1 = max(i0 + 1, int(w["end"] / hop_s))
        seg = f0[i0:i1][voiced[i0:i1]]
        pitch.append(float(np.median(seg)) if len(seg) else None)
    vals = np.array([p for p in pitch if p is not None])
    if len(vals) < 10:
        return
    c = np.array([np.percentile(vals, 15), np.percentile(vals, 85)])
    for _ in range(30):
        a = np.abs(vals[:, None] - c[None, :]).argmin(1)
        c = np.array([vals[a == k].mean() if (a == k).any() else c[k] for k in range(2)])
    thr = float(c.mean())
    lab: list[int | None] = [None if p is None else int(p >= thr) for p in pitch]
    # unvoiced words take the nearest voiced neighbour (previous first)
    last = None
    for i, v in enumerate(lab):
        if v is None:
            lab[i] = last
        else:
            last = v
    nxt = None
    for i in range(len(lab) - 1, -1, -1):
        if lab[i] is None:
            lab[i] = nxt
        else:
            nxt = lab[i]
    # smooth: duration-weighted vote over +-3 words, own vote counted twice
    dur = [max(0.04, w["end"] - w["start"]) for w in words]
    sm = []
    for i in range(len(words)):
        score = 0.0
        for j in range(max(0, i - 3), min(len(words), i + 4)):
            if lab[j] is None:
                continue
            wt = dur[j] * (2.0 if j == i else 1.0)
            score += wt if lab[j] == 1 else -wt
        sm.append(1 if score > 0 else 0)
    first = sm[0]  # Scribe names whoever speaks first speaker_0
    for w, s in zip(words, sm):
        w["speaker_id"] = "speaker_0" if s == first else "speaker_1"


def to_scribe_payload(words: list[dict], duration: float, engine: str) -> dict:
    out: list[dict] = []
    for i, w in enumerate(words):
        out.append({"text": w["text"], "start": w["start"], "end": w["end"], "type": "word",
                    "speaker_id": w["speaker_id"], "logprob": 0.0})
        if i + 1 < len(words):
            nxt = words[i + 1]
            out.append({"text": " ", "start": w["end"], "end": max(w["end"], nxt["start"]), "type": "spacing",
                        "speaker_id": w["speaker_id"], "logprob": 0.0})
    return {
        "language_code": "eng",
        "language_probability": 1.0,
        "text": " ".join(w["text"] for w in words),
        "words": out,
        "audio_duration_secs": round(duration, 3),
        "engine": engine,
    }


def transcribe_local(src: Path, num_speakers: int = 2, language: str = "en") -> dict:
    import librosa
    model = find_model()
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        wav = tmp / "audio.wav"
        extract_audio(src, wav)
        words = run_whisper(wav, model, tmp, language=language)
        y, _ = librosa.load(str(wav), sr=SR)
    if not words:
        sys.exit("whisper produced no words")
    assign_speakers(words, y, num_speakers)
    return to_scribe_payload(words, len(y) / SR, f"whisper.cpp {model.name} + pitch diarization")


def main() -> None:
    ap = argparse.ArgumentParser(description="Local Scribe-shaped transcript (whisper.cpp + pitch diarization)")
    ap.add_argument("audio", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--num-speakers", type=int, default=2)
    ap.add_argument("--language", default="en")
    args = ap.parse_args()
    payload = transcribe_local(args.audio, args.num_speakers, args.language)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2))
    n = sum(1 for w in payload["words"] if w["type"] == "word")
    print(f"saved {args.out} ({n} words, {payload['audio_duration_secs']}s, {payload['engine']})")


if __name__ == "__main__":
    main()
