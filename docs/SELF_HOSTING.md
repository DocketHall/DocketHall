# Self-Hosting & Deployment Guide

**[Back to README](../README.md)** · **[Feature Tour](FEATURES.md)** · **[Live Demo](https://demo.dockethall.com/)**

DocketHall runs on any Linux VPS or Docker host. Choose either the **Turnkey VPS Installer** (for a production single-server setup with automatic HTTPS, backups, and unattended security updates) or **Docker Swarm** (for local evaluation or custom infrastructure).

---

## Option 1: Turnkey Ubuntu / Debian VPS (Recommended for Production)

On a fresh Ubuntu 22.04/24.04 or Debian 12 server with a 64-bit Intel, AMD or ARM processor and DNS pointed at the server, download a [release](https://github.com/DocketHall/DocketHall/tags), check that it was signed with the DocketHall release key, and run its installer:

```bash
VERSION=vX.Y.Z   # the newest release
sudo apt-get update && sudo apt-get install -y git gnupg
git clone --branch "$VERSION" https://github.com/DocketHall/DocketHall.git dockethall && cd dockethall
gpg --import scripts/release-signing-key.asc
git verify-tag --raw "$VERSION" 2>&1 | grep 'VALIDSIG.*F920545F4D322CD95D01A0E766BE10D892319828$' \
  && sudo DOMAIN=portal.yourcity.gov ./scripts/install-vps.sh
```

The installer runs only if the signature matches that fingerprint. It then installs the newest signed release into `/opt/dockethall`; the `dockethall` directory can be deleted afterwards. To provision from cloud-init instead, fill in `scripts/cloud-init.yaml`.

If the container registry asks for a login, run `sudo docker login ghcr.io` first.

What `scripts/install-vps.sh` configures automatically:
- **Docker + Caddy** with automatic Let's Encrypt HTTPS for `$DOMAIN`
- **Firewall & SSH hardening**: `ufw` (`80`, `443` and the port `sshd` listens on), `fail2ban`, and key-only SSH when `authorized_keys` are present. If a firewall step fails, the installer says so, names what may be open and exits with an error; so does `scripts/provision-city.sh`
- **OS & Disk Maintenance**: `unattended-upgrades` (off-peak `03:30` reboots), Docker log rotation (`10m` × `3`), `journald` cap (`200M`), `2 GB` swapfile, and a weekly `systemd` image-maintenance timer (`dockethall-maintenance.timer`)
- **Host-assisted upgrades & monitoring**: `dockethall-upgrade.path` for in-app upgrades, `/api/health` cron check, and nightly backups of every stack on the host (off-site when `RESTIC_REPOSITORY` is set)

Settings are saved in `/etc/dockethall/upgrade.env` (and `/etc/dockethall/stacks/<STACK_NAME>.env` for cities added with `scripts/provision-city.sh`). Upgrades and installer re-runs reuse them.

### Server backups

The nightly job (`scripts/backup-all.sh`) fails when it cannot include a city's documents, for example when the service that stores them is not running; the reason is in `/var/log/dockethall/backup.log`. It cannot copy documents from an external S3 provider. Back them up with the provider, then add `BACKUP_DOCUMENTS_ELSEWHERE=true` to `/etc/dockethall/backup.env`; the job then backs up the database alone and says so.

Backups made with restic are kept for `BACKUP_RETENTION_DAYS` days, one a day, and all of the last 7 days.

The encryption key in `/etc/dockethall/secrets_encryption_key.key` opens two-factor settings and saved passwords. Backups made with restic or `BACKUP_GPG_PASSPHRASE_FILE` hold it. A plain snapshot does not: keep a copy of the key somewhere else.

### Restoring a server backup

On the same server, or on a new one after [installing DocketHall](#option-1-turnkey-ubuntu--debian-vps-recommended-for-production) there. Install the version the backup was made with, or a newer one, with the same `STORAGE_BACKEND`:

```bash
cd /opt/dockethall
export RESTIC_REPOSITORY=... RESTIC_PASSWORD=...     # as on the old server; not needed if /etc/dockethall/backup.env has them
sudo -E restic snapshots                             # to choose one
sudo -E ./scripts/restore-server.sh latest           # or the ID of a snapshot
```

For a snapshot folder, give its path instead, with `BACKUP_GPG_PASSPHRASE_FILE` if it is encrypted. If the backup does not hold the encryption key, add `--key FILE` with the key of the old server, or `--keep-key` on the server that made the backup. For another city, set `STACK_NAME`.

The script unpacks and checks the backup while the site keeps running, then asks before it replaces the database, the documents and the encryption key. The site is off for that last part, usually under a minute. If something is wrong with the backup, nothing is changed. Afterwards sign in and open a few records and files.

Do this once on a spare server before you need it.

### Moving a server to the present names

Version 1.1.0 changed the names of the Docker stack, the images, the database, the settings (`DOCKETHALL_...`) and the folders (`/opt/dockethall`, `/etc/dockethall`). A server that was installed before it cannot be upgraded in place: `deploy.sh` stops with "Port 8080 is used by ..." and the old site keeps running. Move it with a backup:

1. With the scripts already on the server, make a [server backup](#server-backups) and copy `secrets_encryption_key.key` from the old settings folder to a safe place.
2. Run `docker stack ls` to see the old stack's name, then `docker stack rm <old name>`. This keeps its volumes, so the data stays on the server.
3. Install DocketHall as described above, with the same domain and `STORAGE_BACKEND`.
4. Restore the backup: `sudo ./scripts/restore-server.sh /path/to/backup --key /path/to/secrets_encryption_key.key`.
5. Set up the nightly backup and any other settings again in `/etc/dockethall`. Turn off the old jobs: remove the old file in `/etc/cron.d` and disable the old updater with `sudo systemctl disable --now <old name>-upgrade.path`.

Sign in and check records and files before you delete the old volumes.

### Knowing that the site is down

A server set up by the installer runs `scripts/health-check.sh` every five minutes: containers, database, document storage and disk space. Failures are written to `/var/log/dockethall/health.log`. At the second failure in a row, and when a nightly backup fails, the administrators of the first city get an email, if the site has email set up and still runs. A site that is down cannot send one, so set at least one of these too:

- `ALERT_WEBHOOK_URL`: an address that is sent the message, such as an incoming webhook of Slack or Teams.
- `HEALTH_PING_URL` and `BACKUP_PING_URL`: checks at a monitoring service that alerts you when an expected call stays away.

```bash
echo 'ALERT_WEBHOOK_URL=https://hooks.example.com/your-hook' | sudo tee -a /etc/dockethall/health.env
echo 'HEALTH_PING_URL=https://monitoring.example.com/ping/your-check' | sudo tee -a /etc/dockethall/health.env
echo 'BACKUP_PING_URL=https://monitoring.example.com/ping/your-backups' | sudo tee -a /etc/dockethall/backup.env
```

The health check calls its address whenever everything is well, so you also hear about it when the whole server is down. It looks at the server's first city only.

### In-app upgrades

The host updater installs only code signed with the DocketHall release key (`F920545F4D322CD95D01A0E766BE10D892319828`): the tip of `main` when that commit is signed, otherwise the newest signed `vX.Y.Z` release tag that is newer than the installed version. If neither exists, the upgrade is refused and the site keeps running as it is. The update is reported as successful only after Docker has put the new containers of every stack into service. If the new version does not start, the previous one is put back. Details are in `/var/log/dockethall/upgrade.log`.

`DOCKETHALL_VERIFY_GIT_SIG=false` makes the installer accept unsigned code from `main`. It applies to that run only and is not saved, so later upgrades install signed releases again. Earlier installers did save it. If `/etc/dockethall/upgrade.env` contains it, every upgrade installs unsigned code, and the installer and the upgrade log warn about that. The installer does not change the setting by itself: once a signed release is available, run it with `DOCKETHALL_VERIFY_GIT_SIG=true`, or remove the line.

Before it changes anything, the updater:

1. **Backs up every stack**, with the settings of the nightly job in `/etc/dockethall/backup.env`. If a backup fails, the upgrade stops and the site keeps running. To upgrade anyway, for example while the off-site storage is down, add `DOCKETHALL_BACKUP_BEFORE_UPGRADE=false` to `/etc/dockethall/upgrade.env` and remove it afterwards. A server without `backup.env` is upgraded without a backup.
2. **Checks the stored records** of every city against the new version. The database refuses impossible values, such as an unknown status or a reference to a record that is gone, and one such row left from an older version would keep the new one from starting. The log lists each one by table and id. Correct them, then upgrade again. `scripts/deploy.sh` makes the same check whenever it replaces a running site. It also stops, and changes nothing, when the database was made before the starting tables were redone in December 2026. Such a city cannot be upgraded and has to be set up again with an empty database. For any other database that is too old, the log names the release to install first.

Upgrade at least once every two years: a release accepts databases and backups only from [the two years before it](RELEASE_PROCESS.md#how-old-a-version-can-be-upgraded). When the installed version is older than the newest one accepts, the updater installs a signed release between them first, waits until every stack runs it, and goes on, more than once if needed. It backs up only before the first of these steps. If a step fails it stops there and says which release is installed; start the upgrade again once the cause is gone. With `scripts/deploy.sh`, check out the release that the message names, deploy it, and then deploy the newest one.

Servers installed before the release key was introduced need [two upgrades](RELEASE_PROCESS.md#servers-that-still-trust-githubs-key) to move to it. If such a server uses a `DOCKETHALL_PORT` other than `8080`, also run the installer once more: it replaces a firewall rule that did not cover custom ports.

### Image signatures

Images from `ghcr.io/dockethall/` are deployed only if this project's release workflow signed them for the exact version being installed. The installer and the updater always deploy the image of one commit (`sha-<commit>`). If you set `DOCKETHALL_TAG=vX.Y.Z` yourself, run `git fetch --tags` first so that the commit can be checked too. `scripts/deploy.sh` looks up each image's digest once, checks the signature on that digest and deploys that digest. The checker, [cosign](https://docs.sigstore.dev/), is downloaded once and compared with a pinned checksum; one already on the `PATH` is used instead. The server needs to reach `github.com`, `ghcr.io` and `tuf-repo-cdn.sigstore.dev`.

If no valid signature is found, nothing is deployed and the running version stays up. Usually the release workflow for that version has not finished; try again a few minutes later. To deploy without the check, for example during an outage of the signing service, set `DOCKETHALL_VERIFY_IMAGE_SIG=false` for one run of `./scripts/deploy.sh`, or in `/etc/dockethall/upgrade.env` for every upgrade. Anyone who can write to the registry can then replace what the server runs, so remove the setting afterwards.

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
- **Permits & Fees:** <http://localhost:8080/permits>
- **City Code:** <http://localhost:8080/codification>
- **Authenticated Workspace:** <http://localhost:8080/app>

### 3. First-time sign-in
On first startup, the API seeds a default administrator account:
- **Username:** `admin`
- **Password:** a random one, generated by `./scripts/deploy.sh` and written (mode `0600`) to `/etc/dockethall/initial-admin-password`, or to `.initial-admin-password` in the checkout when `/etc/dockethall` is not writable. Secondary stacks use `<STACK_NAME>_initial-admin-password`.

To choose it yourself, set `ADMIN_INITIAL_PASSWORD` for the first deploy. Change the password after your first sign-in and delete the file.

---

## Managing the Stack

Check service status:
```bash
docker stack services dockethall
```

View logs for a service (`api`, `web` or `worker`):
```bash
docker service logs -f dockethall_api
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
./scripts/teardown.sh --purge --yes
```

If anything cannot be removed, the script lists it and exits with an error. On a server with more than one Swarm node it always does so, because it cannot reach the volumes of other nodes. Files on the server itself, such as keys in `/etc/dockethall` and backups in `/var/backups/dockethall`, are not removed.

---

## Configuration

`./scripts/deploy.sh` and `docker-stack.yml` support the following optional environment variables:

| Variable | Default | Description |
| --- | --- | --- |
| `STACK_NAME` | `dockethall` | Docker Swarm stack name |
| `DOCKETHALL_TAG` | `latest` | Image tag for built services. With `DOCKETHALL_PULL_ONLY=true`, use `sha-<commit>`; `latest` then means the commit of the checkout |
| `DOCKETHALL_REGISTRY` | *(empty)* | Optional registry prefix (e.g. `ghcr.io/dockethall/`); pushes images if set |
| `DOCKETHALL_PULL_ONLY` | `false` | Set to `true` to pull prebuilt registry images without building locally |
| `DOCKETHALL_VERIFY_IMAGE_SIG` | on for `ghcr.io/dockethall/`, otherwise off | Check image signatures before deploying pulled images; `true` or `false` overrides. Images built locally are never checked |
| `DOCKETHALL_COSIGN_KEY` | *(empty)* | Check signatures against this cosign public key, for images you sign yourself |
| `DOCKETHALL_COSIGN_IDENTITY_REGEXP`, `DOCKETHALL_COSIGN_OIDC_ISSUER` | *(DocketHall release workflow)* | Accept keyless signatures by another workflow, for a fork |
| `POSTGRES_PASSWORD` | *(random)* | Initial password for `postgres_password` Swarm secret |
| `PLATFORM_SUPPORT_TOTP_SECRET` | *(empty)* | Base32 authenticator key for the platform-support account. Required with `MANAGED_HOSTING=true`; see [Platform support sign-in](#platform-support-sign-in) |
| `STORAGE_BACKEND` | `s3` | Object storage backend (`s3` for SeaweedFS or `local` for `/data/records`) |
| `S3_REPLICAS` | `1` | SeaweedFS service replicas (`0` when using `STORAGE_BACKEND=local`) |
| `WORKER_REPLICAS` | `0` | `1` runs a [worker](#running-a-worker) |
| `COOKIE_SECURE` | `false` | Set to `true` when serving over HTTPS |
| `APP_BASE_URL` | *(`https://` and `DOMAIN`, or the running site's)* | Public address that every link in an email or PDF starts with. Without it emails have no links and password resets cannot be sent |

Secrets are created once and are never overwritten by subsequent `./scripts/deploy.sh` runs.

### Platform support sign-in

`PLATFORM_SUPPORT_USERNAME` and `PLATFORM_SUPPORT_PASSWORD` give a hosting provider one account that can sign in to every city on the server. With `PLATFORM_SUPPORT_TOTP_SECRET` it also needs a code from an authenticator app. With `MANAGED_HOSTING=true` that key is required: without it this account cannot sign in, and the API log says so at startup. The rest of the site is not affected.

For a new server, make a key, keep it in your password manager and authenticator app, and give it to the first deploy:

```bash
KEY="$(python3 -c 'import base64, secrets; print(base64.b32encode(secrets.token_bytes(20)).decode())')"
echo "$KEY"
PLATFORM_SUPPORT_TOTP_SECRET="$KEY" ./scripts/deploy.sh
```

A server that is already running has an empty secret, which has to be replaced. This restarts the site:

```bash
STACK=dockethall                       # or the STACK_NAME of another city
NAME=platform_support_totp_secret     # for another city: <STACK_NAME>_platform_support_totp_secret
for service in api worker; do docker service update --secret-rm "$NAME" "${STACK}_${service}"; done
docker secret rm "$NAME"
STACK_NAME="$STACK" PLATFORM_SUPPORT_TOTP_SECRET="$KEY" ./scripts/deploy.sh
```

### Adding a city to a shared server

With `MULTI_TENANT=true`, `POST /api/platform/tenants` with the `X-Platform-Token` header adds a city. The answer holds `initial_admin_password`, the first password of that city's `admin` account. It is shown only this once and is not logged, so pass it on safely. The city's administrator must replace it at the first sign-in. Adding or changing a city is recorded in that city's own audit log. `ADMIN_INITIAL_PASSWORD` is only for the server's first city.

### Running a worker

By default the `api` service also publishes scheduled content, runs the daily jobs and sends email, text messages and webhooks. To move that work to its own container, so it does not slow page requests:

```bash
WORKER_REPLICAS=1 ./scripts/deploy.sh
```

On a server set up by the installer, add `WORKER_REPLICAS=1` to `/etc/dockethall/upgrade.env` (for a city added with `scripts/provision-city.sh`, to its file in `/etc/dockethall/stacks/`) so upgrades keep it. The worker may use up to 1 GB of memory more; run no more than one.

The `api` service notices the worker by itself and takes the work back if the worker stops. To stop using it, set `WORKER_REPLICAS=0` and deploy again. `scripts/health-check.sh` fails while a wanted worker is not running.

Without Docker Swarm, run `python -m app.worker` from the API image with the same settings, secrets and records volume as the API.

### Modules made for one city

Some modules are made for a particular city. Other cities do not have them and do not see them under **Manage Modules**. Give one to a city, or take it away, in the API's container:

```bash
docker exec "$(docker ps -qf name=dockethall_api)" python -m app.city_modules list
docker exec "$(docker ps -qf name=dockethall_api)" python -m app.city_modules give <module>
docker exec "$(docker ps -qf name=dockethall_api)" python -m app.city_modules take <module>
```

Where one stack serves several cities, add `--city <short name>`. The change takes effect at once. An administrator can then switch the module on and off like any other. Taking a module away keeps its records.

### Application settings

Every variable the API reads. `docker-stack.yml` passes the common ones to the container; add any other
to the `api` service's `environment`. The API checks them when it starts and refuses to run with a
number that is not a number, or a true-or-false setting that holds another word. A secret can be given
as a file instead, by naming it in the same variable with `_FILE` added.

<!-- settings:start -->
| Variable | Default | Description |
| --- | --- | --- |
| `APP_BASE_URL` | *(empty)* | Public address, such as `https://portal.example.gov`: every link in an email or PDF starts with it. Required with `ENVIRONMENT=production` or `MANAGED_HOSTING` |
| `COOKIE_SECURE` | *(empty)* | Send cookies over HTTPS only. Unset follows `APP_BASE_URL` |
| `TRUSTED_PROXIES` | *(empty)* | Proxies whose forwarded client address is believed |
| `ENVIRONMENT` | *(empty)* | `production` turns on stricter checks |
| `MANAGED_HOSTING` | *(empty)* | The host manages email, storage and API keys |
| `DEMO_MODE` | *(empty)* | Public demo: changes to infrastructure and outgoing messages are blocked |
| `MULTI_TENANT` | `false` | Serve several cities from one stack |
| `TENANT_BASE_DOMAIN` | *(empty)* | Domain whose subdomains name a city |
| `ALLOW_TENANT_HEADER` | `false` | Accept the `X-Tenant-Slug` header. For testing only |
| `CITY_TIMEZONE` | *(empty)* | Time zone for a city that has not chosen one |
| `ENABLED_MODULES` | *(unset)* | Comma-separated modules a new city starts with. Unset means all but those that start off, such as Spending Approvals |
| `ENABLE_EXPERIMENTAL_FEATURES` | *(empty)* | Show and allow enabling experimental features on the Modules screen. For testing only |
| `SEED_SAMPLE_CODE` | `false` | Load a sample municipal code into the library of a new city |
| `DEFAULT_FEE_SCHEDULE_URL` | *(empty)* | Fee schedule link a new permit portal starts with |
| `DEFAULT_FEE_SCHEDULE_LABEL` | *(empty)* | Text of that link |
| `SESSION_SECRET` | *(empty)* | Signs sessions and links. Or `SESSION_SECRET_FILE` |
| `SESSION_TTL_HOURS` | `8` | Hours a session lasts without use |
| `SESSION_MAX_HOURS` | `24` | Hours after which a session ends however often it is used |
| `SECRETS_ENCRYPTION_KEY` | *(empty)* | Encrypts saved passwords and API keys. Or `SECRETS_ENCRYPTION_KEY_FILE` |
| `ALLOW_DEV_ENCRYPTION_KEY` | *(empty)* | Allow the built-in, public encryption key when no key is set. For development and demonstrations only |
| `ADMIN_INITIAL_PASSWORD` | *(empty)* | First password of the `admin` account of the server's first city. Or `ADMIN_INITIAL_PASSWORD_FILE` |
| `ALLOW_DEFAULT_ADMIN_PASSWORD` | *(empty)* | Allow the built-in first password. For development only |
| `PLATFORM_ADMIN_TOKEN` | *(empty)* | Token for the platform administration API. Or `PLATFORM_ADMIN_TOKEN_FILE` |
| `PLATFORM_SUPPORT_USERNAME` | *(empty)* | Name of the platform-support account. Or `PLATFORM_SUPPORT_USERNAME_FILE` |
| `PLATFORM_SUPPORT_PASSWORD` | *(empty)* | Password of the platform-support account. Or `PLATFORM_SUPPORT_PASSWORD_FILE` |
| `PLATFORM_SUPPORT_TOTP_SECRET` | *(empty)* | Base32 authenticator key for platform support. Required with `MANAGED_HOSTING`. Or `PLATFORM_SUPPORT_TOTP_SECRET_FILE` |
| `POSTGRES_HOST` | `db` | Database server |
| `POSTGRES_PORT` | `5432` | Database port |
| `POSTGRES_DB` | `dockethall` | Database name |
| `POSTGRES_USER` | `dockethall` | Database administrator login |
| `POSTGRES_PASSWORD` | *(empty)* | Password of that login. Or `POSTGRES_PASSWORD_FILE` |
| `POSTGRES_USE_APP_ROLE` | `true` | Work as the restricted `dockethall_app` login. `false` uses the administrator login for everything |
| `DB_POOL_MIN_SIZE` | `1` | Fewest database connections kept open |
| `DB_POOL_MAX_SIZE` | `10` | Most database connections open at once |
| `DB_POOL_TIMEOUT` | `10` | Seconds to wait for a free connection |
| `DB_STATEMENT_TIMEOUT_MS` | `30000` | Longest a database statement may run |
| `STORAGE_BACKEND` | `s3` | `s3` or `local` |
| `S3_ENDPOINT` | *(empty)* | Object storage server; `seaweedfs:8333` when empty |
| `S3_BUCKET` | *(unset)* | Bucket for stored files; `records` when unset |
| `S3_REGION` | `us-east-1` | Object storage region |
| `S3_SECURE` | `false` | Use HTTPS to reach object storage |
| `S3_USE_IAM_ROLE` | *(empty)* | Use the server's cloud role instead of keys |
| `S3_ACCESS_KEY` | *(empty)* | Object storage access key. Or `S3_ACCESS_KEY_FILE` |
| `S3_SECRET_KEY` | *(empty)* | Object storage secret key. Or `S3_SECRET_KEY_FILE` |
| `LOCAL_RECORDS_DIR` | *(unset)* | Folder for stored files with `local` storage; `/data/records` when unset |
| `BACKUP_SPOOL_DIR` | *(empty)* | Folder where backups are built |
| `TMPDIR` | *(empty)* | Folder for uploads in progress |
| `ALLOW_PRIVATE_S3_ENDPOINT` | *(empty)* | Allow an off-site backup server on a private address |
| `SMTP_SENDER_EMAIL` | *(empty)* | Address email is sent from; with a password, sets up email at startup |
| `SMTP_PASSWORD` | *(empty)* | Mail server password. Or `SMTP_PASSWORD_FILE` |
| `SMTP_USERNAME` | *(empty)* | Mail server user, if not the sender address |
| `SMTP_HOST` | `smtp.gmail.com` | Mail server |
| `SMTP_PORT` | `587` | Mail server port |
| `ALLOW_PRIVATE_SMTP_HOST` | *(empty)* | Allow a mail server on a private address |
| `SMS_WEBHOOK_URL` | *(empty)* | Where text messages are posted |
| `ALLOW_INSECURE_HTTP_WEBHOOKS` | *(empty)* | Allow webhooks over plain HTTP |
| `PRINT_MAIL_WEBHOOK_SECRET` | *(empty)* | Verifies status reports from the print-and-mail service. Or `PRINT_MAIL_WEBHOOK_SECRET_FILE` |
| `ERROR_ALERT_WEBHOOK_URL` | *(empty)* | Where server errors are reported |
| `DAILY_DIGEST_ENABLED` | *(empty)* | Run daily and scheduled jobs. Unset means yes |
| `OUTBOX_DISPATCH_ENABLED` | *(empty)* | Send waiting messages. Unset means yes |
| `API_REPLICAS` | `1` | Number of API containers |
| `RATE_LIMIT_ENABLED` | *(empty)* | Limit repeated requests. Unset means yes. Failed sign-ins, and wrong guesses at the public lookups of bills, complaints, work orders and records requests, are always limited |
| `SHARED_RATE_LIMIT` | *(empty)* | Keep limits in the database. Unset means yes with two or more replicas |
| `LOG_FORMAT` | *(empty)* | `json` for one JSON object per line |
| `MAX_REPO_FILE_BYTES` | `52428800` | Largest file in the document repository |
| `MAX_PERMIT_DOC_BYTES` | `52428800` | Largest permit document |
| `MAX_DOCS_PER_PERMIT` | `50` | Most documents on one permit |
| `MAX_LINKS_PER_PERMIT` | `25` | Most links on one permit |
| `MAX_INSPECTIONS_PER_PERMIT` | `25` | Most inspections on one permit |
| `MAX_MESSAGES_PER_PERMIT` | `100` | Most messages on one permit |
| `MAX_PERMIT_DRAFTS_PER_USER` | `20` | Most unfinished applications for one person |
| `MAX_ACTIVE_PERMITS_PER_USER` | `50` | Most open permits for one person |
| `MAX_CODE_PDF_BYTES` | `52428800` | Largest municipal code PDF |
| `MAX_CODIFICATION_ZIP_FILES` | `250` | Most files in a code import archive |
| `MAX_CODIFICATION_ZIP_BYTES` | `262144000` | Largest unpacked size of that archive |
| `CODIFICATION_ALLOWED_PDF_HOSTS` | *(empty)* | Extra hosts code PDFs may be fetched from |
| `MAX_OCR_PAGES` | `60` | Most pages read by text recognition |
| `MAX_OCR_SECONDS` | `120` | Longest one text recognition may run |
| `OCR_SLOT_WAIT_SECONDS` | `30` | Longest to wait for text recognition to be free |
| `VERAPDF_BIN` | *(empty)* | Path to the veraPDF checker |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini key. Or `GEMINI_API_KEY_FILE` |
| `GEMINI_MODEL` | *(empty)* | Gemini model, when none is saved in the app |
| `META_API_KEY` | *(empty)* | Meta AI key. Or `META_API_KEY_FILE` |
| `META_AI_API_KEY` | *(empty)* | Another name for `META_API_KEY`. Or `META_AI_API_KEY_FILE` |
| `META_AI_API_URL` | *(empty)* | Address of the Meta AI service; its public API when empty |
| `AI_DAILY_SPEND_LIMIT_USD` | *(empty)* | Most to spend on AI in a day, in US dollars |
| `DOCKETHALL_UPGRADE_DIR` | `/upgrade` | Folder shared with the host updater |
| `DOCKETHALL_GITHUB_REPO` | `DocketHall/DocketHall` | Repository checked for updates |
| `DOCKETHALL_COMMIT` | `unknown` | Commit the image was built from; set by the build |
| `DOCKETHALL_TEST_PG` | *(empty)* | Set to 1 by the test suite; relaxes several safety checks |
<!-- settings:end -->

### Database login

The API creates a restricted login, `dockethall_app`, each time it starts, gives it ownership of the
application's tables and works as that login. The `dockethall` login remains the administrator for
backups and restores (`pg_dump -U dockethall`, `psql -U dockethall`). To restore a server backup, use
[`scripts/restore-server.sh`](#restoring-a-server-backup). After restoring a dump by hand, restart the API so that
the restored tables are handed over.

### Microsoft 365 sign-in

Automatic account creation requires a list of allowed email domains. Existing accounts can still sign in
without one.
