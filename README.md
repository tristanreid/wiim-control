# WiiM Control Panel

A small local web app to control a WiiM / LinkPlay streaming amp
(**WiiM-Amp-XXXX.local**) over its LinkPlay HTTP API.

## Run

```sh
cd wiim-control
uv run server.py
```

Then open **http://127.0.0.1:8765** in your browser.

> Open it via the server URL, *not* by double-clicking `index.html` — the page
> needs the server's `/api` proxy to reach the device.

## Configure your device

`WiiM-Amp-XXXX.local` is a placeholder — replace `XXXX` with your amp's actual
mDNS suffix (find it in the WiiM Home app, or via `dns-sd -B _linkplay._tcp`).
Either set it inline:

```sh
WIIM_HOST=WiiM-Amp-XXXX.local PORT=8765 uv run server.py
```

…or, so you don't repeat it, drop a **`mise.local.toml`** (gitignored) in this
directory and mise will load it automatically on `cd`:

```toml
[env]
WIIM_HOST = "WiiM-Amp-XXXX.local"
WIIM_AIRPLAY_NAME = "WiiM Amp-XXXX"
```

## What it does

- **Now playing** — title / artist / album (decoded from the device's hex
  fields), play state, source, and a progress bar. Shows Apple Music track
  info too, since AirPlay metadata flows through to the device.
- **Transport** — previous / play-pause / next / stop. Works for streams **and**
  Apple Music over AirPlay (the WiiM forwards transport commands to the source),
  so it's the single transport for everything.
- **Volume** — slider + mute, reflecting the device's real volume. The single
  volume knob — Music's own volume is pinned to 100 so the WiiM controls level.
- **Stream / file URL** — play internet radio or a direct audio-file URL.
- **Apple Music** — search your library and tap a song (or pick a playlist) to
  play it on the WiiM. A small status line shows where Music's audio is going,
  with a "Send to WiiM" button to re-route if needed. Backed by AppleScript
  (`music.py`), since the LinkPlay API can't select Apple Music content.

Status polls every 2 seconds.

## Apple Music notes

- "Route to WiiM" sets Music's AirPlay output to the WiiM. Playing a track or
  playlist also routes automatically.
- Search covers your **library** (the songs/playlists in the Music app), not
  the entire Apple Music catalog — AppleScript can't search the catalog. To
  play a catalog track on demand, add it to your library first.
- The first time AppleScript controls Music, macOS may show a one-time
  "control Music" permission dialog that you must approve by hand.
- `WIIM_AIRPLAY_NAME` (default `WiiM Amp-XXXX`) overrides the AirPlay target.

## How it works

`server.py` (Python stdlib only) serves `index.html` and proxies
`GET /api?cmd=<CMD>` to `https://<host>/httpapi.asp?command=<CMD>`. The proxy is
needed because the device uses a self-signed TLS cert and sends no CORS headers,
so the browser can't call it directly. Commands are allow-listed to the LinkPlay
API character set, and the server binds to `127.0.0.1` only.

## Toolchain

- `mise.toml` pins Python 3.12 (auto-selected on `cd` via mise).
- `.venv` is a uv-managed virtual environment. No third-party dependencies yet.

## Useful raw API calls

```sh
H=WiiM-Amp-XXXX.local
curl -sk "https://$H/httpapi.asp?command=getStatusEx"          # device info
curl -sk "https://$H/httpapi.asp?command=getPlayerStatus"      # now playing + vol
curl -sk "https://$H/httpapi.asp?command=setPlayerCmd:vol:40"  # set volume
curl -sk "https://$H/httpapi.asp?command=MCUKeyShortClick:3"   # play preset 3
```

## Ideas for next

- Voice control (push-to-talk → speech-to-text → command).
- Spoken status read-back (`getPlayerStatus` → macOS `say`).
- Apple Music content selection via AppleScript + AirPlay routing.
