# PochvenFleetMaker

[![CI](https://github.com/EasyK0/PochvenFleetMaker/actions/workflows/ci.yml/badge.svg)](https://github.com/EasyK0/PochvenFleetMaker/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/EasyK0/PochvenFleetMaker)](https://github.com/EasyK0/PochvenFleetMaker/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

PochvenFleetMaker is a Windows desktop app for EVE Online, an online game in which players fly spaceships together in groups called fleets. Some people play many characters at once, each in its own game window. Moving those characters in and out of the fleet by hand, in the game's own fleet window, is slow. Pochven, in the name of the app, is a region of the game world.

With this app it takes one button or one key: drop eight of twenty characters out of the fleet before a payout, then bring them back. The app runs on your PC and uses the game's official web API ([ESI](https://developers.eveonline.com/docs/services/esi/overview/)).

![Fleet view: eight pilots are selected to be kicked from the fleet](docs/fleet.png)

*The demo fleet. All pilots are made up.*

## What it does

A pilot is a character, a client is one running copy of the game, and the boss is the one character who can change the fleet through the API. A fleet is divided into wings, and wings into squads.

You log in the characters that lead your fleets, and the app finds which of them is the boss right now. Then you can:

- kick the pilots you tick, or a saved group of pilots
- invite running clients that are not in the fleet yet, the pilots kicked last, or anyone by name
- plan who sits in which wing and squad, by dragging pilots into seats or by saving a fleet you arranged in game; in a new fleet one button invites and arranges everyone
- sort pilots into folders and look up everyone who has been in a fleet you led
- use global hotkeys while the game has the focus: kick the group (Ctrl+Alt+F8), invite back (Ctrl+Alt+F9), invite all (Ctrl+Alt+F10), arrange the layout (Ctrl+Alt+F11); they can be changed in Settings

When the app invites pilots, it can make the boss a wing or squad commander and place the pilots next to them. One right click in game then adds them all to the watch list, the game's small window for keeping an eye on chosen pilots.

The interface is in English, Russian and Chinese.

![Layout designer: pilots are dragged into the wings and squads of a planned fleet](docs/layout.png)

## Limits set by the game

- Every invited pilot still has to press **Accept** in game. ESI has no way to accept an invite, and clicking it with a script would break the EULA.
- The app cannot form a fleet, and only the fleet boss can invite and kick through ESI.
- A pilot with a CSPA charge set (an in-game fee for contact from strangers) cannot be invited through ESI. Set it to 0 on your alts, your other characters.
- There is no API for the watch list. The app only places the pilots so that adding them takes one click.

## Installation

You need Windows 10 or 11. Download `PochvenFleetMakerSetup-x.y.z.exe` from the [latest release](https://github.com/EasyK0/PochvenFleetMaker/releases/latest) and run it. It installs for your user only and asks for no administrator rights. There is also a portable zip: unpack it anywhere and run `PochvenFleetMaker.exe`.

The exe is not code-signed, so Windows SmartScreen may show "Windows protected your PC" on the first run: press **More info**, then **Run anyway**. `SHA256SUMS.txt` in the release lists the checksums of both files.

To run from source you need [Python 3.11+](https://www.python.org/downloads/) and no other packages. Start `start.bat`, or `start-with-console.bat` to see error output.

### Try it without an EVE account

```
git clone https://github.com/EasyK0/PochvenFleetMaker.git
cd PochvenFleetMaker
python -m fleetmaker --demo
```

`start-demo.bat` does the same without a console window, and the installed app has the demo too: `PochvenFleetMaker.exe --demo`.

The demo shows a made-up fleet, needs no login and changes no real fleet. Nothing you do in it is saved, but it does register the hotkeys while it runs. Quit the real app first, because both use port 8766. To stop the demo, press **Quit PochvenFleetMaker** in Settings.

## Usage

1. The first start shows a short guide: pick a language and log in each character that leads your fleets.
2. Form a fleet in game and press **Refresh**.
3. Click the pilots you often kick together, press **Save as group**, and choose **Use for hotkeys** on that group in the Groups tab. Now Ctrl+Alt+F8 kicks them and Ctrl+Alt+F9 invites them back.
4. You can close the window while you play: the hotkeys keep working as long as a game client is running. Start the app again to see the window.

The Client ID of the PochvenFleetMaker application is built in. To use your own, create an application at [developers.eveonline.com](https://developers.eveonline.com/applications) with the scopes `esi-fleets.read_fleet.v1` and `esi-fleets.write_fleet.v1` and the callback URL `http://localhost:8766/callback`, then paste its Client ID in Settings.

## Privacy and security

The app sends no keys or clicks to the game client. It only reads the window titles, to see which characters are running. It talks only to the servers of CCP, the maker of the game: login, ESI and character portraits.

Logins and history stay in `%APPDATA%\PochvenFleetMaker\data.json`. The login tokens in it are encrypted with Windows DPAPI, so they cannot be read on another PC or Windows account. The rest is plain text: character names, groups, folders, layouts, history and settings.

The login is OAuth 2.0 with PKCE and a random `state`. It asks only for the two fleet scopes and needs no client secret.

## How it works

The app is one Python process that uses only the standard library. A small web server serves the interface, plain HTML, CSS and JavaScript, which opens in its own Edge or Chrome window, or in the default browser if neither is installed.

- [`core.py`](fleetmaker/core.py) holds the fleet logic. It gets the API client, the storage and the list of running clients from outside, so the tests and the demo run the same logic on the made-up fleet in [`demo.py`](fleetmaker/demo.py).
- [`server.py`](fleetmaker/server.py) listens on `127.0.0.1` only, checks the `Host` header and requires a custom header on every `POST`, so other websites cannot send it commands.
- [`esi.py`](fleetmaker/esi.py) does the login and the API calls. The member list is read every 5 seconds while the window is visible or an invite is waiting, otherwise every 30 seconds, and less often when the API's rate limit requires it.
- [`hotkeys.py`](fleetmaker/hotkeys.py) registers the hotkeys with Windows. Mouse buttons need a mouse hook, which is installed only while a hotkey uses one and passes every click on unchanged.

A new version section in `CHANGELOG.md` on `main` starts the [release workflow](.github/workflows/release.yml). It builds the exe with PyInstaller and the installer with Inno Setup, installs it on a clean Windows runner, checks that the installed app shows the demo fleet, and publishes the release.

## Development

```
pip install -e .[dev]
pytest
ruff check .
```

The tests use the made-up fleet and need no EVE account. Run them on Windows, as CI does: on other systems one of them fails.

## License

[MIT](LICENSE). EVE Online and the EVE logo are trademarks of CCP hf. This project is not affiliated with or endorsed by CCP.
