---
slug: troubleshoot-the-server
title: Troubleshoot the server
category: Operators
audience: admin
type: overview
sort_order: 855
---

First checks when the site is not working. Commands assume the default stack name, `dockethall`. See the [self-hosting guide](https://github.com/DocketHall/DocketHall/blob/main/docs/SELF_HOSTING.md) for more.

## First checks

| Check | Command |
| --- | --- |
| Are the services running? | `docker stack services dockethall` |
| What does the application log say? | `docker service logs -f dockethall_api` |
| Health, replicas and disk space | `./scripts/health-check.sh` |
| What happened during an upgrade? | Read `/var/log/dockethall/upgrade.log` (turnkey servers) |

## Common problems

| Problem | What to try |
| --- | --- |
| The site does not load | Check the services and the port (8080 unless changed) |
| Sign-in does not stick | Check the website address and secure cookie settings |
| Email links are wrong or missing | Set `APP_BASE_URL` |
| Data looks wrong after restoring a database dump | Restart the API |
| After a restore, two-factor codes are refused or files do not open | The encryption key or the owner of the files is wrong. Restore with `./scripts/restore-server.sh`, which sets both |
| The site is off after a failed upgrade | Run `./scripts/deploy.sh` in `/opt/dockethall`. It starts the last version that worked |
| The disk is full | Free space and check old backups |

Do not use `--purge` to fix a problem. It deletes all data.
