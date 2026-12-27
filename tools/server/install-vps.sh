#!/usr/bin/env bash
# Sets up a public SARE server on a fresh Ubuntu 24.04 VPS (x86-64): the newest
# server release, the Port Meridian world, a locked-down systemd service, the
# firewall and nightly backups. Guide: docs/vps.md
#
#   sudo bash install-vps.sh
#
# Safe to run again: it repairs the installation and fetches a newer world, and
# never overwrites server.cfg, public.cfg, the database or server.key.
#
#   sudo bash install-vps.sh --update-scripts
#
# also replaces the shipped scripts (server-data/resources) with the newest
# release's. resources/[local] is kept, and the old folder is saved in
# /var/backups/sare. Automatic updates only replace the server program.
# SARE_SERVER_ZIP and SARE_WORLD_ZIP use local files instead of downloads.
set -euo pipefail
umask 022

REPO=LordM8YT/SARE
ROOT=/opt/sare
DATA=$ROOT/server-data
WORLD=sare-rp-meridian
BACKUPS=/var/backups/sare

die() { echo "ERROR: $*" >&2; exit 1; }
step() { echo; echo "== $*"; }

update=
case ${1:-} in
    "") ;;
    --update-scripts) update=1 ;;
    *) die "unknown option $1" ;;
esac
[[ $EUID -eq 0 ]] || die "run this with sudo"
[[ $(uname -m) == x86_64 ]] || die "SARE's Linux server needs an x86-64 machine, this is $(uname -m)"
command -v apt-get >/dev/null || die "this script is made for Ubuntu 24.04"

step "Packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -yq curl unzip python3 sqlite3 ufw openssl ca-certificates iproute2

work=$(mktemp -d)
# If something fails, an existing server goes back online.
finish() {
    local code=$?
    rm -rf "$work"
    if [[ $code -ne 0 ]] && systemctl -q is-enabled sare 2>/dev/null; then systemctl start sare || true; fi
}
trap finish EXIT

# fetch <url> <file> <sha256>
fetch() {
    curl -fsSL --retry 3 -o "$2" "$1" || die "could not download $1"
    echo "$3  $2" | sha256sum --check --quiet || die "$1 does not match its checksum"
}

id sare >/dev/null 2>&1 || useradd --system --home-dir "$ROOT" --shell /usr/sbin/nologin sare
systemctl stop sare 2>/dev/null || true

# Unpacks the newest server release in $work/release.
download_server() {
    if [[ -n ${SARE_SERVER_ZIP:-} ]]; then
        cp "$SARE_SERVER_ZIP" "$work/server.zip"
    else
        curl -fsSL --retry 3 -o "$work/release.json" "https://api.github.com/repos/$REPO/releases/latest"
        read -r url sum < <(python3 -I - "$work/release.json" <<'PY'
import json, sys
for asset in json.load(open(sys.argv[1]))["assets"]:
    if asset["name"] == "SARE-server-linux.zip":
        print(asset["browser_download_url"], asset["digest"].removeprefix("sha256:"))
PY
        ) || die "the newest release has no Linux server"
        fetch "$url" "$work/server.zip" "$sum"
    fi
    unzip -q "$work/server.zip" -d "$work/release"
}

# Also replaces a server that cannot start here (an older, unsuitable release).
if ! "$ROOT/server/sa-server" --help >/dev/null 2>&1; then
    step "SARE server"
    download_server
    mkdir -p "$ROOT"
    cp -a "$work/release/." "$ROOT/"
elif [[ -n $update ]]; then
    step "SARE server and scripts"
    download_server
    "$work/release/server/sa-server" --help >/dev/null || die "the newest release does not run here"
    # New scripts may change the database: keep a copy from before.
    [[ ! -x /usr/local/sbin/sare-backup ]] || /usr/local/sbin/sare-backup
    # Program and scripts from the same release, so they fit together.
    rm -rf "$ROOT/server.new"
    cp -a "$work/release/server" "$ROOT/server.new"
    new=$DATA/resources.new
    rm -rf "$new"
    cp -a "$work/release/server-data/resources" "$new"
    if [[ -d $DATA/resources/[local] ]]; then
        rm -rf "$new/[local]"
        cp -a "$DATA/resources/[local]" "$new/[local]"
    fi
    mkdir -p "$BACKUPS"
    chmod 700 "$BACKUPS"
    saved=$BACKUPS/resources-$(date +%F-%H%M%S).tar.gz
    tar -czf "$saved" -C "$DATA" resources
    rm -rf "$DATA/resources" "$ROOT/server"
    mv "$new" "$DATA/resources"
    mv "$ROOT/server.new" "$ROOT/server"
    echo "The old scripts are in $saved"
fi
"$ROOT/server/sa-server" --help >/dev/null ||
    die "this SARE release does not run on $(. /etc/os-release && echo "$PRETTY_NAME"); see docs/vps.md"

step "World: $WORLD"
mkdir -p "$DATA/content"
if [[ -n ${SARE_WORLD_ZIP:-} ]]; then
    sum=$(sha256sum "$SARE_WORLD_ZIP" | cut -d' ' -f1)
    url=file://$(realpath "$SARE_WORLD_ZIP")
else
    curl -fsSL --retry 3 -o "$work/worlds.json" "https://raw.githubusercontent.com/$REPO/main/community/worlds.json"
    read -r url sum < <(python3 -I - "$work/worlds.json" "$WORLD" <<'PY'
import json, sys
for world in json.load(open(sys.argv[1]))["worlds"]:
    if world["id"] == sys.argv[2]:
        print(world["download"], world["sha256"])
PY
    ) || die "$WORLD is not in the community list"
