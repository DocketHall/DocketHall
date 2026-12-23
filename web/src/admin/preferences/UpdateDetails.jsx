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

export default function UpdateDetails({ info }) {
  return (
    <div style={{ fontSize: '.9rem', display: 'grid', gap: '.45rem' }}>
      <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <div><strong>Running Commit:</strong> <code>{info.current_commit}</code></div>
        <div><strong>Latest on GitHub:</strong> <code>{info.latest_commit}</code></div>
        <div>
          {info.update_available ? (
            <span className="badge" style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>Update Available</span>
          ) : info.current_commit !== 'unknown' && info.latest_commit !== 'unknown' ? (
            <span className="badge active">Up to Date</span>
          ) : null}
        </div>
      </div>

      {info.github_error && (
        <div className="muted" style={{ fontSize: '.82rem' }}>GitHub check note: {info.github_error}</div>
      )}

      {info.upgrade_status && info.upgrade_status.state && info.upgrade_status.state !== 'idle' && (
        <div style={{ padding: '.55rem .75rem', borderRadius: 6, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', fontSize: '.84rem' }}>
          <strong>Upgrade Status:</strong> {info.upgrade_status.state}
          {info.upgrade_status.message ? ` — ${info.upgrade_status.message}` : ''}
        </div>
      )}

      {info.upgrade_log && (
        <details>
          <summary style={{ cursor: 'pointer', fontSize: '.82rem', color: 'var(--cd-blue-600)' }}>View Upgrade Log</summary>
          <pre tabIndex={0} aria-label="Upgrade log" style={{ marginTop: '.4rem', padding: '.6rem', background: 'var(--cd-slate-900)', color: 'var(--cd-slate-200)', borderRadius: 6, fontSize: '.76rem', overflowX: 'auto', maxHeight: 240 }}>
            {info.upgrade_log}
          </pre>
        </details>
      )}

      {Array.isArray(info.recent_commits) && info.recent_commits.length > 0 && (
        <details style={{ marginTop: '.25rem' }}>
          <summary style={{ cursor: 'pointer', fontSize: '.84rem', color: 'var(--cd-blue-600)' }}>
            Recent GitHub Commits ({info.repo})
          </summary>
          <ul style={{ margin: '.4rem 0 0 1.1rem', padding: 0, fontSize: '.82rem', lineHeight: 1.55 }}>
            {info.recent_commits.map((c) => (
              <li key={c.full_sha}>
                <code>{c.sha}</code> — {c.message}
              </li>
            ))}
          </ul>
        </details>
      )}

      {!info.upgrade_supported && (
        <div className="muted" style={{ fontSize: '.8rem', marginTop: '.25rem' }}>
          In-app 1-click upgrade activates automatically on VPS deployments installed via <code>scripts/install-vps.sh</code>.
        </div>
      )}
    </div>
  );
}
