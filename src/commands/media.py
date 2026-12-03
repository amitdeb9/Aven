"""Music commands for the Music app and Spotify: what's playing, shuffle, repeat, playlists, seeking."""

import re
import subprocess
import urllib.parse
from typing import Optional

from src.commands.registry import NUM, Context, as_quote, command, osa, permission_hint, sh, to_number

CAT = "Music & Media"


def player() -> Optional[str]:
    """The music app to talk to: whichever is running (Spotify wins), else None."""
    from src.commands.system import running_apps
    open_apps = running_apps()
    for app in ("Spotify", "Music"):
        if app in open_apps:
            return app
    return None


def _tell(script: str, timeout: float = 6.0) -> Optional[str]:
    """Run `script` inside the active player; None when nothing is open, "!…" on a permission error."""
    app = player()
    if not app:
        return None
    try:
        ok, out = osa(f'tell application "{app}"\n{script}\nend tell', timeout=timeout)
    except subprocess.TimeoutExpired:
        return "!The music app didn't answer."
    return out if ok else "!" + (permission_hint(out) or "The music app refused that.")


_NOTHING = "No music app is open. Say play, followed by a song, to start one."


def _reply(result: Optional[str], success: str) -> str:
    if result is None:
        return _NOTHING
    return result[1:] if result.startswith("!") else success


@command("media.now_playing", CAT, "Tell what song is playing",
         [r"what(?: song| track| music)? is (?:this|playing|this song|that song|on)(?: right now| now)?",
          r"what (?:song|track|music) is (?:this|that|playing|on)(?: right now| now)?", r"what am i listening to",
          r"(?:who sings|who is singing|who is the artist of) (?:this|that)(?: song)?", r"(?:name|identify) (?:this|that) song",
          r"what is playing(?: right now| now)?", r"current (?:song|track)"],
         ["what's playing", "what song is this"], needs="automation")
def _now_playing(ctx: Context, m: "re.Match") -> str:
    result = _tell('if player state is not playing then return "paused|" & (name of current track) & "|" & (artist of current track)\n'
                   'return "playing|" & (name of current track) & "|" & (artist of current track)')
    if result is None:
        return _NOTHING
    if result.startswith("!"):
        return result[1:]
    state, _, rest = result.partition("|")
    name, _, artist = rest.partition("|")
    if not name:
        return "Nothing is playing right now."
    lead = "This is" if state == "playing" else "Paused on"
    return f"{lead} {name}" + (f" by {artist}." if artist else ".")


@command("media.shuffle", CAT, "Turn shuffle on or off",
         [r"(?:turn |switch )?shuffle (?P<state>on|off)", r"(?:turn|switch) (?P<state>on|off) shuffle",
          r"(?P<state>enable|disable|stop|start) shuffl(?:e|ing)", r"shuffle(?: my| the)? (?:music|songs|playlist|library)"],
         ["shuffle on", "turn off shuffle"], needs="automation")
def _shuffle(ctx: Context, m: "re.Match") -> str:
    state = m.groupdict().get("state") or "on"
    on = state in ("on", "enable", "start")
    app = player()
    prop = "shuffling" if app == "Spotify" else "shuffle enabled"
    return _reply(_tell(f"set {prop} to {'true' if on else 'false'}"), f"Shuffle is {'on' if on else 'off'}.")


@command("media.repeat", CAT, "Turn repeat on or off",
         [r"(?:turn |switch )?repeat (?P<state>on|off)", r"(?:turn|switch) (?P<state>on|off) repeat",
          r"(?P<state>enable|disable|stop|start) repeat(?:ing)?", r"repeat (?:this|the) (?:song|track|playlist|album)",
          r"(?:play|put) (?:this|it|that)(?: song)? on (?:repeat|loop)", r"loop (?:this|the) (?:song|track)"],
         ["repeat this song", "repeat off"], needs="automation")
