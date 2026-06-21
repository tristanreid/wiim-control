"""Apple Music control via AppleScript (osascript).

Drives the macOS Music app: routes its audio output to the WiiM over AirPlay,
searches the user's library, and plays tracks/playlists. This is the piece the
LinkPlay HTTP API can't do — selecting specific Apple Music content.

User input (search queries, names) is passed as osascript `argv`, never string-
interpolated into the script, so there's no AppleScript-injection surface.
"""
from __future__ import annotations

import os
import subprocess

# AirPlay target name as it appears in Music's AirPlay device list.
AIRPLAY_NAME = os.environ.get("WIIM_AIRPLAY_NAME", "WiiM Amp-XXXX")

US = "\x1f"  # unit separator between fields
RS = "\x1e"  # record separator between rows


def _run(script: str, *args: str, timeout: int = 20) -> str:
    """Run an AppleScript (read from stdin) with positional argv, return stdout."""
    p = subprocess.run(
        ["osascript", "-", *args],
        input=script, capture_output=True, text=True, timeout=timeout,
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "osascript failed")
    return p.stdout


def _rows(raw: str):
    for rec in raw.split(RS):
        rec = rec.strip("\n")
        if rec:
            yield rec.split(US)


# --- AirPlay routing -------------------------------------------------------
_DEVICES = r'''
tell application "Music"
  set out to ""
  repeat with d in AirPlay devices
    set sel to "0"
    if selected of d then set sel to "1"
    set out to out & (name of d) & (ASCII character 31) & sel & (ASCII character 30)
  end repeat
  return out
end tell
'''

_SET_AIRPLAY = r'''
on run argv
  set apn to item 1 of argv
  tell application "Music"
    set current AirPlay devices to {(first AirPlay device whose name is apn)}
  end tell
end run
'''


def devices():
    return [{"name": r[0], "selected": r[1] == "1"} for r in _rows(_run(_DEVICES))]


def set_airplay(name: str = AIRPLAY_NAME):
    _run(_SET_AIRPLAY, name)
    return {"ok": True, "airplay": name}


# --- Search & play ---------------------------------------------------------
_SEARCH = r'''
on run argv
  set q to item 1 of argv
  tell application "Music"
    set res to (search library playlist 1 for q)
    set out to ""
    set n to 0
    repeat with t in res
      if n > 29 then exit repeat
      set out to out & (persistent ID of t) & (ASCII character 31) & (name of t) & (ASCII character 31) & (artist of t) & (ASCII character 31) & (album of t) & (ASCII character 30)
      set n to n + 1
    end repeat
    return out
  end tell
end run
'''

_PLAY_TRACK = r'''
on run argv
  set pid to item 1 of argv
  set apn to item 2 of argv
  tell application "Music"
    -- Only switch AirPlay output if it isn't already the target. Re-asserting
    -- the route on an already-active session interrupts it and the immediate
    -- play gets dropped during the AirPlay handshake.
    if (name of every AirPlay device whose selected is true) is not {apn} then
      set current AirPlay devices to {(first AirPlay device whose name is apn)}
      delay 2
    end if
    set sound volume to 100
    play (first track of library playlist 1 whose persistent ID is pid)
  end tell
end run
'''

_PLAYLISTS = r'''
tell application "Music"
  set out to ""
  repeat with p in user playlists
    if (special kind of p is none) then
      set out to out & (name of p) & (ASCII character 30)
    end if
  end repeat
  return out
end tell
'''

_PLAY_PLAYLIST = r'''
on run argv
  set pname to item 1 of argv
  set apn to item 2 of argv
  tell application "Music"
    if (name of every AirPlay device whose selected is true) is not {apn} then
      set current AirPlay devices to {(first AirPlay device whose name is apn)}
      delay 2
    end if
    set sound volume to 100
    play (first user playlist whose name is pname)
  end tell
end run
'''


def search(query: str):
    raw = _run(_SEARCH, query)
    return [
        {"id": r[0], "name": r[1], "artist": r[2], "album": r[3]}
        for r in _rows(raw) if len(r) >= 4
    ]


def play_track(pid: str, name: str = AIRPLAY_NAME):
    _run(_PLAY_TRACK, pid, name)
    return {"ok": True}


def playlists():
    # de-duplicate names while preserving order
    return list(dict.fromkeys(r[0] for r in _rows(_run(_PLAYLISTS))))


def play_playlist(pname: str, name: str = AIRPLAY_NAME):
    _run(_PLAY_PLAYLIST, pname, name)
    return {"ok": True}


# --- Transport (Music app, distinct from WiiM transport) -------------------
_TRANSPORT = r'''
on run argv
  set act to item 1 of argv
  tell application "Music"
    if act is "playpause" then
      playpause
    else if act is "next" then
      next track
    else if act is "prev" then
      previous track
    else if act is "pause" then
      pause
    end if
  end tell
end run
'''


def transport(action: str):
    if action not in ("playpause", "next", "prev", "pause"):
        raise ValueError("bad action")
    _run(_TRANSPORT, action)
    return {"ok": True}
