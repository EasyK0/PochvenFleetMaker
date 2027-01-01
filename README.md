# PochvenFleetMaker

[![CI](https://github.com/EasyK0/PochvenFleetMaker/actions/workflows/ci.yml/badge.svg)](https://github.com/EasyK0/PochvenFleetMaker/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/EasyK0/PochvenFleetMaker)](https://github.com/EasyK0/PochvenFleetMaker/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

EVE Online is an online game in which players fly spaceships together in groups called **fleets**. Some people take part with many characters at once, each in its own game window. Moving those characters in and out of the fleet by hand, in the game's own fleet window, is slow.

PochvenFleetMaker is a Windows desktop app that does it with one button or one key: drop eight of twenty characters out of the fleet before a payout, then bring them back. It runs on your PC and talks to the game's official web API ([ESI](https://developers.eveonline.com/docs/services/esi/overview/)) after an OAuth 2.0 login with PKCE.

![Fleet view: eight pilots are selected to be kicked from the fleet](docs/fleet.png)

*The demo fleet. All pilots are made up.*

- **Official API only.** It uses the API (ESI) and login (SSO) of CCP, the maker of the game. It never touches the game client and sends no keys or clicks to it. It only reads the window titles, to see which characters are running.
- **Local only.** Logins and history stay in a file on your PC (`%APPDATA%\PochvenFleetMaker\data.json`). The app talks only to CCP's own servers: login, ESI and character portraits.
- **Standard library only.** Python 3.11+ and nothing to `pip install`.
- **English, Russian and Chinese.**

Game words used below: a *pilot* is a character, a *client* is one running copy of the game, and the *boss* is the one character who can change the fleet through the API. A fleet is divided into *wings*, and wings into *squads*. Pochven is a region of the game world.

## What it does

| | |
|---|---|
| **Boss detection** | Log in each character that can lead a fleet. Press Refresh and the app finds which of them is the fleet boss right now |
| **Kick** | Tick pilots in the fleet list and kick them, or kick a saved group |
| **Invite** | Running game clients that are not in the fleet are suggested. Invite all, the selected ones, the last kicked, or anyone by name |
| **Watch list helper** | The boss becomes wing or squad commander and invited pilots land next to them, so one right click in game adds them all to the watch list, the game's small window for keeping an eye on chosen pilots |
| **Groups** | Saved sets of pilots, for example "Out 8", to kick and invite back together |
| **Folders** | In the layout designer the pilot list is sorted into folders you name: your packs, friends, anyone added by name. Open and close them, drag pilots between them, drop a whole folder into a squad |
| **Layouts** | Design who sits in which wing and squad by dragging pilots into seats, or save the fleet you arranged in game. In a new fleet one button invites and arranges everyone. The designer keeps the game limits: 256 pilots, 25 wings, 25 squads per wing |
| **History** | Every pilot who has been in a fleet you led, with an invite button |
| **Hotkeys** | Global hotkeys that work while the game is focused: kick the group (Ctrl+Alt+F8), invite back (Ctrl+Alt+F9), invite all (Ctrl+Alt+F10), arrange the layout (Ctrl+Alt+F11). You can change them in Settings |

![Layout designer: pilots are dragged into the wings and squads of a planned fleet](docs/layout.png)

## Limits set by the game

- Every invited pilot still has to press **Accept** in game. ESI has no way to accept an invite, and clicking it with a script would break the EULA.
- The app cannot form a fleet. Form it in game, then press Refresh.
- Only the **fleet boss** can invite and kick through ESI.
- A pilot with a **CSPA charge** set (an in-game fee for contact from strangers) cannot be invited through ESI. Set it to 0 on your alts.
- There is no API for the watch list. The app only places pilots so that adding them takes one click.

## Technologies

- Python 3.11+ with the standard library only: `http.server`, `urllib`, and `ctypes` for the Windows API
- HTML, CSS and JavaScript without a framework or a build step
- PyInstaller and Inno Setup for the installer, GitHub Actions for tests and releases
- pytest and Ruff

## How it works

The app is one Python process. A small web server on `127.0.0.1` serves the interface, which opens in its own Edge or Chrome window, or in the default browser if neither is installed ([`__main__.py`](fleetmaker/__main__.py)). The fleet logic ([`core.py`](fleetmaker/core.py)) gets the API client, the storage and the list of running game clients from outside, so the tests and `--demo` run the same logic on a made-up fleet ([`demo.py`](fleetmaker/demo.py)).

- **Login** ([`esi.py`](fleetmaker/esi.py)): OAuth 2.0 Authorization Code with **PKCE** and a random `state`; no client secret. Only the two fleet scopes are requested.
- **Saved logins** ([`store.py`](fleetmaker/store.py)): refresh tokens are encrypted with Windows **DPAPI**, so they cannot be read on another PC or Windows account. The rest of the data file is plain text: character names, groups, folders, layouts, history and settings.
- **Local server** ([`server.py`](fleetmaker/server.py)): it listens on `127.0.0.1` only, checks the `Host` header of every request and requires a custom header on every `POST`, so other websites cannot send it commands. The login callback is accepted only with the `state` of a login that the app started.
- **Polling** ([`core.py`](fleetmaker/core.py), [`esi.py`](fleetmaker/esi.py)): the member list is read every 5 seconds while the window is visible or an invite is waiting, otherwise every 30 seconds, and less often if the rate limit sent by the API requires it. With an `ETag` an unchanged list is not downloaded again. The next read waits a minute when the API asks to slow down, and 15 seconds when it does not answer.
- **Layouts** (`apply_layout` in [`core.py`](fleetmaker/core.py)): the game refuses to move a pilot to a commander seat that is still taken. Plain members therefore move first, and when two commanders change places, one of them waits as a plain member until the other has moved.
- **Hotkeys** ([`hotkeys.py`](fleetmaker/hotkeys.py)): a separate thread registers them with `RegisterHotKey` and waits for Windows messages. Each press runs its action in a new thread, so a slow API call does not stop that loop. Mouse buttons cannot be registered this way, so a mouse hook is installed, but only while a hotkey uses a mouse button. It passes every click on unchanged.
- **Releases** ([`release.yml`](.github/workflows/release.yml)): a new `## [x.y.z]` entry in `CHANGELOG.md` pushed to `main` starts the release workflow. It builds the exe with PyInstaller and the installer with Inno Setup ([`packaging/`](packaging)), installs it on a clean Windows runner, checks that the installed app starts and shows the demo fleet, and publishes the release with checksums.

## Installation

Requires Windows 10/11.

Download `PochvenFleetMakerSetup-x.y.z.exe` from the [latest release](https://github.com/EasyK0/PochvenFleetMaker/releases/latest) and run it. It installs for your user only and asks for no administrator rights. Prefer no installer? Take the portable zip, unpack it anywhere and run `PochvenFleetMaker.exe`.

The exe is not code-signed, so Windows SmartScreen may show "Windows protected your PC" on the first run: press **More info**, then **Run anyway**. `SHA256SUMS.txt` in the release lists the checksums of both files.

To run from source instead you need [Python 3.11+](https://www.python.org/downloads/): run `start.bat` (or `start-with-console.bat` to see error output).

### Try it without an EVE account

```
git clone https://github.com/EasyK0/PochvenFleetMaker.git
cd PochvenFleetMaker
python -m fleetmaker --demo
```

This shows a made-up fleet, without a login and without changing any real fleet. Nothing you do in it is saved, but it does register the hotkeys while it runs. Quit the real app first, because both use port 8766. To stop the demo, press **Quit PochvenFleetMaker** in Settings. The installed app has the same demo: `PochvenFleetMaker.exe --demo`.

## Usage

1. The first start shows a short guide: pick a language and log in each character that leads your fleets.
2. Form a fleet in game and press **Refresh**.
3. Click the pilots you often kick together, press **Save as group**, and choose **Use for hotkeys** on that group in the Groups tab. Now Ctrl+Alt+F8 kicks them and Ctrl+Alt+F9 invites them back.
4. You can close the window while you play: the hotkeys keep working as long as a game client is running. Start the app again to see the window.

The Client ID of the PochvenFleetMaker application is built in. To use your own instead, create an application at [developers.eveonline.com](https://developers.eveonline.com/applications) with the scopes `esi-fleets.read_fleet.v1` and `esi-fleets.write_fleet.v1` and the callback URL `http://localhost:8766/callback`, then paste its Client ID in Settings. No secret is needed.

## Development

```
pip install -e .[dev]
pytest
ruff check .
```

The tests use the made-up fleet and need no EVE account.

## License

[MIT](LICENSE). EVE Online and the EVE logo are trademarks of CCP hf. This project is not affiliated with or endorsed by CCP.
