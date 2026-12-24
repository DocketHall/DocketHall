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
    <div className="adm-stack adm-small">
      <div className="cluster-section">
        <div><strong>Running Commit:</strong> <code>{info.current_commit}</code></div>
        <div><strong>Latest on GitHub:</strong> <code>{info.latest_commit}</code></div>
        <div>
          {info.update_available ? (
            <span className="badge tone-warn">Update Available</span>
          ) : info.current_commit !== 'unknown' && info.latest_commit !== 'unknown' ? (
            <span className="badge active">Up to Date</span>
          ) : null}
        </div>
      </div>

      {info.github_error && (
        <div className="muted adm-small">GitHub check note: {info.github_error}</div>
      )}

      {info.upgrade_status && info.upgrade_status.state && info.upgrade_status.state !== 'idle' && (
        <div className="surface adm-box adm-small">
          <strong>Upgrade Status:</strong> {info.upgrade_status.state}
          {info.upgrade_status.message ? ` — ${info.upgrade_status.message}` : ''}
        </div>
      )}

      {info.upgrade_log && (
        <details>
          <summary className="adm-disclosure">View Upgrade Log</summary>
          <pre tabIndex={0} aria-label="Upgrade log" className="adm-log scroll-x">
            {info.upgrade_log}
          </pre>
        </details>
      )}

      {Array.isArray(info.recent_commits) && info.recent_commits.length > 0 && (
        <details>
          <summary className="adm-disclosure">
            Recent GitHub Commits ({info.repo})
          </summary>
          <ul className="adm-list adm-small">
            {info.recent_commits.map((c) => (
              <li key={c.full_sha}>
                <code>{c.sha}</code> — {c.message}
              </li>
            ))}
          </ul>
        </details>
      )}

      {!info.upgrade_supported && (
        <div className="muted help-text">
          In-app 1-click upgrade activates automatically on VPS deployments installed via <code>scripts/install-vps.sh</code>.
        </div>
      )}
    </div>
  );
}
