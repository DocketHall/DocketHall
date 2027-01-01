# Deployment rehearsal

Before each release, install, upgrade, break, back up and restore DocketHall on two throwaway servers. The first rehearsal found three faults that the automated tests had missed: a failed upgrade left the site down, a restore broke two-factor sign-in and access to files, and a second backup in a day deleted the first.

Use made-up data only. Never run these steps on a city's server.

## What runs by itself

The [Deployment rehearsal](../.github/workflows/deployment-rehearsal.yml) workflow does steps 2 to 8 on GitHub's Ubuntu servers (Intel/AMD): every Monday, by hand, and on pull requests that change the scripts it uses. It opens an issue when it fails on `main`. Run it on the commit to be released first, and fix what fails before renting a server:

```bash
gh workflow run deployment-rehearsal.yml --ref main                    # from the last listed release
gh workflow run deployment-rehearsal.yml --ref main -f from=v1.1.0     # from another one
```

It cannot show what needs a real server or account, so look at these most closely by hand:

| Only by hand | Step |
| --- | --- |
| The published images and their signatures: the workflow builds its own | 2, 3 |
| HTTPS with a Let's Encrypt certificate: the workflow uses plain HTTP | 2 |
| A card payment in Stripe's test mode | 3 |
| Email that arrives in a real mailbox | 3 |
| Backups on another company's storage: the workflow's are on the same disk | 6, 7 |
| The signature of the release | 9 |

## 1. Prepare

You need:

