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
   Leave **Encrypt Offsite Backups** checked and enter an **Archive Password** of at least 12 characters, then the same password under **Confirm Archive Password**. Without encryption, anyone who can read the storage can read the backups.
5. Select **Run Offsite Backup Now** and check that it appears under **Recent Offsite Snapshots**.
6. Test a restore. On the test installation, open the same screen, choose your archive under **Restore from Archive (.zip)**, select **Restore Archive**, and confirm **Replace Everything**.
7. Sign in to the test installation and open a few records and files.

## What happens next

A restore of a full archive replaces all data, including accounts and files, and signs everyone out. Sign in with an account from the backup.

Backups hold no passwords for outside services, no service keys and no two-factor settings. A restore keeps the ones the server already has, as long as the account, address and other connection settings in the backup are the same as the server's. An account keeps its two-factor sign-in when its username and email match.

Anything the restore could not keep is listed on the screen under **Set these up again.** On a new server, that is all of them:

1. Sign in, open [**Email & Integrations**](/app/integrations), and enter each password or key again. A service stays off until you do; check that it is turned on.
2. For offsite backups, enter the storage keys and **Archive Password** on the **Scheduled Offsite (S3)** tab.
3. Ask each administrator listed to turn on two-factor sign-in again, on the **Two-Factor Sign-In** tab under [**Manage Users**](/app/users). Until then they sign in with their password alone.

If the archive was made without some stored files, the screen says so after the restore and lists them. Keep the old system and its backups until you have those files.

A backup made by an older version may hold two names or numbers that differ only in capitals, such as parcels R-12 and r-12. A restore changes them as the update did: parcels with one ID are joined, and any other later name gets a number after it, such as "Town Hall (2)". The Audit Log lists each change.

Encrypted snapshots end in `.zip.enc`. Keep the archive password in a password manager, not only on this server: without it nobody can open them. To restore one, choose the file and enter the password under **Archive Password (if encrypted)**. After you change the password, older snapshots still need the old one. **Download Full Archive (.zip)** is never encrypted.

Offsite snapshots do not include user accounts or the addresses people saved under **My Account**. Restoring one keeps the accounts that are on that installation. Keep full archives as well.

Restore uploads are limited to 512 MiB. For a larger city, use the server backups and `./scripts/restore-server.sh`. See [Install, upgrade and back up the server](operate-dockethall.md).

## How to undo it

A restore cannot be undone. Download a full archive first.

On the **Storage & Files** tab, **Purge Orphaned** first shows how many files it deletes and their size. Deleting a file that something still uses needs a written reason, which is kept in the audit log.

The **Record Retention** tab can delete old closed records for good. Check your city's retention schedule before you check **Enable Automated Retention Policy Enforcement** or select **Run Retention Cleanup Now**. Both first show how many records are old enough to be deleted now, and delete nothing until you confirm.

## If something goes wrong

- "Uploaded file is not a valid .zip archive" or "Checksum mismatch": the file is damaged. Use another copy.
- "Archive users.json must contain at least one active admin user": the backup has no working administrator. Use another backup.
- "This archive was made by an earlier version of DocketHall that this version cannot restore": nothing was changed. Use a backup made by this version.
- "Wrong archive password, or the file is damaged": use the password that was set when the snapshot was made.
- An offsite backup fails: administrators see "The offsite backup is failing" in [**Action Items**](/app/action-items) until a later copy works. "AccessDenied" means the storage key may not do what is named after it, such as PutObject (adding a file) or ListObjectsV2 (listing files). Give the key that permission in your storage service.
- "Older copies could not be deleted": the new copy is saved. Let the key list and delete files, or delete old copies in your storage service.
- "Offsite backups are set to be encrypted, but no archive password is saved": a restore does not bring the password back. Enter it on the **Scheduled Offsite (S3)** tab.
- "The file must be 512 MB or smaller" or "Backup archive exceeds maximum uncompressed size": use the server backup scripts.
- "Not deleted, and still in storage", after **Purge Orphaned** on the **Storage & Files** tab: the other files were deleted. Select **Purge Orphaned** again. If it fails again, have your server administrator check the server log.

- **Files Waiting to Be Deleted** on the **Storage & Files** tab: a record was deleted, but storage would not delete its file. DocketHall tries again by itself. If a file stays there for more than a day, have your server administrator check the storage.
- **The latest backup may not restore fully**: some stored files could not be read or listed. Fix the storage, then make a new backup.

## Related

- [Install, upgrade and back up the server](operate-dockethall.md)
- [Yearly and staff-turnover tasks](yearly-admin-tasks.md)
