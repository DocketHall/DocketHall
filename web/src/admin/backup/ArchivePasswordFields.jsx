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

/** Whether offsite archives are encrypted, and the password for it. */
export default function ArchivePasswordFields({ policy, setPolicy }) {
  const saved = !!policy.has_archive_password;
  const on = !!policy.encrypt_archives;
  return (
    <div style={{ display: 'grid', gap: '.4rem' }}>
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontWeight: 600 }}>
        <input
          type="checkbox"
          checked={on}
          aria-describedby="bk-encrypt-help"
          onChange={(e) => { const { checked } = e.target; setPolicy((p) => ({ ...p, encrypt_archives: checked, archive_password: '' })); }}
        />
        Encrypt Offsite Backups
      </label>
      <p id="bk-encrypt-help" className={on ? 'muted' : ''} style={{ margin: 0, fontSize: '.84rem' }}>
        {on
          ? 'Keep the archive password somewhere other than this server. Nobody can open the backups without it, and it cannot be recovered. A new password applies to later backups only.'
          : 'Not encrypted: anyone who can read the bucket can read the backups, including names, addresses and confidential records.'}
      </p>
      {on && (
        <div style={{ maxWidth: '260px' }}>
          <label htmlFor="bk-archive-pw" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>
            Archive Password (at least 12 characters) {saved ? '(saved)' : ''}
          </label>
          <input
            id="bk-archive-pw"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={256}
            required={!saved}
            placeholder={saved ? '••••••••' : ''}
            value={policy.archive_password}
            onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, archive_password: value })); }}
          />
        </div>
      )}
    </div>
  );
}
