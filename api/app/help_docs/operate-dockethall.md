---
slug: operate-dockethall
title: Install, upgrade and back up the server
category: Operators
audience: admin
type: howto
sort_order: 850
routes: [preferences-general, preferences-backup]
---

For the person who runs the server. The full instructions are in the [self-hosting guide](https://github.com/DocketHall/DocketHall/blob/main/docs/SELF_HOSTING.md); this page says which part to use.

## Who can do this

Someone with command-line and administrator access to the server.

## Before you start

- A server that meets the self-hosting guide's requirements.
- A domain name, if residents will use the site from the internet.
- A current backup, before you upgrade or change anything.

## Steps

1. Install. Choose the turnkey Ubuntu or Debian server, or Docker Swarm with `./scripts/deploy.sh`, as the self-hosting guide describes.
2. Find the first `admin` password in the place the guide gives, sign in, and change it.
3. Set the website address (`APP_BASE_URL`) and secure cookies (`COOKIE_SECURE`) as the guide describes.
4. Upgrade. Back up first. On a turnkey server, use the **System Updates** tab of [**General & Branding**](/app/preferences-general). Otherwise follow the guide.
5. Back up. Use [**Backup & Restore**](/app/preferences-backup), and also server backups stored off the server. Turnkey servers run nightly backups; set `RESTIC_REPOSITORY` to keep them elsewhere. A server backup fails when it cannot include the documents; the self-hosting guide explains what to do with an external S3 provider.
6. Check health with `./scripts/health-check.sh`.
   On a turnkey server, administrators are emailed when a nightly backup fails or the health check fails twice in a row. To be told also when the whole server is down, set `HEALTH_PING_URL` as the self-hosting guide describes.
7. Test a restore on a separate server: install DocketHall there, then run `./scripts/restore-server.sh latest`. The self-hosting guide has the details.

## What happens next

Nothing to do until the next upgrade or check.

## How to undo it

`./scripts/teardown.sh` stops the services and keeps the data. Adding `--purge --yes` deletes all data and cannot be undone. If it lists things that remain, the data is not all gone. If a new version does not start, the updater puts the previous one back. To undo an upgrade that did start, restore the backup made before it with `./scripts/restore-server.sh`.

## If something goes wrong

See [Troubleshoot the server](troubleshoot-the-server.md).

Newsletters, personal access tokens and the connection for outside AI programs (MCP) are experimental. They are hidden unless `ENABLE_EXPERIMENTAL_FEATURES` is set to `true` on the server. It is meant for testing only.

## Related

- [Back up and restore](back-up-and-restore.md)
- [Set up a new city](set-up-a-new-city.md)
