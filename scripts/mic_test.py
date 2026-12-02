#!/usr/bin/env python3
"""
Aven mic test — see exactly what Aven hears, live.

    python3 scripts/mic_test.py

Speak commands normally. For each one you'll see the transcription, how long
speech-to-text took, and which action Aven would run. Ctrl+C to stop.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

import sys
import time
import threading

import numpy as np
import pyaudio

from src.core.assistant_engine import Config, VoiceEngine, UtteranceSegmenter, IntentParser


def main():
    print("Loading speech model…")
    voice = VoiceEngine()
    parser = IntentParser.__new__(IntentParser)
    seg = UtteranceSegmenter(voice.vad)

    pa = pyaudio.PyAudio()
    try:
        info = pa.get_default_input_device_info()
        print(f"🎤 Input device: {info.get('name')}")
    except Exception:
        print("⚠️  No default input device found — check System Settings › Sound › Input")
    stream = pa.open(format=pyaudio.paInt16, channels=1, rate=Config.SAMPLE_RATE,
                     input=True, frames_per_buffer=Config.CHUNK_SIZE)
    print(f"Speech detection: {'Silero VAD (neural)' if voice.vad else 'energy threshold'}")
    print("Speak now… (Ctrl+C to quit)\n")

    def handle(audio: bytes):
        t0 = time.time()
        text = voice.transcribe(audio)
        dt = time.time() - t0
        if not text:
            print(f"\r   (ignored noise / unclear audio, {len(audio)/2/Config.SAMPLE_RATE:.1f}s)          ")
            return
        try:
            action = IntentParser._rule_based(parser, text).action
        except Exception as e:
            action = f"error: {e}"
        print(f"\r✅ heard: \"{text}\"   →  action: {action}   (STT {dt:.2f}s)          ")

    peak_hist = []
    try:
        while True:
            data = stream.read(Config.CHUNK_SIZE, exception_on_overflow=False)
            arr = np.frombuffer(data, dtype=np.int16)
            level = int(np.abs(arr).mean())
            peak_hist = (peak_hist + [level])[-15:]
            audio = seg.feed(data)
            bar = "█" * min(40, max(peak_hist) // 40)
            state = "🔴 REC " if seg.recording else "   ··· "
            sys.stdout.write(f"\r{state} level {max(peak_hist):5d} {bar:<40}")
            sys.stdout.flush()
            if audio:
                threading.Thread(target=handle, args=(audio,), daemon=True).start()
    except KeyboardInterrupt:
        print("\nBye.")
    finally:
        stream.stop_stream(); stream.close(); pa.terminate()


if __name__ == "__main__":
    main()

