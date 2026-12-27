/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React from 'react';
import type { BackupStatus, SessionUser } from '../componentTypes.js';
import type { ShowToast } from '../toast.jsx';
import BusyButton from '../BusyButton.jsx';
import { downloadBackupArchive } from '../api.js';
import { isAdministrator } from '../roles.js';
import { useSiteAddressMissing } from '../mailStatus.js';
import { counted } from '../words.js';

interface SessionBannersProps {
  headerHeight: number;
  sessionWarnMinutes: number | null;
  sessionCapped: boolean;
  sessionExpired: boolean;
  extendingSession: boolean;
  handleExtendSession: () => void;
}

interface AccountBannersProps {
  me?: SessionUser | null;
  backupStatus: BackupStatus;
  openPasswordDialog: () => void;
  refreshBackupBanner: () => void;
  showToast: ShowToast;
}

export function SessionBanners({ headerHeight, sessionWarnMinutes, sessionCapped, sessionExpired, extendingSession, handleExtendSession }: SessionBannersProps) {
  return (
    <div className="session-banners" style={{ position: 'sticky', top: headerHeight, zIndex: 40 }}>
    {sessionWarnMinutes !== null && (
      <div
        className="banner show tone-warn box-warn"
        role="alert"
      >
        <span>
          <strong>Session Expiring Soon:</strong> Your session will expire in about {counted(sessionWarnMinutes, 'minute')}.{' '}
          {sessionCapped
            ? 'It is about to reach its maximum length and cannot be extended. Save your work now. To continue afterward, sign in again.'
            : 'Extend your session to avoid losing unsaved work.'}
        </span>
        {!sessionCapped && (
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={extendingSession}
            onClick={handleExtendSession}
          >
            {extendingSession ? 'Extending…' : 'Stay Signed In'}
          </BusyButton>
        )}
      </div>
    )}

    {sessionExpired && (
      <div className="banner show tone-warn box-warn" role="alert">
        <span><strong>Your session has ended.</strong> Copy any unsaved text, then sign in again.</span>
        <a className="btn sm primary" href={`/?next=${encodeURIComponent(`${location.pathname}${location.search}`)}`}>Sign in</a>
      </div>
    )}
    </div>
  );
}

/** Warnings about this account and this installation. */
export function AccountBanners({ me, backupStatus, openPasswordDialog, refreshBackupBanner, showToast }: AccountBannersProps) {
  const siteAddressMissing = useSiteAddressMissing(isAdministrator(me));
  return (
    <>
      {siteAddressMissing && (
        <div className="banner show tone-error box-error" role="alert">
          <span>
            <strong>Website address not set:</strong> Emails go out without links, and password resets cannot be sent. Set <code>APP_BASE_URL</code> on the server.
          </span>
          <a className="btn sm" href="/app/help/set-up-outgoing-email">How to Set It</a>
        </div>
      )}

      {me?.is_default_password && (
        <div
          className="banner show tone-error box-error"
          role="alert"
        >
          <span>
            <strong>Security Warning:</strong> This account still has its first password. Please choose your own.
          </span>
          <button
            type="button"
            className="btn sm danger"
            onClick={openPasswordDialog}
          >
            Change Password Now
          </button>
        </div>
      )}

      {backupStatus.overdue && me?.can_manage_infra && (
        <div className="banner show tone-error box-error" role="alert">
          <span>
            {backupStatus.last_backup_at
              ? `Backup reminder: Last backup was ${counted(backupStatus.days_since_backup ?? 0, 'day')} ago (interval: every ${counted(backupStatus.reminder_days ?? 0, 'day')}).`
              : `Backup reminder: No backup has been downloaded yet (interval: every ${backupStatus.reminder_days} days).`}
          </span>
          <button
            type="button"
            className="btn sm primary"
            onClick={() => downloadBackupArchive(refreshBackupBanner, showToast).catch((e: Error) => showToast(e.message, 'error'))}
          >
            Download Backup Now
          </button>
        </div>
      )}

    </>
  );
}
