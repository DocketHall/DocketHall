# Self-Hosting & Deployment Guide

**[Back to README](../README.md)** · **[Feature Tour](FEATURES.md)** · **[Live Demo](https://demo.dockethall.com/)**

DocketHall runs on any Linux VPS or Docker host. Choose either the **Turnkey VPS Installer** (for a production single-server setup with automatic HTTPS, backups, and unattended security updates) or **Docker Swarm** (for local evaluation or custom infrastructure).

---

## Option 1: Turnkey Ubuntu / Debian VPS (Recommended for Production)

On a fresh Ubuntu 22.04/24.04 or Debian 12 server with DNS pointed at the server, download a [release](https://github.com/DocketHall/DocketHall/tags), check that it was signed with the DocketHall release key, and run its installer:

```bash
VERSION=vX.Y.Z   # the newest release
sudo apt-get update && sudo apt-get install -y git gnupg
git clone --branch "$VERSION" https://github.com/DocketHall/DocketHall.git dockethall && cd dockethall
gpg --import scripts/release-signing-key.asc
git verify-tag --raw "$VERSION" 2>&1 | grep 'VALIDSIG.*F920545F4D322CD95D01A0E766BE10D892319828$' \
  && sudo DOMAIN=portal.yourcity.gov ./scripts/install-vps.sh
```

The installer runs only if the signature matches that fingerprint. It then installs the newest signed release into `/opt/civicdesk`; the `dockethall` directory can be deleted afterwards. To provision from cloud-init instead, fill in `scripts/cloud-init.yaml`.

If the container registry asks for a login, run `sudo docker login ghcr.io` first.

What `scripts/install-vps.sh` configures automatically:
- **Docker + Caddy** with automatic Let's Encrypt HTTPS for `$DOMAIN`
- **Firewall & SSH hardening**: `ufw` (`80`, `443` and the port `sshd` listens on), `fail2ban`, and key-only SSH when `authorized_keys` are present
- **OS & Disk Maintenance**: `unattended-upgrades` (off-peak `03:30` reboots), Docker log rotation (`10m` × `3`), `journald` cap (`200M`), `2 GB` swapfile, and a weekly `systemd` image-maintenance timer (`dockethall-maintenance.timer`)
- **Host-assisted upgrades & monitoring**: `civicdesk-upgrade.path` for in-app upgrades, `/api/health` cron check, and nightly backups of every stack on the host (off-site when `RESTIC_REPOSITORY` is set)

Settings are saved in `/etc/civicdesk/upgrade.env` (and `/etc/civicdesk/stacks/<STACK_NAME>.env` for cities added with `scripts/provision-city.sh`). Upgrades and installer re-runs reuse them.

### In-app upgrades

The host updater installs only code signed with the DocketHall release key (`F920545F4D322CD95D01A0E766BE10D892319828`): the tip of `main` when that commit is signed, otherwise the newest signed `vX.Y.Z` release tag that is newer than the installed version. If neither exists, the upgrade is refused and the site keeps running as it is. The update is reported as successful only after Docker has put the new containers of every stack into service. Details are in `/var/log/civicdesk/upgrade.log`.

Servers installed before the release key was introduced need [two upgrades](RELEASE_PROCESS.md#servers-that-still-trust-githubs-key) to move to it. If such a server uses a `CIVICDESK_PORT` other than `8080`, also run the installer once more: it replaces a firewall rule that did not cover custom ports.

### Image signatures

Images from `ghcr.io/dockethall/` are deployed only if this project's release workflow signed them for the exact version being installed. `scripts/deploy.sh` looks up each image's digest once, checks the signature on that digest and deploys that digest. The checker, [cosign](https://docs.sigstore.dev/), is downloaded once and compared with a pinned checksum; one already on the `PATH` is used instead. The server needs to reach `github.com`, `ghcr.io` and `tuf-repo-cdn.sigstore.dev`.

If no valid signature is found, nothing is deployed and the running version stays up. Usually the release workflow for that version has not finished; try again a few minutes later. To deploy without the check, for example during an outage of the signing service, set `CIVICDESK_VERIFY_IMAGE_SIG=false` for one run of `./scripts/deploy.sh`, or in `/etc/civicdesk/upgrade.env` for every upgrade. Anyone who can write to the registry can then replace what the server runs, so remove the setting afterwards.

---

## Option 2: Docker Swarm (`./scripts/deploy.sh`)

### Prerequisites
- [Docker](https://docs.docker.com/get-docker/) (Docker Desktop, Colima, or Docker Engine with Swarm mode support)

### 1. Clone and deploy

```bash
git clone https://github.com/DocketHall/DocketHall.git
cd DocketHall
./scripts/deploy.sh
```

`./scripts/deploy.sh` builds the React/Vite frontend bundle, initializes Docker Swarm (if not already active), generates Swarm secrets on first run, builds the container images, and deploys the stack.

### 2. Open DocketHall
- **Public Portal & Clean Routes:** <http://localhost:8080> (e.g. `/agendas`, `/blog`, `/pages`, `/notices`, `/forms`, `/complaints`, `/directory`)
- **Standalone Permits Portal:** <http://localhost:8080/portal>
- **Standalone Municipal Code:** <http://localhost:8080/code>
- **Authenticated Workspace:** <http://localhost:8080/app>

### 3. First-time sign-in
On first startup, the API seeds a default administrator account:
- **Username:** `admin`
- **Password:** a random one, generated by `./scripts/deploy.sh` and written (mode `0600`) to `/etc/civicdesk/initial-admin-password`, or to `.initial-admin-password` in the checkout when `/etc/civicdesk` is not writable. Secondary stacks use `<STACK_NAME>_initial-admin-password`.

To choose it yourself, set `ADMIN_INITIAL_PASSWORD` for the first deploy. Change the password after your first sign-in and delete the file.

---

## Managing the Stack

Check service status:
```bash
docker stack services civicdesk
```

View logs for a service (`api` or `web`):
```bash
docker service logs -f civicdesk_api
```

Rebuild and redeploy after pulling or editing code:
```bash
./scripts/deploy.sh
```

Stop and remove the stack (keeps volumes and secrets):
```bash
./scripts/teardown.sh
```

Stop and remove the stack **and** delete all volumes, secrets, and configs:
```bash
./scripts/teardown.sh --purge
```

---

## Configuration

`./scripts/deploy.sh` and `docker-stack.yml` support the following optional environment variables:

| Variable | Default | Description |
| --- | --- | --- |
| `STACK_NAME` | `civicdesk` | Docker Swarm stack name |
| `CIVICDESK_TAG` | `latest` | Image tag for built services |
| `CIVICDESK_REGISTRY` | *(empty)* | Optional registry prefix (e.g. `ghcr.io/dockethall/`); pushes images if set |
| `CIVICDESK_PULL_ONLY` | `false` | Set to `true` to pull prebuilt registry images without building locally |
| `CIVICDESK_VERIFY_IMAGE_SIG` | on for `ghcr.io/dockethall/`, otherwise off | Check image signatures before deploying pulled images; `true` or `false` overrides. Images built locally are never checked |
| `CIVICDESK_COSIGN_KEY` | *(empty)* | Check signatures against this cosign public key, for images you sign yourself |
| `CIVICDESK_COSIGN_IDENTITY_REGEXP`, `CIVICDESK_COSIGN_OIDC_ISSUER` | *(DocketHall release workflow)* | Accept keyless signatures by another workflow, for a fork |
| `POSTGRES_PASSWORD` | *(random)* | Initial password for `postgres_password` Swarm secret |
| `PLATFORM_SUPPORT_TOTP_SECRET` | *(empty)* | Base32 authenticator key. When set, the platform-support account needs a code to sign in |
| `STORAGE_BACKEND` | `s3` | Object storage backend (`s3` for SeaweedFS or `local` for `/data/records`) |
| `S3_REPLICAS` | `1` | SeaweedFS service replicas (`0` when using `STORAGE_BACKEND=local`) |
| `COOKIE_SECURE` | `false` | Set to `true` when serving over HTTPS |
| `APP_BASE_URL` | *(from request)* | Optional override for base URL used in notification emails and PDF verification links |

Secrets are created once and are never overwritten by subsequent `./scripts/deploy.sh` runs.

### Database login

The API creates a restricted login, `dockethall_app`, each time it starts, gives it ownership of the
application's tables and works as that login. The `civicdesk` login remains the administrator for
backups and restores (`pg_dump -U civicdesk`, `psql -U civicdesk`). After restoring a dump, restart the
API so that the restored tables are handed over.

### Microsoft 365 sign-in

Automatic account creation requires a list of allowed email domains. Existing accounts can still sign in
without one.
