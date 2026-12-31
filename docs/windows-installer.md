# Windows installer

`SARE-Setup.exe` installs SARE Client the way FiveM or RedM install: download,
double-click, click Install, then start SARE from the desktop or Start menu.

Always the newest: <https://github.com/LordM8YT/SARE/releases/latest/download/SARE-Setup.exe>

## What it does

- Asks where to install, for example on another drive. The suggestion is
  `%LOCALAPPDATA%\SARE` (open it by typing that path into Explorer), or the
  folder SARE is in already.
- Installs for the current user only, without an administrator prompt.
- Creates a **SARE** shortcut on the desktop and in the Start menu, and offers
  to start SARE when it is done.
- Adds SARE to *Settings › Apps* so it can be uninstalled like any program.
- After installing, the launcher updates itself from GitHub releases exactly
  like an extracted ZIP does ([automatic updates](client-updates.md)). Running
  a newer `SARE-Setup.exe` over an existing install also upgrades it. Both stay
  in the folder you picked.

## Moving SARE to another folder or drive

Close SARE, run the newest `SARE-Setup.exe` and pick the new folder. Your worlds
and mods move along, the shortcuts point to the new place and the old programs
are removed. Settings stay where they are. A shortcut you pinned to the taskbar
yourself has to be pinned again.

Nothing of yours is overwritten: a file that cannot be moved (it is in use, it
is a link, or it is a bundled file you changed) stays in the old folder, and the
installer says so.

The installer refuses folders where SARE could not update itself: Program Files
and the Windows folder, folders you cannot write to, a San Andreas folder and a
source checkout. The old and the new folder cannot lie inside each other.

## Where things are

`%LOCALAPPDATA%\SARE` below is the folder you picked, if you picked another.

| What | Where |
| --- | --- |
| Programs, bundled worlds | `%LOCALAPPDATA%\SARE` |
| Your own worlds (Create) | `%LOCALAPPDATA%\SARE\content` |
| Your own mods | `%LOCALAPPDATA%\SARE\mods` |
| Settings, logs, server cache | `%LOCALAPPDATA%\SAFreeroam` |

Players never need to type these paths: in SARE Client, **Library › Content
folder** opens the worlds folder (drop a content pack's folder in, then
Refresh), each world's page has **Open folder**, **Mods › Open mods folder**
opens the mods folder, and **Help** opens the logs.

Uninstalling removes the programs, the bundled worlds' files and the update
folder. It keeps your own worlds and mods, and the settings and cache in
`%LOCALAPPDATA%\SAFreeroam`; delete those folders by hand for a clean slate.

## Building it

CI builds the installer on the Windows runner from the tested
`SARE-windows-test.zip`, so it holds byte for byte the same files, then
installs it silently into a temporary folder, checks every file against
`sare-build.json`, moves it to another folder, uninstalls it and checks that
only a test world and mod are left. Locally, with [Inno Setup 6](https://jrsoftware.org/isinfo.php):

    python tools/package-client.py --platform windows
    python tools/build-installer.py --smoke-test

The script is `tools/installer/sare.iss`. Never change its `AppId`: Windows uses
it to recognise an installed SARE when a newer installer runs.

## Not yet

- The installer is not code-signed, so Windows SmartScreen may warn on first
  run (*More info › Run anyway*).
- It bundles the whole client (about 25 MB) instead of downloading it.
- The ZIPs for Windows, Linux and macOS stay as they are.