fi
if [[ $(cat "$DATA/content/$WORLD.sha256" 2>/dev/null) != "$sum" ]]; then
    fetch "$url" "$work/world.zip" "$sum"
    unzip -q "$work/world.zip" -d "$work/world"
    # The ZIP holds the world folder or its contents.
    found=$(find "$work/world" -maxdepth 2 -name content.json -print -quit)
    [[ -n $found ]] || die "the world ZIP has no content.json"
    rm -rf "${DATA:?}/content/$WORLD"
    mv "$(dirname "$found")" "$DATA/content/$WORLD"
    echo "$sum" > "$DATA/content/$WORLD.sha256"
fi
chown -R sare:sare "$ROOT"
chmod 755 "$ROOT"
chmod 750 "$DATA"

step "Settings"
if [[ ! -f $DATA/server.cfg ]]; then
    # The first start writes server.cfg, server.key and the database, then quits.
    (cd "$DATA" && echo quit | runuser -u sare -- ../server/sa-server \
        +set sv_template "$WORLD" +exec server.cfg +set sv_autoUpdate false +sv_master1 "" >"$work/first.log" 2>&1) ||
        { cat "$work/first.log" >&2; die "the first start failed"; }
fi
if [[ ! -f $DATA/public.cfg ]]; then
    cat > "$DATA/public.cfg" <<CFG
# This server's own settings. Runs after server.cfg, so these lines win.
sv_hostname "SARE Test Server"
sets sv_projectName "SARE Test Server"
sets sv_projectDesc "Official open alpha test. Things will break: tell us with /report."
sets tags "official, test, roleplay"
set sv_rules "Be nice|No cheating|Report bugs and players with /report|Characters may be reset"
sv_maxclients 32

# Only staff choose what the video screens show.
set sv_videoScreens staff
add_ace group.admin sare.screens allow

# Not counted in SARE's public statistics. Remove when the server opens.
sv_master1 ""

# Admin panel, reachable through an SSH tunnel only (docs/vps.md).
set adminpanel_endpoint "127.0.0.1:40120"
set adminpanel_password "$(openssl rand -hex 16)"

# Make yourself admin: type /id in game and put your license here.
# add_principal identifier.license:0123abcd group.admin
CFG
fi
grep -qx 'exec public.cfg' "$DATA/server.cfg" || printf '\nexec public.cfg\n' >> "$DATA/server.cfg"
chown sare:sare "$DATA/server.cfg" "$DATA/public.cfg"
chmod 600 "$DATA/server.cfg" "$DATA/public.cfg" "$DATA/server.key"

step "Service"
cat > /etc/systemd/system/sare.service <<UNIT
[Unit]
Description=SARE game server
Wants=network-online.target
After=network-online.target

[Service]
User=sare
WorkingDirectory=$ROOT
ExecStart=$ROOT/start-server.sh
Restart=on-failure
RestartSec=5
TimeoutStopSec=30
LimitNOFILE=65536
UMask=0077
# The server takes connections from strangers: it may only write in its folder.
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=$ROOT
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK
RestrictSUIDSGID=yes
CapabilityBoundingSet=

[Install]
WantedBy=multi-user.target
UNIT

cat > /usr/local/sbin/sare-backup <<BACKUP
#!/usr/bin/env bash
# Characters, money, bans, settings and the server's identity; keeps 14 days.
set -euo pipefail
umask 077
out=\$(mktemp -d); trap 'rm -rf "\$out"' EXIT
mkdir -p $BACKUPS "\$out/db"
cd $DATA
[[ ! -f db/sare.db ]] || sqlite3 db/sare.db ".backup '\$out/db/sare.db'"
for item in kvp server.key server.cfg public.cfg bans.json whitelist.json panel; do
    [[ ! -e \$item ]] || cp -a "\$item" "\$out/"
done
tar -czf "$BACKUPS/sare-\$(date +%F-%H%M%S).tar.gz" -C "\$out" .
find $BACKUPS -name 'sare-*.tar.gz' -mtime +14 -delete
BACKUP
chmod 755 /usr/local/sbin/sare-backup
cat > /etc/systemd/system/sare-backup.service <<UNIT
[Unit]
Description=Back up the SARE server

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/sare-backup
UNIT
cat > /etc/systemd/system/sare-backup.timer <<UNIT
[Unit]
Description=Nightly SARE server backup

[Timer]
OnCalendar=*-*-* 04:30
Persistent=true

[Install]
WantedBy=timers.target
UNIT

step "Firewall"
# Keep SSH open on whatever port it uses before turning the firewall on.
ports=$( { sshd -T 2>/dev/null || true; } | awk '$1 == "port" { print $2 }')
for port in ${ports:-22}; do ufw allow "$port/tcp" >/dev/null; done
ufw allow 7777/tcp >/dev/null
ufw allow 7777/udp >/dev/null
ufw --force enable

step "Start"
systemctl daemon-reload
systemctl enable --now sare sare-backup.timer
for _ in $(seq 30); do
    ss -Hltn 'sport = :7777' | grep -q . && break
    sleep 1
done
if ! ss -Hltn 'sport = :7777' | grep -q . || ! systemctl is-active --quiet sare; then
    journalctl -u sare -n 40 --no-pager >&2
    die "the server did not start"
fi
ss -Hlun 'sport = :7777' | grep -q . || die "UDP 7777 is not open in the server"
sare-backup

cat <<DONE

SARE SERVER IS RUNNING on port 7777 (TCP and UDP).
Settings:        $DATA/public.cfg   (then: systemctl restart sare)
Log:             journalctl -u sare -f
Admin password:  sudo grep adminpanel_password $DATA/public.cfg
Also open TCP and UDP 7777 in your provider's own firewall, if it is on.
DONE
