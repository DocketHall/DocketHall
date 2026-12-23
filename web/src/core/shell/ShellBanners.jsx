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
import BusyButton from '../BusyButton.jsx';
import { downloadBackupArchive } from '../api.js';

export function SessionBanners({ headerHeight, sessionWarnMinutes, sessionExpired, extendingSession, handleExtendSession }) {
  return (
    <div className="session-banners" style={{ position: 'sticky', top: headerHeight, zIndex: 40 }}>
    {sessionWarnMinutes !== null && (
      <div
        className="banner show"
        role="alert"
        style={{ background: 'var(--cd-amber-50)', borderColor: 'var(--cd-amber-500)', color: 'var(--cd-amber-900)', marginBottom: '1rem' }}
      >
        <span>
          <strong>Session Expiring Soon:</strong> Your session will expire in about {sessionWarnMinutes} minute{sessionWarnMinutes === 1 ? '' : 's'}. Extend your session to avoid losing unsaved work.
        </span>
        <BusyButton
          type="button"
          className="btn sm primary"
          busy={extendingSession}
          onClick={handleExtendSession}
        >
          {extendingSession ? 'Extending…' : 'Stay Signed In'}
        </BusyButton>
      </div>
    )}

    {sessionExpired && (
      <div className="banner show" role="alert" style={{ background: 'var(--cd-amber-50)', borderColor: 'var(--cd-amber-500)', color: 'var(--cd-amber-900)', marginBottom: '1rem' }}>
        <span><strong>Your session has ended.</strong> Copy any unsaved text, then sign in again.</span>
        <a className="btn sm primary" href={`/?next=${encodeURIComponent(`${location.pathname}${location.search}`)}`}>Sign in</a>
      </div>
    )}
    </div>
  );
}

/** Warnings about this account and this installation. */
export function AccountBanners({ me, backupStatus, openPasswordDialog, refreshBackupBanner, showToast }) {
  return (
    <>
      {me?.is_default_password && (
        <div
          className="banner show"
          role="alert"
          style={{ background: 'var(--cd-red-50)', borderColor: 'var(--cd-red-400)', color: 'var(--cd-red-800)', marginBottom: '1rem' }}
        >
          <span>
            <strong>Security Warning:</strong> You are signed in with the default administrator password (<code>admin</code>). Please change your password immediately.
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
        <div className="banner show" role="alert" style={{ background: 'var(--cd-red-50)', borderColor: 'var(--cd-red-300)', color: 'var(--cd-red-800)', marginBottom: '1rem' }}>
          <span>
            {backupStatus.last_backup_at
              ? `Backup reminder: Last backup was ${backupStatus.days_since_backup} day(s) ago (interval: every ${backupStatus.reminder_days} days).`
              : `Backup reminder: No backup has been downloaded yet (interval: every ${backupStatus.reminder_days} days).`}
          </span>
          <button
            type="button"
            className="btn sm primary"
            onClick={() => downloadBackupArchive(refreshBackupBanner, showToast).catch(e => showToast(e.message, 'error'))}
          >
            Download Backup Now
          </button>
        </div>
      )}

    </>
  );
}