def _repeat(ctx: Context, m: "re.Match") -> str:
    state = m.groupdict().get("state") or "on"
    on = state in ("on", "enable", "start")
    if player() == "Spotify":
        script = f"set repeating to {'true' if on else 'false'}"
    else:
        script = f"set song repeat to {'one' if on else 'off'}"
    return _reply(_tell(script), f"Repeat is {'on' if on else 'off'}.")


@command("media.restart_song", CAT, "Start the current song again",
         [r"(?:restart|replay|start over)(?: this| the| that)? (?:song|track)", r"play (?:this|that|it)(?: song)? (?:again|from the (?:start|beginning))",
          r"start (?:this|the) (?:song|track) (?:over|again)"],
         ["restart this song", "play it again"], needs="automation")
def _restart_song(ctx: Context, m: "re.Match") -> str:
    return _reply(_tell("set player position to 0\nplay"), "Starting the song again.")


@command("media.seek", CAT, "Skip forward or back within the song",
         [rf"(?:skip|jump|go|seek|fast forward|rewind)(?: (?P<dir>forward|ahead|back|backward|backwards))?(?: by)? (?P<n>{NUM}(?: {NUM})?) (?P<unit>seconds?|secs?|minutes?|mins?)(?: (?P<dir2>forward|ahead|back|backward|backwards))?"],
         ["skip forward 30 seconds", "rewind 10 seconds"], needs="automation")
def _seek(ctx: Context, m: "re.Match") -> str:
    amount = to_number(m.group("n")) * (60 if m.group("unit").startswith("m") else 1)
    direction = m.group("dir") or m.group("dir2") or ""
    back = direction.startswith("back") or m.group(0).startswith("rewind")
    delta = -amount if back else amount
    return _reply(_tell(f"set player position to ((player position) + ({delta}))"),
                  f"Skipped {'back' if back else 'ahead'} {int(amount)} seconds.")


@command("media.music_volume", CAT, "Set the music app's own volume",
         [rf"(?:set|change|turn)(?: the)? (?:music|spotify|song) volume (?:to|at) (?P<n>{NUM}(?: {NUM})?)(?: percent)?"],
         ["set music volume to 40"], needs="automation")
def _music_volume(ctx: Context, m: "re.Match") -> str:
    level = max(0, min(100, int(to_number(m.group("n")))))
    return _reply(_tell(f"set sound volume to {level}"), f"Music volume set to {level} percent.")


@command("media.play_playlist", CAT, "Play a playlist by name",
         [r"play(?: my| the)? playlist(?: called| named)? (?P<name>.+)", r"play(?: my| the)? (?P<name>.+?) playlist"],
         ["play my workout playlist"], needs="automation")
def _play_playlist(ctx: Context, m: "re.Match") -> str:
    name = m.group("name").strip()
    from src.commands.system import running_apps
    if "Spotify" in running_apps():
        sh(["open", "spotify:search:" + urllib.parse.quote(name + " playlist")])
        return f"I searched Spotify for the playlist {name}. Pick it to play."
    script = (f'tell application "Music"\nset matches to (every playlist whose name contains "{as_quote(name)}")\n'
              'if (count of matches) is 0 then return "missing"\nplay item 1 of matches\nreturn name of item 1 of matches\nend tell')
    try:
        ok, out = osa(script, timeout=15)
    except subprocess.TimeoutExpired:
        return "The Music app didn't answer."
    if not ok:
        return permission_hint(out) or "I couldn't play that playlist."
    return f"I couldn't find a playlist called {name}." if out == "missing" else f"Playing the playlist {out}."


@command("media.stop", CAT, "Stop the music completely",
         [r"stop (?:the |my )?(?:music|song|playback|spotify|track)", r"stop playing(?: music)?"],
         ["stop the music"], needs="automation")
def _stop(ctx: Context, m: "re.Match") -> str:
    return _reply(_tell("pause"), "Music stopped.")