- Two new servers, A and B, as in the [self-hosting guide](SELF_HOSTING.md#option-1-turnkey-ubuntu--debian-vps-recommended-for-production), with 4 GB of memory for step 5. Make at least one of them an Intel or AMD server.
- A domain name that points to each, such as `a.rehearsal.example.org` and `b.rehearsal.example.org`, with ports 80 and 443 open.
- Empty storage that [restic](https://restic.readthedocs.io/) can reach, a Stripe account in test mode, and a mail account that may send.

Choose two commits of `main` whose images the release workflow has published:

- `OLD`: the previous release. Until there is one, an earlier commit of `main`, not older than `02d66280c`, because 1.0 refuses databases from before it.
- `NEW`: the commit to be released.

On **both** servers, become root with `sudo -i` and stay root for every step. Each server gets its own copy of the repository, because a server installs the tip of `main` and that must first be `OLD`:

```bash
OLD=<full commit>  NEW=<full commit>
apt-get update && apt-get install -y git gnupg
git clone --bare https://github.com/DocketHall/DocketHall.git /srv/DocketHall.git
git -C /srv/DocketHall.git show "$NEW:scripts/rehearse.py" > rehearse.py
apt-get install -y docker.io && docker login ghcr.io    # only while the published images are private
```

`rehearse.py` adds the made-up data, signs in and compares. It keeps the password and two-factor key of the account it makes in `rehearsal.json`.

## 2. Install the previous release

On server A:

```bash
export DOMAIN=a.rehearsal.example.org RESTIC_REPOSITORY=... RESTIC_PASSWORD=...
git -C /srv/DocketHall.git update-ref refs/heads/main "$OLD"
git clone /srv/DocketHall.git old && cd old
REPO_URL=/srv/DocketHall.git DOCKETHALL_VERIFY_GIT_SIG=false ./scripts/install-vps.sh
cd .. && sed -i 's/^DOCKETHALL_VERIFY_GIT_SIG=.*/DOCKETHALL_VERIFY_GIT_SIG=false/' /etc/dockethall/upgrade.env
```

**Expect:** "DocketHall installation complete!", and before it "Signature verified" for both images. The code is not checked for the release key here, because nothing is signed yet; step 9 does that.

```bash
python3 rehearse.py fill --url "https://$DOMAIN"
python3 rehearse.py check --url "https://$DOMAIN"
python3 rehearse.py record before.json
curl -sv "https://$DOMAIN/" 2>&1 | grep issuer
```

**Expect:** "Added sample records, a file and two-factor sign-in", then "Signed in with two factors, and opened the file." The issuer is Let's Encrypt. Both commands refuse a certificate that browsers would not trust.

Add the `totp_secret` in `rehearsal.json` to an authenticator app, and sign in as `admin` in a browser with the `password` in that file.

## 3. Upgrade to the new version

```bash
git -C /srv/DocketHall.git update-ref refs/heads/main "$NEW"
python3 rehearse.py upgrade --url "https://$DOMAIN" --expect succeeded --says "Upgraded to"
python3 rehearse.py check --url "https://$DOMAIN"
python3 rehearse.py compare before.json --upgraded
```

`upgrade` does what **General & Branding → System Updates** does. For one of the upgrades, use the screen instead.

**Expect:** "succeeded: Upgraded to" and the first characters of `NEW`; the file opens; "Nothing is missing". `/var/log/dockethall/upgrade.log` shows that a backup was made first.

Then in the browser:

- **Email:** set up outgoing email on **Email & Integrations** and select **Send Test Email**. Ask for a password reset for an account with an address of yours. **Expect:** both arrive, not in the spam folder, and the link opens `https://a.rehearsal.example.org`.
- **Payment:** [set up Stripe](../api/app/help_docs/set-up-online-payments.md) with `sk_test_` keys, and pay something with the card `4242 4242 4242 4242`. **Expect:** it is shown as paid within a minute, and a receipt arrives.

## 4. Record what is there

```bash
python3 rehearse.py record before.json
```

## 5. Upgrade to a version that cannot start

This makes such a version and lets the server build its images, because nobody publishes them:

```bash
git clone /srv/DocketHall.git broken && cd broken
printf '\nraise RuntimeError("This version cannot start")\n' >> api/app/main.py
git -c user.name=Rehearsal -c user.email=rehearsal@example.com commit -am "A version that cannot start"
git push origin HEAD:main && cd ..
cp -p /etc/dockethall/upgrade.env upgrade.env.before
sed -i -e 's/^DOCKETHALL_PULL_ONLY=.*/DOCKETHALL_PULL_ONLY=false/' -e 's/^DOCKETHALL_REGISTRY=.*/DOCKETHALL_REGISTRY=/' /etc/dockethall/upgrade.env
python3 rehearse.py upgrade --url "https://$DOMAIN" --expect failed --says "the previous one was put back"
docker stack services dockethall
python3 rehearse.py check --url "https://$DOMAIN"
python3 rehearse.py compare before.json --upgraded
```

**Expect:** "failed: Upgrade failed. The new version did not start, so the previous one was put back." **System Updates** says the same. `dockethall_api` and `dockethall_web` both run `sha-` and `NEW`, with `1/1`. The site works and nothing is missing.

Put the settings and the checkout back:

```bash
cp -p upgrade.env.before /etc/dockethall/upgrade.env
git -C /srv/DocketHall.git update-ref refs/heads/main "$NEW"
git -C /opt/dockethall reset --hard "$NEW"
```

## 6. Make two backups in one day

```bash
(set -a; . /etc/dockethall/backup.env; /opt/dockethall/scripts/backup-all.sh)
(set -a; . /etc/dockethall/backup.env; /opt/dockethall/scripts/backup-all.sh)
python3 rehearse.py record backed-up.json
restic snapshots
```

**Expect:** at least four backups of today: one from before each upgrade, and these two. Copy `backed-up.json` and `rehearsal.json` to server B, and nothing else.

## 7. Restore onto an empty server

On server B, with the same `RESTIC_REPOSITORY` and `RESTIC_PASSWORD`:

```bash
export DOMAIN=b.rehearsal.example.org RESTIC_REPOSITORY=... RESTIC_PASSWORD=...
git -C /srv/DocketHall.git update-ref refs/heads/main "$NEW"
git clone /srv/DocketHall.git new && cd new
REPO_URL=/srv/DocketHall.git DOCKETHALL_VERIFY_GIT_SIG=false ./scripts/install-vps.sh
cd .. && /opt/dockethall/scripts/restore-server.sh latest
python3 rehearse.py compare backed-up.json
python3 rehearse.py check --url "https://$DOMAIN"
```

**Expect:** the script asks for the name of the stack before it replaces anything, and ends with "Restored." Compare at once, before anybody signs in: "Nothing is missing", which here means that every row and file is identical. Signing in with two factors works, and the file opens.

Then try damaged backups, while the site on server B runs:

```bash
python3 rehearse.py record restored.json
env -u RESTIC_REPOSITORY BACKUP_DIR=/srv/plain /opt/dockethall/scripts/backup-all.sh
cp -a /srv/plain/* /srv/damaged
dd if=/dev/urandom of=/srv/damaged/postgres.dump bs=1 count=64 seek=5000 conv=notrunc
/opt/dockethall/scripts/restore-server.sh /srv/damaged --keep-key
rm /srv/damaged/SHA256SUMS
truncate -s 50000 /srv/damaged/postgres.dump
/opt/dockethall/scripts/restore-server.sh /srv/damaged --keep-key
python3 rehearse.py compare restored.json
```

**Expect:** first "The backup is damaged.", then "The database in the backup could not be restored.", each followed by "Nothing was changed." and without a question. The comparison finds nothing missing.

## 8. Stop the database

Make a check at a monitoring service that alerts you when a call stays away for 15 minutes, and an address that receives messages. On server B:

```bash
echo 'HEALTH_PING_URL=https://monitoring.example.com/ping/your-check' >> /etc/dockethall/health.env
echo 'ALERT_WEBHOOK_URL=https://hooks.example.com/your-hook' >> /etc/dockethall/health.env
```

**Expect:** the monitor is called within five minutes. Then stop the database and wait:

```bash
docker service scale dockethall_db=0
```

**Expect:** `/var/log/dockethall/health.log` says "FAIL: service dockethall_db" within five minutes. The message "The health check failed" arrives within ten, at the second failure. The calls to the monitor stop, and it alerts you.

```bash
docker service scale dockethall_db=1
python3 rehearse.py check --url "https://$DOMAIN"
```

**Expect:** the check passes at the first try, and the message "The site is well again" arrives.

## 9. After the tag: the signature

Keep server B until the release is tagged and its images are published. Then let it take the release as a city's server does, from GitHub and with every check on:

```bash
git -C /opt/dockethall remote set-url origin https://github.com/DocketHall/DocketHall.git
grep '^DOCKETHALL_VERIFY_GIT_SIG=true' /etc/dockethall/upgrade.env
python3 rehearse.py upgrade --url "https://$DOMAIN" --expect succeeded
```

**Expect:** the log says "Using signed release" and the new tag. When the tag is on `NEW` itself, the message is "Already on the newest version." If it fails, tell the cities not to upgrade yet.

Delete both servers, the storage, the domain names and the test keys.

## Record

Open an issue named "Deployment rehearsal for vX.Y.Z" with this table, and close it when every step has passed. Open an issue for every fault and name it here. Repeat the steps that a fix touches.

```markdown
Date, by whom:
From commit:            To commit:
Workflow run:
Server A (provider, processor, system):
Server B (provider, processor, system):

| Step | Passed | What was different, and its issue |
| --- | --- | --- |
| 2. Installed; Let's Encrypt certificate; image signatures checked | | |
| 3. Upgraded; two-factor sign-in; file opens; nothing lost | | |
| 3. Email arrived; test payment recorded | | |
| 5. A version that cannot start was rolled back, API and web | | |
| 6. Every backup of the day is kept | | |
| 7. Restored onto an empty server; identical; two-factor sign-in; file opens | | |
| 7. Damaged backups refused; site unchanged | | |
| 8. Database stopped: message and monitor | | |
| 9. Signed release installed from GitHub (after the tag) | | |
```
