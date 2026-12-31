#!/usr/bin/env bash
# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

# Turnkey Ubuntu/Debian VPS installer for DocketHall (Lightsail, DigitalOcean,
# Hetzner, Linode, Google Compute Engine).
#
# Run it from a release whose signature you have checked; docs/SELF_HOSTING.md has
# the commands. Example:
#   sudo DOMAIN=portal.examplecity.gov ./scripts/install-vps.sh
#
# It installs the newest signed release (or the tip of main when that is signed).
#
# Optional env:
#   DOMAIN                 Public domain for automatic Caddy HTTPS (recommended)
#   INSTALL_DIR            Install path (default: /opt/dockethall)
#   REPO_URL               Git repo URL (default: https://github.com/DocketHall/DocketHall.git)
#   DOCKETHALL_REGISTRY     Container registry prefix (default: ghcr.io/dockethall/)
#   DOCKETHALL_PULL_ONLY    Pull prebuilt images without Node/Docker build (default: true)
#   DOCKETHALL_VERIFY_GIT_SIG    true (default); false installs unsigned code from main, for this run only
#   DOCKETHALL_VERIFY_IMAGE_SIG  on by default for ghcr.io/dockethall/; false skips the check
#   STORAGE_BACKEND        local (default on VPS) or s3
#   S3_REPLICAS            0 (default when STORAGE_BACKEND=local) or 1
#   MULTI_TENANT           false (default) or true
#   TENANT_BASE_DOMAIN     Wildcard base domain when MULTI_TENANT=true (e.g. dockethall.org)
#   RESTIC_REPOSITORY      Optional restic repo for nightly incremental off-site backups
#   RESTIC_PASSWORD        Password for restic repository (stored in /etc/dockethall/backup.env)
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run as root (e.g. sudo -E $0)" >&2
  exit 1
fi

# Re-running the installer keeps the settings saved last time; variables passed in win.
_CALLER_TAG="${DOCKETHALL_TAG:-}"
_CALLER_COOKIE_SECURE="${COOKIE_SECURE:-}"
_CALLER_APP_BASE_URL="${APP_BASE_URL:-}"
_CALLER_ENV="$(export -p)"
unset DOCKETHALL_VERIFY_GIT_SIG
for _saved in /etc/dockethall/upgrade.env /etc/dockethall/backup.env; do
  if [ -r "$_saved" ]; then
    set -a
    # shellcheck disable=SC1090
    . "$_saved"
    set +a
  fi
done
_SAVED_DOMAIN="${DOMAIN:-}"
_SAVED_VERIFY_GIT_SIG="${DOCKETHALL_VERIFY_GIT_SIG:-true}"
eval "$_CALLER_ENV"
# Turning the signature check off lasts for one run. A server that already saved it keeps it until told otherwise.
PERSISTED_VERIFY_GIT_SIG=true
if [ "${DOCKETHALL_VERIFY_GIT_SIG:-true}" != "true" ]; then
  if [ "$_SAVED_VERIFY_GIT_SIG" != "true" ]; then
    PERSISTED_VERIFY_GIT_SIG="$_SAVED_VERIFY_GIT_SIG"
    echo "WARNING: /etc/dockethall/upgrade.env turns off DOCKETHALL_VERIFY_GIT_SIG, so every upgrade installs unsigned code." >&2
    echo "         Once a signed release is available, run this installer again with DOCKETHALL_VERIFY_GIT_SIG=true." >&2
  else
    echo "WARNING: DOCKETHALL_VERIFY_GIT_SIG is off for this run only. Later upgrades install signed releases." >&2
  fi
fi
if [ "${DOMAIN:-}" != "$_SAVED_DOMAIN" ]; then
  # A new domain needs its own base URL and cookie setting.
  COOKIE_SECURE="$_CALLER_COOKIE_SECURE"
  APP_BASE_URL="$_CALLER_APP_BASE_URL"
fi
# The saved tag names the previous version; the repository sync below picks the new one.
DOCKETHALL_TAG="$_CALLER_TAG"
if [ -z "$DOCKETHALL_TAG" ]; then unset DOCKETHALL_TAG; fi

