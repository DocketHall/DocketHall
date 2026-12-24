---
slug: back-up-and-restore
title: Back up and restore
category: Administration
audience: admin
type: howto
sort_order: 235
routes: [preferences-backup]
---

Keep a copy of your city's records, and know that you can get them back.

## Who can do this

An administrator. On managed hosting, the provider looks after some of this.

## Before you start

- A safe place for backup files, away from the server. A full backup holds personal information and account data.
- For a restore test, a separate test installation.

## Steps

1. Open [**Backup & Restore**](/app/preferences-backup).
2. On the **Manual Backup & Restore** tab, select **Download Full Archive (.zip)**. Enter your password if asked. Store the file safely.
3. Set **Backup Reminder Interval (days, 0 = off)** and select **Save Reminder**.
4. On the **Scheduled Offsite (S3)** tab, check **Enable Scheduled Offsite Backups**, choose how often and where, and select **Save Offsite Policy**. Choose storage that is not on the same server.
5. Select **Run Offsite Backup Now** and check that it appears under **Recent Offsite Snapshots**.
6. Test a restore. On the test installation, open the same screen, choose your archive under **Restore from Archive (.zip)**, select **Restore Archive**, and confirm **Replace everything**.
7. Sign in to the test installation and open a few records and files.

## What happens next

A restore of a full archive replaces all data, including accounts and files, and signs everyone out. Sign in with an account from the backup.

Offsite snapshots do not include user accounts. Restoring one keeps the accounts that are on that installation. Keep full archives as well.

Restore uploads are limited to 512 MiB. For a larger city, use the server backup scripts. See [Install, upgrade and back up the server](operate-dockethall.md).

## How to undo it

A restore cannot be undone. Download a full archive first.

The **Record Retention** tab can delete old closed records for good. Check your city's retention schedule before you check **Enable Automated Retention Policy Enforcement** or select **Run Retention Cleanup Now**.

## If something goes wrong

- "Uploaded file is not a valid .zip archive" or "Checksum mismatch": the file is damaged. Use another copy.
- "Archive users.json must contain at least one active admin user": the backup has no working administrator. Use another backup.
- "This archive was made by an earlier version of DocketHall that this version cannot restore": nothing was changed. Use a backup made by this version.
- "Backup archive exceeds maximum upload size": use the server backup scripts.

## Related

- [Install, upgrade and back up the server](operate-dockethall.md)
- [Yearly and staff-turnover tasks](yearly-admin-tasks.md)
