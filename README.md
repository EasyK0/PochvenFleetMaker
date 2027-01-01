# PochvenFleetMaker

Invite and kick your EVE Online fleet members from a small desktop app instead of the in-game fleet window. Made for people who fly many characters: drop eight of twenty out of the fleet before a payout, then bring them back with one key.

![Fleet view: eight pilots are selected to be kicked from the fleet](docs/fleet.png)

*The demo fleet. All pilots are made up.*

- **Official API only.** It uses CCP's ESI and SSO. It never touches the game client and sends no keys or clicks to it. It only reads the window titles, to see which characters are running.
- **Local only.** Logins and history stay in a file on your PC (`%APPDATA%\PochvenFleetMaker\data.json`). The app talks only to CCP's own servers: login, ESI and character portraits.
- **Standard library only.** Python 3.11+ and nothing to `pip install`.
- **English, Russian and Chinese.**

## What it does

| | |
|---|---|
| **Boss detection** | Log in each character that can lead a fleet. Press Refresh and the app finds which of them is the fleet boss right now |
| **Kick** | Tick pilots in the fleet list and kick them, or kick a saved group |
| **Invite** | Running game clients that are not in the fleet are suggested. Invite all, the selected ones, the last kicked, or anyone by name |
| **Watch list helper** | The boss becomes wing or squad commander and invited pilots land next to them, so one right click in game adds them all to the watch list |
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
- A pilot with a **CSPA charge** set cannot be invited through ESI. Set it to 0 on your alts.
- There is no API for the watch list. The app only places pilots so that adding them takes one click.

## Getting started

Requires Windows 10/11.

1. Download `PochvenFleetMakerSetup-x.y.z.exe` from the [latest release](https://github.com/EasyK0/PochvenFleetMaker/releases/latest) and run it. It installs for your user only and asks for no administrator rights. Prefer no installer? Take the portable zip, unpack it anywhere and run `PochvenFleetMaker.exe`.
2. The first start shows a short guide: pick a language and log in each character that leads your fleets.
3. Form a fleet in game and press **Refresh**.

The exe is not code-signed, so Windows SmartScreen may show "Windows protected your PC" on the first run: press **More info**, then **Run anyway**. `SHA256SUMS.txt` in the release lists the checksums of both files.

To run from source instead you need [Python 3.11+](https://www.python.org/downloads/): run `start.bat` (or `start-with-console.bat` to see error output).

The Client ID of the PochvenFleetMaker application is built in. To use your own instead, create an application at [developers.eveonline.com](https://developers.eveonline.com/applications) with the scopes `esi-fleets.read_fleet.v1` and `esi-fleets.write_fleet.v1` and the callback URL `http://localhost:8766/callback`, then paste its Client ID in Settings. No secret is needed.

Try it without an account: `python -m fleetmaker --demo` shows a made-up fleet.

## Security

- OAuth 2.0 Authorization Code with **PKCE** and a random `state`; no client secret.
- The saved logins (refresh tokens) are encrypted with Windows **DPAPI**, so they are useless on another PC or Windows account. The rest of the data file is plain text: character names, groups, folders, layouts, history and settings.
- The app listens on `127.0.0.1` only, checks the `Host` header and requires a custom header on every change, so other websites cannot drive it.
- Only the two fleet scopes are requested.

## Development

```
pip install -e .[dev]
pytest
ruff check .
```

A new `## [x.y.z]` entry in `CHANGELOG.md` pushed to `main` starts the release workflow: it builds the exe with PyInstaller and the installer with Inno Setup (`packaging/`), installs it on a clean Windows runner, checks that the installed app starts, and publishes the release.

## License

[MIT](LICENSE). EVE Online and the EVE logo are trademarks of CCP hf. This project is not affiliated with or endorsed by CCP.