DOMAIN="${DOMAIN:-}"
if [ -n "$DOMAIN" ] && ! [[ "$DOMAIN" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]]; then
  echo "ERROR: Invalid DOMAIN '${DOMAIN}'. Must be a valid hostname." >&2
  exit 1
fi

write_env_file() {
  local target="$1"
  shift
  (
    umask 077
    install -m 600 /dev/null "$target"
    while [ "$#" -ge 2 ]; do
      printf '%s=%q\n' "$1" "$2"
      shift 2
    done > "$target"
  )
}

INSTALL_DIR="${INSTALL_DIR:-/opt/dockethall}"
if ! [[ "$INSTALL_DIR" =~ ^/[A-Za-z0-9._/-]+$ ]] || [[ "$INSTALL_DIR" == *..* ]]; then
  echo "ERROR: Invalid INSTALL_DIR '${INSTALL_DIR}'. Must be an absolute path matching ^/[A-Za-z0-9._/-]+$." >&2
  exit 1
fi
REPO_URL="${REPO_URL:-https://github.com/DocketHall/DocketHall.git}"
export DOCKETHALL_REGISTRY="${DOCKETHALL_REGISTRY:-ghcr.io/dockethall/}"
export DOCKETHALL_PULL_ONLY="${DOCKETHALL_PULL_ONLY:-true}"
export STORAGE_BACKEND="${STORAGE_BACKEND:-local}"
S3_REPLICAS="${S3_REPLICAS:-}"
if [ -z "$S3_REPLICAS" ]; then
  if [ "$STORAGE_BACKEND" = "local" ]; then S3_REPLICAS=0; else S3_REPLICAS=1; fi
fi
export S3_REPLICAS
export DOCKETHALL_PORT="${DOCKETHALL_PORT:-8080}"
if ! [[ "$DOCKETHALL_PORT" =~ ^[0-9]+$ ]] || [ "$DOCKETHALL_PORT" -lt 1024 ] || [ "$DOCKETHALL_PORT" -gt 65535 ]; then
  echo "ERROR: Invalid DOCKETHALL_PORT '${DOCKETHALL_PORT}'. Must be an integer between 1024 and 65535." >&2
  exit 1
fi

if [ "$DOCKETHALL_REGISTRY" = "ghcr.io/dockethall/" ] && [ "$DOCKETHALL_PULL_ONLY" = "true" ]; then
  case "$(uname -m)" in
    x86_64|amd64|aarch64|arm64) ;;
    *)
      echo "ERROR: The published images are for 64-bit Intel, AMD and ARM servers only; this one is $(uname -m). Nothing was installed." >&2
      exit 1
      ;;
  esac
fi

# >>> release verification: install-vps.sh carries an identical copy (it runs before any checkout can be trusted)
# The one key that signs DocketHall releases: scripts/release-signing-key.asc.
RELEASE_KEY_FINGERPRINT=F920545F4D322CD95D01A0E766BE10D892319828
# GitHub's web-merge key, which earlier versions installed as the release key.
RETIRED_KEY_FINGERPRINT=968479A1AFF927E37D1A566BB5690EEEBB952194

# True only for a good signature whose primary key is the release key. Any other
# key in the keyring is ignored, so the keyring's contents never decide what is trusted.
release_signature_ok() {  # commit|tag ref
  local status
  status="$(git verify-"$1" --raw "$2" 2>&1)" || return 1
  printf '%s\n' "$status" | awk -v key="$RELEASE_KEY_FINGERPRINT" '
    $1 == "[GNUPG:]" && $2 == "VALIDSIG" { total++; if ($NF == key) good++ }
    END { exit !(total == 1 && good == 1) }'
}

# A signed tag object must name this same tag; a ref can point anywhere.
release_tag_ok() {  # tag
  [ "$(git for-each-ref --format='%(tag)' "refs/tags/$1")" = "$1" ] && release_signature_ok tag "refs/tags/$1"
}

