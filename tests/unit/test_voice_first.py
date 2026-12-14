"""Voice-first reminders, the 20-20-20 eye-rest count, instant voice clips and the wake-word reply.

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import logging
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src.automation import eye_rest  # noqa: E402
from src.core import assistant_engine as engine  # noqa: E402
from src.core.phrase_cache import PhraseCache  # noqa: E402

logging.getLogger("aven").setLevel(logging.CRITICAL)


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += max(0.0, seconds)


class ClipVoice:
    """Records every clip with the (fake) time it started."""

    def __init__(self, clock, on_play=None):
        self.clock, self.on_play = clock, on_play
        self.played, self.barge = [], []
        self.is_speaking = threading.Event()
        self.said = []

    def play_phrase(self, text, wait=True, gate_mic=True):
        self.played.append((round(self.clock() - 1000.0, 2), text, gate_mic))
        if wait:
            self.clock.sleep(2.0)          # an intro line takes a moment to say
        if self.on_play:
            self.on_play(text)
        return True

    def set_barge_in(self, on):
        self.barge.append(on)

    def speak(self, text, force=False):
        self.said.append(text)
        return True


class EyeRestTests(unittest.TestCase):
    def run_routine(self, on_play=None):
        clock = FakeClock()
        voice = ClipVoice(clock, on_play)
        routine = eye_rest.EyeRestRoutine(voice, clock=clock, sleep=clock.sleep)
        routine.title = "Boss"
        routine._active.set()
        routine._run()
        return routine, voice

    def test_counts_one_to_twenty_on_a_one_second_beat_then_finishes(self):
        routine, voice = self.run_routine()
        texts = [t for _, t, _ in voice.played]
        self.assertEqual(texts[0], eye_rest.INTRO)
        self.assertEqual(texts[1], "Boss, I'm starting the count.")
        self.assertEqual(texts[2:22], [str(n) for n in range(1, 21)])
        self.assertEqual(texts[-1], "Time's finished, Boss, you can work now.")
        numbers = [at for at, t, _ in voice.played if t.isdigit()]
        self.assertEqual([round(b - a, 2) for a, b in zip(numbers, numbers[1:])], [1.0] * 19)
        finish_at = voice.played[-1][0]
        self.assertEqual(finish_at - numbers[0], 20.0)          # 20 seconds after "1"
        # numbers leave the mic open (so "stop" is heard); intro and finish are gated as usual
        self.assertTrue(all(not gate for _, t, gate in voice.played if t.isdigit()))
        self.assertTrue(voice.played[0][2] and voice.played[-1][2])
        self.assertEqual(voice.barge[-1], False)
        self.assertFalse(routine.active)

    def test_stop_mutes_numbers_but_the_timer_keeps_running(self):
        holder = {}

        def on_play(text):
            if text == "5":
                self.assertTrue(holder["r"].hush())

        clock = FakeClock()
        voice = ClipVoice(clock, on_play)
        routine = eye_rest.EyeRestRoutine(voice, clock=clock, sleep=clock.sleep)
        holder["r"] = routine
        routine.title = "Sir"
        routine._active.set()
        routine._run()
        texts = [t for _, t, _ in voice.played]
        self.assertIn("5", texts)
        self.assertNotIn("6", texts)
        self.assertEqual(texts[-1], "Time's finished, Sir, you can work now.")
        one = next(at for at, t, _ in voice.played if t == "1")
        self.assertEqual(voice.played[-1][0] - one, 20.0)       # still on time
        self.assertFalse(routine.hush())                        # nothing left to mute

    def test_stop_phrases(self):
        for said in ("stop", "Stop.", "aven stop", "hey aven stop", "okay stop please", "stop counting"):
            self.assertTrue(eye_rest.is_stop(said), said)
        for said in ("five", "don't stop me now", "stop the music and play jazz", ""):
            self.assertFalse(eye_rest.is_stop(said), said)

    def test_every_line_is_in_the_clip_list(self):
        lines = eye_rest.phrases()
        self.assertIn(eye_rest.INTRO, lines)
        self.assertIn("20", lines)
        self.assertIn("Time's finished, Sir, you can work now.", lines)


class ProactiveTests(unittest.TestCase):
    def setUp(self):
        self.runs = []
        patch = mock.patch("subprocess.run", lambda args, **k: self.runs.append(args))
        patch.start()
        self.addCleanup(patch.stop)
        saved = {k: getattr(engine.Config, k) for k in (
            "WATER_REMINDER_ENABLED", "WATER_REMINDER_MINUTES", "NEWS_BRIEFING_ENABLED", "EYE_REMINDER_ENABLED")}
        self.addCleanup(lambda: [setattr(engine.Config, k, v) for k, v in saved.items()])
        engine.Config.WATER_REMINDER_ENABLED = True
        engine.Config.WATER_REMINDER_MINUTES = 1
        engine.Config.NEWS_BRIEFING_ENABLED = False
        engine.Config.EYE_REMINDER_ENABLED = False
        self.busy = False
        self.voice = ClipVoice(FakeClock())
        self.pa = engine.ProactiveAssistant(self.voice, get_last_activity=lambda: 0, is_busy=lambda: self.busy)
        self.pa._last_water_reminder -= 120

    def test_reminder_is_spoken_without_a_notification_banner(self):
        self.pa._check()
        self.assertEqual(len(self.voice.said), 1)
        self.assertIn("water", self.voice.said[0].lower())
        self.assertFalse(any("display notification" in " ".join(map(str, a)) for a in self.runs))

    def test_reminder_waits_while_you_talk_to_aven(self):
        self.busy = True
        self.pa._check()
        self.assertEqual(self.voice.said, [])
        self.busy = False
        self.pa._check()                     # still due: said as soon as the conversation is over
        self.assertEqual(len(self.voice.said), 1)

    def test_eye_rest_count_counts_as_busy(self):
        self.pa.eye_rest._active.set()
        self.assertTrue(self.pa.busy())
        self.pa._check()
        self.assertEqual(self.voice.said, [])

    def test_reminder_lines_get_clips(self):
        lines = engine.ProactiveAssistant.phrases()
        self.assertIn(engine.ProactiveAssistant._WATER_MSGS[0], lines)
        self.assertIn(eye_rest.INTRO, lines)

    def test_briefing_puts_the_day_before_the_news(self):
        with mock.patch.object(engine.SystemControl, "get_news_briefing", return_value="Headlines."), \
             mock.patch.object(engine.google_briefing, "spoken_summary", return_value="Here's your day, Boss."):
            self.assertEqual(self.pa.daily_briefing(), "Here's your day, Boss. Headlines.")
        with mock.patch.object(engine.SystemControl, "get_news_briefing", return_value="Headlines."), \
             mock.patch.object(engine.google_briefing, "spoken_summary", return_value=""):
            self.assertEqual(self.pa.daily_briefing(), "Headlines.")


class PhraseCacheTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.online_up = True
        self.made = []

        def online(text, stem):
            if not self.online_up:
                raise RuntimeError("offline")
            Path(stem + ".mp3").write_bytes(b"mp3")
            self.made.append(("online", text))
            return stem + ".mp3"

        def mac(text, stem):
            Path(stem + ".aiff").write_bytes(b"aiff")
            self.made.append(("mac", text))
            return stem + ".aiff"
        self.cache = PhraseCache(self.folder, lambda: [("edge:v", online), ("say:v", mac)])

    def test_renders_once_and_reuses(self):
        self.assertIsNone(self.cache.get("Yes, Boss?"))
        path = self.cache.render("Yes, Boss?")
        self.assertTrue(path.endswith(".mp3"))
        self.assertEqual(self.cache.render("Yes, Boss?"), path)
        self.assertEqual(self.cache.get("Yes, Boss?"), path)
        self.assertEqual(len(self.made), 1)

    def test_offline_falls_back_to_the_macs_voice_then_upgrades(self):
        self.online_up = False
        self.assertTrue(self.cache.render("Go ahead.").endswith(".aiff"))
        self.online_up = True
        self.assertTrue(self.cache.render("Go ahead.").endswith(".mp3"))
        self.assertTrue(self.cache.get("Go ahead.").endswith(".mp3"))

    def test_warm_renders_in_the_background(self):
        self.cache.warm(["1", "2", "2", ""]).join(5)
        self.assertEqual(sorted(t for _, t in self.made), ["1", "2"])


class PlayPhraseTests(unittest.TestCase):
    def voice(self, clip):
        v = engine.VoiceEngine.__new__(engine.VoiceEngine)
        v.is_speaking = threading.Event()
        v._last_spoken = {"text": "", "time": 0.0, "end": 0.0}
        v._mute_until = 0.0
        v.phrases = types.SimpleNamespace(get=lambda text: clip)
        v._ref, v._envelopes = None, {}
        v._start_reference = lambda path: None
        v.spoken = []
        v.speak_sync = lambda text: v.spoken.append(("sync", text)) or True
        v.speak = lambda text, force=False: v.spoken.append(("async", text)) or True
        return v

    def test_clip_gates_the_mic_while_it_plays(self):
        v = self.voice("/tmp/clip.mp3")
        seen = []
        v._play = lambda args, timeout=None: seen.append((args, v.is_speaking.is_set()))
        self.assertTrue(v.play_phrase("Yes, Boss?"))
        self.assertEqual(seen, [(["afplay", "/tmp/clip.mp3"], True)])
        self.assertFalse(v.is_speaking.is_set())
        self.assertGreater(v._mute_until, 0)

    def test_ungated_clip_leaves_the_mic_open(self):
        v = self.voice("/tmp/7.mp3")
        seen = []
        v._play = lambda args, timeout=None: seen.append(v.is_speaking.is_set())
        v.play_phrase("7", gate_mic=False)
        self.assertEqual(seen, [False])
        self.assertEqual(v._mute_until, 0.0)

    def test_no_clip_yet_falls_back_to_normal_speech(self):
        v = self.voice(None)
        v.play_phrase("Go ahead.")
        v.play_phrase("Go ahead.", wait=False)
        self.assertEqual(v.spoken, [("sync", "Go ahead."), ("async", "Go ahead.")])


class WakeAckTests(unittest.TestCase):
    def jarvis(self, has_clip):
        j = engine.Jarvis.__new__(engine.Jarvis)
        played, chimes = [], []
        j.voice = types.SimpleNamespace(
            phrases=types.SimpleNamespace(get=lambda text: "/tmp/x.mp3" if has_clip else None),
            play_phrase=lambda text, wait=True, gate_mic=True: played.append((text, wait)),
            chime=lambda: chimes.append(1))
        return j, played, chimes

    def test_says_a_short_reply_from_a_ready_clip(self):
        j, played, chimes = self.jarvis(True)
        j._acknowledge_wake()
        self.assertEqual(len(played), 1)
        self.assertIn(played[0][0], engine.Jarvis.WAKE_ACKS)
        self.assertFalse(played[0][1])        # never blocks the main loop
        self.assertEqual(chimes, [])

    def test_chimes_until_the_clips_are_ready(self):
        j, played, chimes = self.jarvis(False)
        j._acknowledge_wake()
        self.assertEqual((played, chimes), ([], [1]))


class SegmenterTests(unittest.TestCase):
    def test_quick_mode_ends_pieces_sooner(self):
        normal = engine.UtteranceSegmenter(None)
        quick = engine.UtteranceSegmenter(None, **engine.UtteranceSegmenter.QUICK)
        self.assertLess(quick.end_silence_n, normal.end_silence_n)
        self.assertLess(quick.max_frames, normal.max_frames)


if __name__ == "__main__":
    unittest.main()


class InterruptTests(unittest.TestCase):
    """"Stop" / "quit" said while Aven is talking."""

    def jarvis(self):
        j = engine.Jarvis.__new__(engine.Jarvis)
        j._mic_on = True
        j.events = []
        j.voice = types.SimpleNamespace(stop_all_audio=lambda: j.events.append("silence"))
        processor = engine.CommandProcessor.__new__(engine.CommandProcessor)
        processor._stop_everything = lambda: j.events.append("stop")
        processor._handle_quit = lambda: j.events.append("quit")
        j.processor = processor
        return j

    def test_stop_cuts_speech_short(self):
        for said in ("stop", "Stop.", "aven stop", "hey aven stop", "stop talking", "never mind", "be quiet"):
            j = self.jarvis()
            j._on_interrupt(said)
            self.assertEqual(j.events, ["stop"], said)

    def test_quit_quits_at_once(self):
        for said in ("quit", "Quit Aven.", "hey aven quit", "exit"):
            j = self.jarvis()
            j._on_interrupt(said)
            self.assertEqual(j.events, ["silence", "quit"], said)

    def test_its_own_words_and_sentences_do_nothing(self):
        for said in ("stopped", "opening safari boss", "quit vs code"):
            j = self.jarvis()
            j._on_interrupt(said)
            self.assertEqual(j.events, [], said)
        j = self.jarvis()                    # the echo of Aven's own "say stop to cancel it"
        j._on_interrupt("say stop to cancel it", "I'm still working, Boss. Say stop to cancel it.")
        self.assertEqual(j.events, [])

    def test_stop_mixed_into_the_echo_still_counts(self):
        j = self.jarvis()
        j._on_interrupt("today's ai news stop one headline", "Here is today's AI news. One headline is new.")
        self.assertEqual(j.events, ["stop"])

    def test_ignored_while_the_mic_is_off(self):
        j = self.jarvis()
        j._mic_on = False
        j._on_interrupt("stop")
        self.assertEqual(j.events, [])


class StopAllAudioTests(unittest.TestCase):
    def test_every_playing_sound_is_stopped(self):
        v = engine.VoiceEngine.__new__(engine.VoiceEngine)
        v._audio_procs, v._audio_lock, v._tts_gen = set(), threading.Lock(), 0
        stopped = []

        class Proc:
            def __init__(self, name, running=True):
                self.name, self.running = name, running

            def poll(self):
                return None if self.running else 0

            def terminate(self):
                stopped.append(self.name)
        proc = Proc
        v._audio_procs.update({proc("clip"), proc("done", running=False)})
        v._tts_proc = proc("sentence")
        self.assertTrue(v.stop_all_audio())
        self.assertEqual(sorted(stopped), ["clip", "sentence"])
        self.assertEqual(v._tts_gen, 1)                 # a sentence still being synthesised won't start
        self.assertTrue(v.stop_speaking() or True)

    def test_play_is_tracked_while_it_runs(self):
        v = engine.VoiceEngine.__new__(engine.VoiceEngine)
        v._audio_procs, v._audio_lock = set(), threading.Lock()
        seen = []
        class Fake:
            def wait(self, timeout=None):
                seen.append(len(v._audio_procs))
        fake = Fake()
        with mock.patch("subprocess.Popen", lambda *a, **k: fake):
            v._play(["afplay", "x"])
        self.assertEqual(seen, [1])
        self.assertEqual(v._audio_procs, set())


class QuitTests(unittest.TestCase):
    def test_quit_ends_child_processes_too(self):
        from src.ui import bridge
        ran = []
        with mock.patch("subprocess.run", lambda args, **k: ran.append(args)), \
             mock.patch("os._exit", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                bridge.quit_app(None)
        self.assertIn(["pkill", "-TERM", "-P", str(os.getpid())], ran)


class OverVoiceListenerTests(unittest.TestCase):
    """Synthetic audio: steady speaker echo, then a much louder word on top."""

    def frames(self, amplitude, n, seed=0):
        rng = np.random.default_rng(seed)
        return [(rng.standard_normal(512) * amplitude).astype(np.int16).tobytes() for _ in range(n)]

    def test_a_loud_word_over_the_echo_is_cut_out(self):
        lis = engine.OverVoiceListener()
        out = [lis.feed(f) for f in self.frames(800, 60)]
        self.assertFalse(any(out))                       # echo alone: nothing to transcribe
        out = [lis.feed(f) for f in self.frames(4000, 8, 1) + self.frames(800, 40, 2)]
        pieces = [p for p in out if p]
        self.assertEqual(len(pieces), 1)
        self.assertAlmostEqual(len(pieces[0]) / 2 / 16000, 0.9, delta=0.15)

    def test_no_echo_any_speech_counts(self):
        lis = engine.OverVoiceListener()             # headphones: silence, then your voice
        out = [lis.feed(f) for f in self.frames(20, 20) + self.frames(3000, 40, 3)]
        self.assertEqual(sum(1 for p in out if p), 1)


class AccentTests(unittest.TestCase):
    def test_brave_as_whisper_hears_it_with_a_bengali_accent(self):
        fix = engine.VoiceEngine._fix_common_errors
        for heard in ("Open pre-border.", "hey aven open pre browser", "Open pre-project", "open free browser"):
            self.assertTrue(fix(heard.lower()).endswith("open brave browser"), heard)
        self.assertEqual(fix("open brabe"), "open brave")
        for normal in ("pre order my food", "free time", "open grave robber game"):
            self.assertNotIn("brave", fix(normal), normal)


class CallAutoMuteTests(unittest.TestCase):
    def test_no_screen_capture_without_permission(self):
        from src.agents.discord_comms_agent import DiscordAndCallAgent as agent
        with mock.patch.object(agent, "_screen_capture_allowed", return_value=False), \
             mock.patch.object(agent, "set_google_meet_mute", return_value=(False, "")), \
             mock.patch.object(agent, "_get_discord_voice_and_mute_state") as discord, \
             mock.patch.object(agent, "_get_window_id_and_bounds") as windows:
            self.assertEqual(agent.auto_mute_all_active_calls(), [])
        discord.assert_not_called()
        windows.assert_not_called()


class AppleSpeechEngineTests(unittest.TestCase):
    def voice(self):
        v = engine.VoiceEngine.__new__(engine.VoiceEngine)
        v._google_retry_after = 1e18
        v.last_level = 0
        v.ensure_whisper = lambda: (_ for _ in ()).throw(AssertionError("Whisper should not run"))
        return v

    def setUp(self):
        saved = engine.Config.STT_APPLE
        self.addCleanup(lambda: setattr(engine.Config, "STT_APPLE", saved))
        engine.Config.STT_APPLE = True

    def test_apple_speech_is_used_first(self):
        fake = types.SimpleNamespace(get=lambda: types.SimpleNamespace(transcribe=lambda audio, rate: "Open pre-border."))
        with mock.patch.object(engine, "apple_speech", fake):
            self.assertEqual(self.voice().transcribe(b"\0\0" * 16000), "open brave browser")

    def test_falls_back_to_whisper_when_apple_cant_answer(self):
        fake = types.SimpleNamespace(get=lambda: types.SimpleNamespace(transcribe=lambda audio, rate: ""))
        v = self.voice()
        seg = types.SimpleNamespace(text=" open safari", no_speech_prob=0.0, avg_logprob=-0.2, compression_ratio=1.0)
        v._whisper_name = "base.en"
        v.ensure_whisper = lambda: types.SimpleNamespace(transcribe=lambda *a, **k: ([seg], None))
        with mock.patch.object(engine, "apple_speech", fake):
            self.assertEqual(v.transcribe(b"\0\0" * 16000), "open safari")

    def test_setting_switches_the_engine(self):
        from src.ui import bridge
        bridge.apply_settings({"stt_engine": "apple"})
        self.assertTrue(engine.Config.STT_APPLE)
        bridge.apply_settings({"stt_engine": "whisper"})
        self.assertFalse(engine.Config.STT_APPLE)

    def test_module_degrades_without_permission(self):
        from src.macos import apple_speech
        a = apple_speech.AppleSpeech()
        with mock.patch.object(a, "status", return_value="denied"):
            self.assertEqual(a.transcribe(b"\0\0" * 1600), "")


class EchoReferenceTests(unittest.TestCase):
    """With the sound Aven is playing as a reference, its own echo never counts as you."""

    def test_echo_that_follows_the_reference_is_ignored_but_your_voice_is_not(self):
        rng = np.random.default_rng(5)
        lis = engine.OverVoiceListener()
        ref = np.abs(np.sin(np.arange(200) / 4)) * 6000 + 200      # Aven's speech rising and falling
        bursts = []
        for i, r in enumerate(ref):
            mic = rng.standard_normal(512) * r * 0.3                  # its echo through the room
            if 150 <= i < 165:
                mic += rng.standard_normal(512) * 5000                # you: "stop"
            lis.feed(mic.astype(np.int16).tobytes(), float(r))
            if lis.burst_started:
                bursts.append(i)
        self.assertEqual(len(bursts), 1)
        self.assertTrue(150 <= bursts[0] <= 154)                      # within ~130 ms of you starting


class SpeechPipelineTests(unittest.TestCase):
    """A reply is spoken piece by piece: never frozen, never cut short, never too long for the online voice."""

    def voice(self, render=None, online=True):
        v = engine.VoiceEngine.__new__(engine.VoiceEngine)
        v.is_speaking = threading.Event()
        v._last_spoken = {"text": "", "time": 0.0, "end": 0.0}
        v._mute_until, v._tts_gen, v._tts_proc, v._ref = 0.0, 0, None, None
        v._tts_lock, v._audio_lock, v._audio_procs = threading.Lock(), threading.Lock(), set()
        v.phrases = None
        v._start_reference = lambda path: None
        v._use_online_voice = lambda: online
        v.events = []

        def default_render(piece):
            v.events.append(("render", piece))
            return f"/nonexistent/{len(v.events)}.mp3"
        v._render = render or default_render

        def play(cmd, timeout=None, gen=None):
            v.events.append(("play", cmd[0], v.is_speaking.is_set()))
        v._play = play
        return v

    LONG = ("Here is today's AI news. Five headlines are new model launches, and they come first. "
            "Mistral releases an open model that transcribes Darija in real time, from a news site. "
            "OpenAI launches a new model to keep pace with its rivals, with native video and audio. "
            "That's all for today, Boss.")

    def test_chunks_keep_every_word_in_short_pieces(self):
        pieces = engine.VoiceEngine._chunks(self.LONG)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all(len(p) <= engine.VoiceEngine.TTS_CHUNK_CHARS for p in pieces))
        self.assertLessEqual(len(pieces[0]), engine.VoiceEngine.TTS_CHUNK_CHARS // 2)   # starts talking quickly
        self.assertEqual(" ".join(pieces), self.LONG)
        self.assertEqual(engine.VoiceEngine._chunks("Opening Safari, Boss."), ["Opening Safari, Boss."])
        self.assertEqual(engine.VoiceEngine._chunks("It is 2.5 degrees. Cold."), ["It is 2.5 degrees. Cold."])
        one_run_on = "word " * 120
        pieces = engine.VoiceEngine._chunks(one_run_on)
        self.assertTrue(all(len(p) <= engine.VoiceEngine.TTS_CHUNK_CHARS for p in pieces))
        self.assertEqual(" ".join(pieces).split(), one_run_on.split())

    def test_long_reply_plays_every_piece_and_renders_the_next_one_ahead(self):
        v = self.voice()
        self.assertTrue(v.speak_sync(self.LONG))
        pieces = engine.VoiceEngine._chunks(self.LONG)
        renders = [e for e in v.events if e[0] == "render"]
        plays = [e for e in v.events if e[0] == "play"]
        self.assertEqual([r[1] for r in renders], pieces)
        self.assertEqual(len(plays), len(pieces))
        self.assertTrue(all(p == ("play", "afplay", True) for p in plays))     # the mic is gated while it plays
        self.assertFalse(v.is_speaking.is_set())
        self.assertGreater(v._mute_until, 0)

    def test_the_next_piece_renders_while_this_one_plays(self):
        second_rendered = threading.Event()
        overlapped = []
        v = self.voice(render=lambda piece: (piece != pieces[0] and second_rendered.set()) or "/nonexistent/p.mp3")
        pieces = engine.VoiceEngine._chunks(self.LONG)
        v._play = lambda cmd, timeout=None, gen=None: overlapped.append(second_rendered.wait(2)) if not overlapped else None
        v.speak_sync(self.LONG)
        self.assertEqual(overlapped, [True])

    def test_online_voice_failing_mid_reply_says_the_rest_with_the_macs_voice(self):
        said = []
        v = self.voice()
        pieces = engine.VoiceEngine._chunks(self.LONG)
        v._render = lambda piece: None if piece == pieces[1] else "/nonexistent/a.mp3"
        v._play = lambda cmd, timeout=None, gen=None: said.append(cmd)
        v.speak_sync(self.LONG)
        self.assertEqual(said[0], ["afplay", "/nonexistent/a.mp3"])
        self.assertEqual(said[1][0], "say")
        self.assertEqual(said[1][-1], " ".join(pieces[1:]))
        self.assertEqual(len(said), 2)

    def test_offline_says_the_whole_reply_with_the_macs_voice(self):
        v = self.voice(online=False)
        said = []
        v._play = lambda cmd, timeout=None, gen=None: said.append(cmd)
        v.speak_sync(self.LONG)
        self.assertEqual(len(said), 1)
        self.assertEqual((said[0][0], said[0][-1]), ("say", self.LONG))

    def test_stop_mid_reply_ends_it(self):
        v = self.voice()
        plays = []

        def play(cmd, timeout=None, gen=None):
            plays.append(cmd)
            v.stop_all_audio()                    # "stop" said during the first piece
        v._play = play
        v.speak_sync(self.LONG)
        self.assertEqual(len(plays), 1)
        self.assertFalse(v.is_speaking.is_set())

    def test_stop_while_a_piece_renders_ends_it_at_once(self):
        release = threading.Event()

        def slow_render(piece):
            release.wait(5)
            return "/nonexistent/late.mp3"
        v = self.voice(render=slow_render)
        done = threading.Event()
        threading.Thread(target=lambda: (v.speak_sync("Hello there."), done.set()), daemon=True).start()
        threading.Event().wait(0.1)
        v.stop_all_audio()
        self.assertTrue(done.wait(1.0))           # didn't wait for the online voice
        release.set()
        self.assertEqual([e for e in v.events if e[0] == "play"], [])

    def test_a_newer_reply_replaces_the_one_waiting_its_turn(self):
        v = self.voice()
        old_gen = v._begin_speech()
        v._begin_speech()
        self.assertFalse(v._speak_turn("old reply", old_gen))
        self.assertEqual(v.events, [])

    def test_a_sound_started_after_stop_is_ended(self):
        v = engine.VoiceEngine.__new__(engine.VoiceEngine)
        v._audio_procs, v._audio_lock, v._tts_gen, v._tts_proc = set(), threading.Lock(), 2, None
        ended = []

        class Fake:
            def wait(self, timeout=None):
                pass

            def terminate(self):
                ended.append(True)
        fake = Fake()
        with mock.patch("subprocess.Popen", lambda *a, **k: fake):
            v._play(["afplay", "x"], gen=1)
        self.assertEqual(ended, [True])
        self.assertIs(v._tts_proc, fake)

    def test_hearing_something_over_the_voice_never_freezes_it(self):
        self.assertFalse(hasattr(engine.VoiceEngine, "pause_audio"))
