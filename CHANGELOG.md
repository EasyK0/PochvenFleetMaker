# Changelog

## [Unreleased]

- `start-with-console.bat` shows the error when a button does nothing because the app could not handle its request. Before, the error was not shown anywhere.
- The guide says that the app reads the titles of the game windows, to see which characters are running. Before, it said that it reads nothing from the game client.
- README: shorter, starts with what a fleet is, and has pictures of the fleet view and the layout designer.
- Tests also run on Python 3.12, the version that builds the exe.
- `.gitignore` also covers virtual environments, coverage data and the temporary and broken copies of the data file.

## [0.5.6] - 2026-12-22

- "Arrange layout" can swap commanders: before, the game refused the move because the seat was still taken, and both stayed where they were.
- Leaving the layout designer through a tab asks first when there are changes that are not saved.
- A group, layout, folder or pilot name being typed is no longer wiped by a click elsewhere on the page.

## [0.5.5] - 2026-12-19

- The app starts even when its data file was saved on another PC or Windows account: such logins show as expired and can be logged in again. Before, it closed on every start.
- A data file that cannot be read (for example after a power loss) no longer stops the app from starting; a copy of it is kept next to it. Data is written to disk before it replaces the old file.
- New default hotkeys Ctrl+Alt+F8, F9, F10 and F11. Ctrl+Alt is AltGr on many keyboards, so the old Ctrl+Alt+L also fired when typing "ł", and Ctrl+Shift with a letter would take shortcuts of other programs. Hotkeys still on the old defaults move to the new ones; hotkeys you changed stay, with a warning for Ctrl+Alt with a letter.
- Warnings for a letter with only Shift (it takes capital letters from every program) and for numpad hotkeys (they need NumLock on).
- A pilot kicked a moment ago no longer shows up as joined again, and the kick no longer adds to their count in History.
- When the EVE servers do not answer during a refresh, the known fleet is kept; with no fleet known the app says the servers do not answer instead of "no fleet".
- When ESI asks to slow down, the app waits a minute instead of asking again at once, hotkeys included. When ESI does not answer, the app says so once and waits 15 s between tries, so the window and the hotkeys do not hang.
- Removing the login of the fleet boss while ESI does not answer no longer breaks every action.
- Kick and then invite back at once no longer counts the pilots as joined again or sends their invites twice.
- "Arrange layout" pressed twice no longer invites waiting pilots again.
- A pilot dragged from a seat of the layout onto a folder leaves their other folders instead of showing up twice.
- An invite to a commander seat of the layout that is already taken falls back to a plain invite.
- Saved data can no longer be written by two parts of the app at the same moment.
- A layout saved from a fleet without wings opens and works in the designer.
- The window no longer jumps back to an older state for a moment after an action.
- The local API checks what it is sent and changes nothing on a bad request; a login error shows a message instead of an empty page.

## [0.5.4] - 2026-12-19

- Opening the app again while it runs now only shows its window. Before, a second copy started and both wrote the same data file, which could log characters out.
- A dropped connection or an unreadable reply from ESI no longer closes the app.
- Inviting or adding a character by name works in any letter case, and a name that is not found is reported.
- With an active layout, pilots who have no seat in it go next to the boss again. Wings and squads of the layout are made only when an invited pilot needs one, and a boss with a seat in the layout stays there.
- A hotkey pressed while no fleet is known looks for the fleet first, and says so if there is none.
- "Invite back" pressed twice no longer sends a second invite to pilots who are still waiting.
- History counts a pilot again only when they join a new fleet or rejoin; app restarts no longer count.
- The layout designer shows every known pilot; the list stopped at 300 before.
- Deleting a group, layout or folder, clearing the history and removing a login now ask first, and so does saving over an existing name.
- Deleting the hotkey group also clears it in Settings.
- A hotkey that is a single letter or digit shows a warning: it blocks that key everywhere, game chat included.
- The fleet list keeps updating while the cursor is in an empty text field.
- The window no longer offers to translate the page; the app has its own language switch.

## [0.5.3] - 2026-12-19

- The first-run guide now covers the layout designer, folders, adding any character by name and the fleet limits of the game.
- Texts no longer point to start.bat, which the installed app does not have.

## [0.5.2] - 2026-12-19

- Windows installer and a portable zip are attached to every release. Python is no longer needed to run the app.

## [0.5.1] - 2026-12-19

- Folders moved into the layout designer: the pilot list is now a list of folders that open and close. Drag pilots between folders, make, rename and delete folders in place.
- The separate Folders tab is gone.

## [0.5.0] - 2026-12-19

- Folders: a new tab with named sets of pilots for planning. A folder can hold any character the app knows, or one added by name.
- Layout designer: drag a whole folder into a squad, or click it to add it to the marked squad.
- Layout designer keeps the fleet limits of the game: 256 pilots, 25 wings, 25 squads per wing.
- Characters looked up by name are remembered and offered again.

## [0.4.0] - 2026-12-19

- Layout designer: build a layout without a fleet. Add wings and squads, drag pilots into seats and commander seats, or click a squad and then click pilots.
- Edit a saved layout, rename it, add pilots by character name.
- The application Client ID is built in; logging in works without any setup.

## [0.3.1] - 2026-12-19

Lower resource use.

- The window asks for updates every 2 s only while it is visible, and every 30 s while minimised or covered; an unchanged state is answered with an empty reply.
- The fleet is read from ESI every 5 s only while the window is visible or an invite is waiting, otherwise every 30 s. Hotkeys read it again first when their data is older than 5 s.
- Unchanged member lists are not downloaded again (ETag).
- No endless animations.

## [0.3.0] - 2026-12-19

- Fleet screen: four quick actions on top (kick group, invite back, invite all running, arrange layout).
- Kick or invite a single pilot from its row; save the selected pilots as a group right on the Fleet screen.
- Setup hints while no fleet is loaded, notifications for every result, F5 refreshes.
- Portraits with initials as a fallback, sidebar icons, new look.
- Hotkeys can be changed in the guide; F13 to F24, the numpad and mouse buttons 3, 4, 5 are accepted.

## [0.2.0] - 2026-12-19

- Renamed to PochvenFleetMaker.
- First-run guide: language, how it works, game rules, log in your fleet commanders.
- Layouts: save who sits in which wing and squad, then invite and arrange a new fleet with one button.
- Groups can be kicked and invited from the Groups tab; "invite back" falls back to the hotkey group.

## [0.1.0] - 2026-12-19

First version.

- Finds which of your logged-in characters is the fleet boss.
- Lists fleet members with ship and system; kick the selected ones.
- Suggests running game clients that are not in the fleet; invite all, selected, by name, or the last kicked.
- Invited pilots go next to the boss (wing or squad commander) for a one-click watch list.
- Saved groups, history of pilots, activity log.
- Global hotkeys, changeable in Settings.
- English, Russian and Chinese.
