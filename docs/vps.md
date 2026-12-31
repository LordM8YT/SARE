# A public server on a VPS

`tools/server/install-vps.sh` turns a fresh **Ubuntu 24.04** x86-64 VPS into a
SARE RP Port Meridian server. It installs the newest server release and the
world from the [community list](../community/README.md), both checked against
their SHA-256, and sets up:

- a systemd service, `sare`, running as its own user that can only write in
  `/opt/sare`. It starts with the machine, comes back after a crash and
  installs new releases while nobody is online.
- the firewall: SSH and port 7777 (TCP and UDP), nothing else.
- a backup every night at 04:30, kept for 14 days in `/var/backups/sare`.
- the admin panel, reachable only through an SSH tunnel.

Movement is checked by the server but simulated by the clients, so treat a
public server as an open alpha: things break and characters may be reset.

## Choose a VPS

2 cores, 4–8 GB memory and a location near the players. 32 simulated players
used under 10 % of one core and 180 MB on a 4-core cloud machine; real players
on a shared VPS have not been measured. Plan about 1 Mbit/s of upload per
player, plus the world download (65 MB) the first time someone joins.

The server needs a Linux with glibc 2.35 or newer. Releases built before this
guide needed 2.43 and do not start on Ubuntu 24.04; the script says so.

## Install

```bash
curl -fsSLO https://raw.githubusercontent.com/LordM8YT/SARE/main/tools/server/install-vps.sh
sudo bash install-vps.sh
```

If the provider has a firewall of its own (Hostinger: *VPS › Security ›
Firewall*), open 7777 for both TCP and UDP there, and keep SSH open.

Then test from another network: SARE Client, **Servers**, paste the VPS
address under **Join a friend** and press **Join**. **More options › Test
connection** checks each step if something stops you.

## Settings

Everything about this server is in `/opt/sare/server-data/public.cfg`, which
runs after `server.cfg`: name, rules, slots, who controls the video screens.
Apply changes with `sudo systemctl restart sare`.

**Make yourself admin:** join, type `/id`, and add your license to `public.cfg`:

```text
add_principal identifier.license:<your license> group.admin
```

**Open the admin panel** from your own PC (PowerShell or a terminal) and leave
the window open:

```bash
ssh -L 40120:127.0.0.1:40120 root@<vps address>
```

Then go to <http://127.0.0.1:40120/>. The password is in `public.cfg`:
`sudo grep adminpanel_password /opt/sare/server-data/public.cfg`. Then make
accounts for yourself and your helpers under **Accounts**; see
[the admin panel](server-hosting.md#admin-panel).

**Open for everyone:** the server starts unlisted, so only people with the
address find it. When it is ready, remove the `sv_master1 ""` line and add it
to the [community server list](../community/README.md).

## Look after it

| Do | Command |
| --- | --- |
| Follow the log | `journalctl -u sare -f` |
| Look back at the log | **Log files** in the admin panel, or `/opt/sare/server-data/logs/` |
| Stop / start | `sudo systemctl stop sare` / `start` |
| Back up now | `sudo sare-backup` |
| Repair, or fetch a newer world | run `install-vps.sh` again (restarts the server) |

**New scripts:** automatic updates replace the server program, not the scripts
in `server-data/resources` (see [server package](server-package.md#automatic-updates)).
When a release changes the shipped scripts, download the script again and run:

```bash
sudo bash install-vps.sh --update-scripts
```

It restarts the server with the newest program and shipped scripts. Characters,
settings and `resources/[local]` are kept. Changes you made to other resources
are replaced; the old folder is saved in `/var/backups/sare/resources-*.tar.gz`.

**Restore a backup:**

```bash
sudo systemctl stop sare
cd /opt/sare/server-data
sudo rm -rf kvp db
sudo tar -xzf /var/backups/sare/<backup>.tar.gz
sudo chown -R sare:sare /opt/sare
sudo systemctl start sare
```

Copy backups off the VPS now and then: they are on the same disk.
`server.key` is the server's identity; losing it gives every player a new
license, and anyone who has it can pose as the server.