# Print the newest signed vX.Y.Z tag. With an installed commit, only a tag that
# contains it counts, so an upgrade can never move backwards. Returns 1 if none.
newest_signed_release_tag() {  # [installed-commit]
  local tag
  while read -r tag; do
    [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || continue
    release_tag_ok "$tag" || continue
    [ -z "${1:-}" ] || git merge-base --is-ancestor "$1" "refs/tags/${tag}^{commit}" || continue
    printf '%s\n' "$tag"
    return 0
  done < <(git tag --list 'v*' --sort=-v:refname)
  return 1
}

# Print the ref to run: the branch tip if the release key signed it, otherwise the
# newest signed release tag. Returns 1 if neither exists.
verified_release_ref() {  # branch [installed-commit]
  local tag
  if release_signature_ok commit "refs/remotes/origin/$1"; then
    printf '%s\n' "refs/remotes/origin/$1"
    return 0
  fi
  echo "==> origin/$1 is not signed with the release key; looking for a signed release tag" >&2
  tag="$(newest_signed_release_tag "${2:-}")" || return 1
  echo "==> Using signed release ${tag}" >&2
  printf '%s\n' "refs/tags/${tag}"
}

# Fetch the branch, the release tags and enough history to compare them.
fetch_branch_and_release_tags() {  # branch
  local depth=()
  if [ "$(git rev-parse --is-shallow-repository 2>/dev/null || echo false)" = "true" ]; then
    depth=(--unshallow)
  fi
  git fetch --prune ${depth[@]+"${depth[@]}"} origin \
    "+refs/heads/$1:refs/remotes/origin/$1" "+refs/tags/v*:refs/tags/v*"
}

# Select the server's release keyring, drop the retired key from it and import the
# release key read from stdin. Returns 1 if the release key is not available after that.
use_release_keyring() {
  local dir="${RELEASE_GNUPGHOME:-/etc/dockethall/gnupg}"
  if [ -d "$dir" ]; then
    export GNUPGHOME="$dir"
    if gpg --batch --list-keys "$RETIRED_KEY_FINGERPRINT" >/dev/null 2>&1; then
      gpg --batch --yes --delete-keys "$RETIRED_KEY_FINGERPRINT" >&2 \
        && echo "==> Removed the retired signing key ${RETIRED_KEY_FINGERPRINT}" >&2 \
        || echo "WARNING: could not remove the retired signing key ${RETIRED_KEY_FINGERPRINT}; it is no longer trusted" >&2
    fi
  fi
  gpg --batch --quiet --import >&2 || true
  gpg --batch --list-keys "$RELEASE_KEY_FINGERPRINT" >/dev/null 2>&1
}
# <<< release verification

release_public_key() {
  cat <<'KEY'
-----BEGIN PGP PUBLIC KEY BLOCK-----

mDMEayhnFhYJKwYBBAHaRw8BAQdAT71EbMaCyF6lSYF4tX8jaQKg5MzUA+NS4smL
7GzS1H20JlJ5YW4gSGFua2lucyA8cmhhbmtpbnNAZG9ja2V0aGFsbC5jb20+iK8E
ExYKAFcWIQT5IFRfTTIs2V0BoOdmvhDYkjGYKAUCayhnFhsUgAAAAAAEAA5tYW51
MiwyLjUrMS4xMiwwLDMCGwMFCwkIBwICIgIGFQoJCAsCBBYCAwECHgcCF4AACgkQ
Zr4Q2JIxmCiJZQEAuGS3U5DKz0LMDfI49V7fyjEAJ0du/lLRY+Sa9YnCHtYBAL2S
WO5JrAzYcBUhTzpk8NAj1f8sIhuPBLs1QyZoc/kO
=ZFS0
-----END PGP PUBLIC KEY BLOCK-----
KEY
}

echo "==> Installing system packages (Docker, Caddy, restic, unattended-upgrades, fail2ban, git)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ca-certificates curl git gnupg restic unattended-upgrades fail2ban python3 jq >/dev/null
systemctl enable --now fail2ban || true

if [ ! -f /swapfile ] && [ -z "$(swapon --show --noheadings)" ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

if grep -qE '^ssh-' /root/.ssh/authorized_keys /home/*/.ssh/authorized_keys 2>/dev/null; then
  mkdir -p /etc/ssh/sshd_config.d
  cat >/etc/ssh/sshd_config.d/99-dockethall.conf <<'SSH'
PermitRootLogin prohibit-password
PasswordAuthentication no
SSH
  systemctl reload ssh || systemctl reload sshd || true
fi

if [ ! -f /etc/docker/daemon.json ]; then
  mkdir -p /etc/docker
  cat >/etc/docker/daemon.json <<'JSON'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
JSON
fi

if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  # shellcheck source=/dev/null  # the server's own file
  . /etc/os-release
  DOCKER_DISTRO="${ID:-ubuntu}"
  curl --proto '=https' --tlsv1.2 -fsSL "https://download.docker.com/linux/${DOCKER_DISTRO}/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/${DOCKER_DISTRO} ${VERSION_CODENAME} stable" > /etc/apt/sources.list.d/docker.list
  apt-get update -qq
  apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin >/dev/null
fi
systemctl enable --now docker

if ! command -v caddy >/dev/null 2>&1; then
  apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https >/dev/null
  curl --proto '=https' --tlsv1.2 -fsSL 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl --proto '=https' --tlsv1.2 -fsSL 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq
  apt-get install -y -qq caddy >/dev/null
fi

# Ports sshd really listens on, plus the port of the current SSH session, so that
# enabling the firewall cannot lock the administrator out. Falls back to 22.
ssh_ports() {
  {
    sshd -T 2>/dev/null | awk '$1 == "port" {print $2}' || true
    ss -Htlnp 2>/dev/null | awk '/"sshd"/ {n = split($4, a, ":"); print a[n]}' || true
    printf '%s\n' "${SSH_CONNECTION:-}" | awk '{print $4}'
  } | awk '/^[0-9]+$/ && $1 >= 1 && $1 <= 65535 && !seen[$1]++ {print; found = 1} END {if (!found) print 22}'
}

# >>> firewall
# A firewall step that fails does not stop the install; it is reported, and the installer exits non-zero.
FIREWALL_PROBLEMS=()
firewall_problem() {
  FIREWALL_PROBLEMS+=("$1")
  echo "WARNING: firewall: $1" >&2
}
ufw_step() {
  ufw "$@" >/dev/null 2>&1 || { firewall_problem "'ufw $*' failed"; return 1; }
}
if command -v ufw >/dev/null 2>&1; then
  ufw_step default deny incoming || true
  ufw_step default allow outgoing || true
  _ssh_allowed=true
  for _ssh_port in $(ssh_ports); do
    ufw_step allow "${_ssh_port}/tcp" || _ssh_allowed=false
  done
  ufw_step allow 80/tcp || true
  ufw_step allow 443/tcp || true
  ufw_step deny "${DOCKETHALL_PORT}/tcp" || true
  if [ "$_ssh_allowed" = "true" ]; then
    ufw_step --force enable || true
  else
    firewall_problem "ufw was not enabled, because it could lock you out of SSH"
  fi
else
  echo "WARNING: ufw is not installed, so only the internal ports are blocked. Set up a host firewall." >&2
fi

# Block external access to internal Nginx ports (${DOCKETHALL_PORT} and any
# secondary multi-city stack ports in /etc/dockethall/stacks/*.env) even if
# Docker Swarm bypasses UFW via DOCKER-USER / iptables rules.
cat >/usr/local/sbin/dockethall-firewall.sh <<EOF
#!/usr/bin/env bash
set -euo pipefail
PORTS=("${DOCKETHALL_PORT}")
if [ -d /etc/dockethall/stacks ]; then
  for envf in /etc/dockethall/stacks/*.env; do
    [ -r "\$envf" ] || continue
    p="\$( (set -a; . "\$envf" 2>/dev/null; printf '%s' "\${DOCKETHALL_PORT:-}") || true )"
    if [[ "\$p" =~ ^[0-9]+$ ]] && [ "\$p" -ge 1024 ] && [ "\$p" -le 65535 ]; then
      PORTS+=("\$p")
    fi
  done
fi
open=()
for ipt in iptables ip6tables; do
  if ! command -v "\$ipt" >/dev/null 2>&1; then
    if [ "\$ipt" = "iptables" ]; then open+=("\${PORTS[@]}"); fi
    continue
  fi
  has_docker_user=false
  if "\$ipt" -L DOCKER-USER -n >/dev/null 2>&1; then
    has_docker_user=true
    # Earlier versions matched --dport here, which is the container's port by this point.
    "\$ipt" -S DOCKER-USER | { grep -E '^-A DOCKER-USER ! -i lo -p tcp -m tcp --dport [0-9]+ -j DROP\$' || true; } \
      | while read -r _ rule; do
          # shellcheck disable=SC2086
          "\$ipt" -D \$rule || true
        done || echo "WARNING: could not remove old \$ipt rules" >&2
  fi
  # Every port is tried, so that one failure does not leave the rest open.
  for PORT in "\${PORTS[@]}"; do
    # Without Docker's chain, published ports bypass the INPUT rule (IPv4; IPv6 may have no chain).
    if [ "\$ipt" = "iptables" ] && [ "\$has_docker_user" != "true" ]; then open+=("\$PORT"); fi
    if [ "\$has_docker_user" = "true" ]; then
      # Docker has already rewritten the destination: match the port the client connected to.
      rule=(DOCKER-USER ! -i lo -p tcp -m conntrack --ctorigdstport "\$PORT" -j DROP)
      "\$ipt" -C "\${rule[@]}" 2>/dev/null || "\$ipt" -I "\${rule[@]}" || open+=("\$PORT")
    fi
    "\$ipt" -C INPUT ! -i lo -p tcp --dport "\$PORT" -j DROP 2>/dev/null || \
      "\$ipt" -I INPUT 1 ! -i lo -p tcp --dport "\$PORT" -j DROP || open+=("\$PORT")
  done
done
if [ "\${#open[@]}" -gt 0 ]; then
  echo "ERROR: these ports are NOT blocked from outside: \$(printf '%s\n' "\${open[@]}" | sort -un | tr '\n' ' ')" >&2
  exit 1
fi
EOF
chmod 700 /usr/local/sbin/dockethall-firewall.sh
if ! _firewall_output="$(/usr/local/sbin/dockethall-firewall.sh 2>&1)"; then
  firewall_problem "the internal ports (${DOCKETHALL_PORT} and those of other cities) may be open: ${_firewall_output}"
fi

cat >/etc/systemd/system/dockethall-firewall.service <<'UNIT'
[Unit]
Description=DocketHall firewall rules for internal Swarm port
After=docker.service ufw.service
Wants=docker.service
PartOf=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/dockethall-firewall.sh

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
if ! systemctl enable dockethall-firewall.service >/dev/null 2>&1; then
  firewall_problem "dockethall-firewall.service was not enabled, so the internal ports (${DOCKETHALL_PORT} and those of other cities) will be open after a reboot"
fi
# <<< firewall

echo "==> Syncing DocketHall repository to ${INSTALL_DIR}"
INSTALL_BRANCH="${DOCKETHALL_UPGRADE_BRANCH:-main}"
if ! [[ "$INSTALL_BRANCH" =~ ^[A-Za-z0-9._/-]+$ ]]; then
  echo "ERROR: Invalid DOCKETHALL_UPGRADE_BRANCH '${INSTALL_BRANCH}'." >&2
  exit 1
fi
mkdir -p /etc/dockethall/gnupg
chmod 700 /etc/dockethall /etc/dockethall/gnupg
# The key comes from this script, never from the repository being checked.
if ! use_release_keyring < <(release_public_key); then
  echo "ERROR: The release signing key could not be loaded into /etc/dockethall/gnupg." >&2
  exit 1
fi

# Print the ref to install from the current repository, or explain why there is none.
select_install_ref() {  # [installed-commit]
  fetch_branch_and_release_tags "$INSTALL_BRANCH" >&2 || return 1
  if [ "${DOCKETHALL_VERIFY_GIT_SIG:-true}" = "true" ]; then
    verified_release_ref "$INSTALL_BRANCH" "${1:-}"
  else
    echo "refs/remotes/origin/${INSTALL_BRANCH}"
  fi
}

# Check out the newest verified version. A new checkout only appears in INSTALL_DIR once
# it has been verified; an existing one only moves forward.
sync_repository() {
  local ref
  if [ -d "${INSTALL_DIR}/.git" ]; then
    cd "$INSTALL_DIR"
    if ref="$(select_install_ref HEAD)"; then
      # shellcheck source=scripts/upgrade-path.sh
      if [ -r scripts/upgrade-path.sh ] && . scripts/upgrade-path.sh && ! accepts_upgrade_from "$ref" HEAD; then
        echo "WARNING: The newest version cannot update this one directly; keeping the installed version." >&2
        echo "         Upgrade on the System Updates tab of General & Branding instead: that installs the releases between them in turn." >&2
        return
      fi
      git merge --ff-only "$ref"
    else
      echo "WARNING: No newer signed release could be fetched; keeping the installed version." >&2
    fi
    return
  fi
  staging="$(mktemp -d "${INSTALL_DIR}.XXXXXX")" # not local: the trap runs after the function has returned
  trap 'rm -rf "$staging"' EXIT
  git clone --no-checkout "$REPO_URL" "$staging"
  cd "$staging"
  if ! ref="$(select_install_ref)"; then
    echo "ERROR: ${REPO_URL} has no release signed with key ${RELEASE_KEY_FINGERPRINT}. Nothing was installed." >&2
    echo "       Set DOCKETHALL_VERIFY_GIT_SIG=false only to install unsigned code from ${INSTALL_BRANCH} that you trust; it applies to that run only." >&2
    exit 1
  fi
  git checkout -q -B "$INSTALL_BRANCH" "$ref"
  chmod 755 "$staging"
  if [ -d "$INSTALL_DIR" ]; then rmdir "$INSTALL_DIR"; fi
  mv "$staging" "$INSTALL_DIR"
}
( sync_repository )

if [ -n "$DOMAIN" ]; then
  export COOKIE_SECURE="${COOKIE_SECURE:-true}"
  export APP_BASE_URL="${APP_BASE_URL:-https://${DOMAIN}}"
  echo "==> Configuring Caddy HTTPS for ${DOMAIN}"
  cat >/etc/caddy/Caddyfile <<EOF
${DOMAIN} {
    header Strict-Transport-Security "max-age=31536000; includeSubDomains"
    reverse_proxy 127.0.0.1:${DOCKETHALL_PORT}
}
EOF
  systemctl enable --now caddy
  systemctl reload caddy
else
  export COOKIE_SECURE="${COOKIE_SECURE:-false}"
  echo "WARNING: DOMAIN is not set — Caddy will serve plain HTTP on :80 with COOKIE_SECURE=false. Set DOMAIN for automatic HTTPS." >&2
  echo "==> Configuring Caddy HTTP reverse proxy on :80"
  cat >/etc/caddy/Caddyfile <<EOF
:80 {
    reverse_proxy 127.0.0.1:${DOCKETHALL_PORT}
}
EOF
  systemctl enable --now caddy
  systemctl reload caddy
fi

echo "==> Setting up host-assisted in-app updater"
UPGRADE_DIR="/var/lib/dockethall-upgrade"
mkdir -p "$UPGRADE_DIR"
chown 10001:10001 "$UPGRADE_DIR"
chmod 700 "$UPGRADE_DIR"
# The API container can write here, so never follow a link it may have left.
rm -f "${UPGRADE_DIR}/.host-watcher-enabled"
python3 -c 'import os, sys; os.close(os.open(sys.argv[1], os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))' "${UPGRADE_DIR}/.host-watcher-enabled"
export DOCKETHALL_UPGRADE_SOURCE="$UPGRADE_DIR"

mkdir -p /etc/dockethall /etc/dockethall/gnupg /var/log/dockethall
chmod 700 /etc/dockethall /etc/dockethall/gnupg /var/log/dockethall
write_env_file /etc/dockethall/upgrade.env \
  INSTALL_DIR "${INSTALL_DIR}" \
  DOCKETHALL_PORT "${DOCKETHALL_PORT}" \
  DOMAIN "${DOMAIN:-}" \
  STORAGE_BACKEND "${STORAGE_BACKEND:-local}" \
  S3_REPLICAS "${S3_REPLICAS:-0}" \
  SEED_CITY_PROFILE "${SEED_CITY_PROFILE:-}" \
  MULTI_TENANT "${MULTI_TENANT:-false}" \
  TENANT_BASE_DOMAIN "${TENANT_BASE_DOMAIN:-}" \
  DOCKETHALL_PULL_ONLY "${DOCKETHALL_PULL_ONLY:-true}" \
  DOCKETHALL_REGISTRY "${DOCKETHALL_REGISTRY:-ghcr.io/dockethall/}" \
  DOCKETHALL_TAG "${DOCKETHALL_TAG:-$(git -C "$INSTALL_DIR" rev-parse HEAD 2>/dev/null | sed -E 's/^([0-9a-fA-F]{40})$/sha-\1/' || echo latest)}" \
  DOCKETHALL_UPGRADE_SOURCE "${UPGRADE_DIR}" \
  DOCKETHALL_VERIFY_GIT_SIG "$PERSISTED_VERIFY_GIT_SIG" \
  TRUST_DOCKER_HOST_GATEWAY "${TRUST_DOCKER_HOST_GATEWAY:-true}" \
  WEB_TRUSTED_PROXIES "${WEB_TRUSTED_PROXIES:-}" \
  COOKIE_SECURE "${COOKIE_SECURE:-false}" \
  APP_BASE_URL "${APP_BASE_URL:-}"

# Save every other setting deploy.sh and docker-stack.yml read, so an upgrade keeps it.
for _name in STACK_NAME DOCKETHALL_ALLOW_MUTABLE_LATEST DOCKETHALL_VERIFY_IMAGE_SIG DOCKETHALL_COSIGN_KEY \
             DOCKETHALL_COSIGN_OIDC_ISSUER DOCKETHALL_COSIGN_IDENTITY_REGEXP DOCKETHALL_UPGRADE_BRANCH \
             ALLOW_TENANT_HEADER FRONTEND_SUBNET TRUSTED_PROXIES FORWARDED_ALLOW_IPS \
             ENABLE_EXPERIMENTAL_FEATURES \
             DEFAULT_FEE_SCHEDULE_URL DEFAULT_FEE_SCHEDULE_LABEL \
             SMTP_HOST SMTP_PORT SMTP_USERNAME SMTP_SENDER_EMAIL MANAGED_HOSTING \
             DAILY_DIGEST_ENABLED WORKER_REPLICAS POSTGRES_USE_APP_ROLE PLATFORM_SUPPORT_USERNAME DOCKETHALL_GITHUB_REPO DOCKETHALL_SECRET_PREFIX \
             PLATFORM_ADMIN_TOKEN_FILE SESSION_SECRET_FILE SECRETS_ENCRYPTION_KEY_FILE \
             SMTP_PASSWORD_FILE GEMINI_API_KEY_FILE PLATFORM_SUPPORT_PASSWORD_FILE; do
  if [ -n "${!_name+x}" ]; then
    printf '%s=%q\n' "$_name" "${!_name}" >> /etc/dockethall/upgrade.env
  fi
done

echo "==> Deploying DocketHall stack"
cd "$INSTALL_DIR"
chmod +x "${INSTALL_DIR}/scripts/upgrade.sh"
./scripts/deploy.sh

cat >/etc/systemd/system/dockethall-upgrade.service <<EOF
[Unit]
Description=DocketHall Host-Assisted Upgrade
After=docker.service

[Service]
Type=oneshot
ExecStart=${INSTALL_DIR}/scripts/upgrade.sh
EOF

cat >/etc/systemd/system/dockethall-upgrade.path <<EOF
[Unit]
Description=Watch for DocketHall In-App Upgrade Requests

[Path]
PathExists=${UPGRADE_DIR}/request.json

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now dockethall-upgrade.path

cat >/etc/apt/apt.conf.d/20auto-upgrades <<'APT'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
APT
cat >/etc/apt/apt.conf.d/51dockethall-unattended <<'APT'
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "03:30";
APT

mkdir -p /etc/systemd/journald.conf.d
cat >/etc/systemd/journald.conf.d/99-dockethall.conf <<'JRN'
[Journal]
SystemMaxUse=200M
JRN
systemctl restart systemd-journald || true

cat >/usr/local/sbin/dockethall-weekly-maintenance.sh <<'MAINT'
#!/usr/bin/env bash
set -euo pipefail
if [ -f /etc/dockethall/upgrade.env ]; then
  set -a
  # shellcheck disable=SC1091
  source /etc/dockethall/upgrade.env
  set +a
fi
IMGS=(
  "postgres:16-alpine@sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6"
  "chrislusf/seaweedfs:3.79@sha256:21425305e04b355904ef350ff75a4e81b8afc5124f63e0485b946164b58562d3"
)
if [ "${DOCKETHALL_PULL_ONLY:-true}" != "true" ]; then
  IMGS+=(
    "python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d"
    "nginxinc/nginx-unprivileged:1.31-alpine@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e"
  )
fi
for img in "${IMGS[@]}"; do
  docker pull -q "$img" || true
done
docker image prune -af --filter "until=168h" || true
MAINT
chmod +x /usr/local/sbin/dockethall-weekly-maintenance.sh

cat >/etc/systemd/system/dockethall-maintenance.service <<'UNIT'
[Unit]
Description=DocketHall weekly Docker image & cleanup maintenance
After=docker.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/dockethall-weekly-maintenance.sh
UNIT

cat >/etc/systemd/system/dockethall-maintenance.timer <<'UNIT'
[Unit]
Description=Run DocketHall weekly maintenance every Sunday at 03:00

[Timer]
OnCalendar=Sun *-*-* 03:00:00
RandomizedDelaySec=15m
Persistent=true

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now dockethall-maintenance.timer

write_env_file /etc/dockethall/backup.env \
  STACK_NAME "${STACK_NAME:-dockethall}" \
  RESTIC_REPOSITORY "${RESTIC_REPOSITORY:-}" \
  RESTIC_PASSWORD "${RESTIC_PASSWORD:-}" \
  BACKUP_RCLONE_REMOTE "${BACKUP_RCLONE_REMOTE:-}" \
  BACKUP_DIR "${BACKUP_DIR:-}" \
  BACKUP_RETENTION_DAYS "${BACKUP_RETENTION_DAYS:-}" \
  BACKUP_GPG_PASSPHRASE_FILE "${BACKUP_GPG_PASSPHRASE_FILE:-}" \
  BACKUP_DOCUMENTS_ELSEWHERE "${BACKUP_DOCUMENTS_ELSEWHERE:-}"

cat >/etc/logrotate.d/dockethall <<'LOGROT'
/var/log/dockethall/*.log {
  weekly
  rotate 8
  compress
  missingok
  notifempty
  copytruncate
}
LOGROT

cat >/etc/cron.d/dockethall <<EOF
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
15 2 * * * root set -a && source /etc/dockethall/backup.env && set +a && ${INSTALL_DIR}/scripts/backup-all.sh >> /var/log/dockethall/backup.log 2>&1
*/5 * * * * root HEALTH_URL=http://127.0.0.1:${DOCKETHALL_PORT}/api/health ${INSTALL_DIR}/scripts/health-check.sh >/dev/null 2>>/var/log/dockethall/health.log || echo "\$(date -u) HEALTH CHECK FAILED" >> /var/log/dockethall/health.log
EOF
chmod 644 /etc/cron.d/dockethall

# >>> summary
echo
if [ "${#FIREWALL_PROBLEMS[@]}" -eq 0 ]; then
  echo "DocketHall installation complete!"
else
  echo "DocketHall is installed, but THE FIREWALL IS NOT FULLY IN PLACE."
fi
if [ -n "$DOMAIN" ]; then
  echo "Public Portal: https://${DOMAIN}"
else
  echo "Public Portal: http://$(hostname -I | awk '{print $1}')"
fi
if [ "${#FIREWALL_PROBLEMS[@]}" -gt 0 ]; then
  {
    echo
    echo "WARNING: fix these, then run the installer again:"
    printf '  - %s\n' "${FIREWALL_PROBLEMS[@]}"
    echo "Until then, block port ${DOCKETHALL_PORT} from outside some other way, such as your provider's firewall."
  } >&2
  exit 1
fi
