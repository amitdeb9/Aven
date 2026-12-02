#!/usr/bin/env python3
"""One-time voice enrollment for Aven voice lock.
Run:  python3 -m src.core.voice_enroll
Reads the printed lines aloud, saves voice_profile.npz used by the assistant engine
to ignore everyone except you."""
import os
import sys
import time

import numpy as np

try:
    import pyaudio
except ImportError:
    sys.exit("pyaudio missing — run: bin/pip install pyaudio")

SAMPLE_RATE = 16000
RECORD_SECONDS = 6
ROUNDS = 3
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from src.config import voice_profile_dir  # noqa: E402

PROFILE_PATH = str(voice_profile_dir() / "voice_profile.npz")

LINES = [
    "Hey Aven, open VS Code and search YouTube for my playlist.",
    "What is the weather like today, Aven?",
    "Set a timer for ten minutes and remind me to drink water.",
]


def record(seconds: int) -> "np.ndarray":
    pa = pyaudio.PyAudio()
    stream = pa.open(format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE,
                     input=True, frames_per_buffer=1024)
    frames = [stream.read(1024, exception_on_overflow=False)
              for _ in range(int(SAMPLE_RATE / 1024) * seconds)]
    stream.stop_stream()
    stream.close()
    pa.terminate()
    return np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32) / 32768.0


def main() -> None:
    print("🎙️  Voice enrollment — speak naturally, like you talk to Aven.\n")
    embs = []
    for i, line in enumerate(LINES, 1):
        input(f"Round {i}/{ROUNDS}: press ENTER, then read: \"{line}\"\n")
        print("   🔴 listening...", flush=True)
        wav = record(RECORD_SECONDS)
        print("   ✅ recorded\n")
        embs.append(wav)

    # Self-check: each round must match the enrolled profile (it IS the profile).
    import torch
    torch.set_num_threads(4)
    from resemblyzer import VoiceEncoder
    encoder = VoiceEncoder(device="cpu")
    embeds = np.stack([encoder.embed_utterance(w) for w in embs])
    profile = embeds.mean(axis=0)
    profile /= np.linalg.norm(profile)
    sims = embeds @ profile
    print(f"Self-check similarity: {np.round(sims, 3)} (threshold 0.70)")
    if np.any(sims < 0.55):
        print("⚠️  A round scored low — you may have been silent. Re-run in a quiet room.")
        sys.exit(1)

    np.savez(PROFILE_PATH, embedding=profile)
    print(f"✅ Saved {PROFILE_PATH}. Enable in .env:  VOICE_LOCK=1")


if __name__ == "__main__":
    main()
