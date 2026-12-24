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
    <div className="u-fs-90 u-display-grid u-gap-45">
      <div className="u-display-flex u-gap-125 u-wrap-wrap u-items-center">
        <div><strong>Running Commit:</strong> <code>{info.current_commit}</code></div>
        <div><strong>Latest on GitHub:</strong> <code>{info.latest_commit}</code></div>
        <div>
          {info.update_available ? (
            <span className="badge u-bg-amber-100 u-text-amber-800">Update Available</span>
          ) : info.current_commit !== 'unknown' && info.latest_commit !== 'unknown' ? (
            <span className="badge active">Up to Date</span>
          ) : null}
        </div>
      </div>

      {info.github_error && (
        <div className="muted u-fs-82">GitHub check note: {info.github_error}</div>
      )}

      {info.upgrade_status && info.upgrade_status.state && info.upgrade_status.state !== 'idle' && (
        <div className="u-p-p55rem-p75rem u-bg-slate-50 u-border-1px-solid-slate-200 u-fs-84">
          <strong>Upgrade Status:</strong> {info.upgrade_status.state}
          {info.upgrade_status.message ? ` — ${info.upgrade_status.message}` : ''}
        </div>
      )}

      {info.upgrade_log && (
        <details>
          <summary className="u-cursor-pointer u-fs-82 u-text-blue-600">View Upgrade Log</summary>
          <pre tabIndex={0} aria-label="Upgrade log" className="u-mt-40 u-p-60 u-bg-slate-900 u-text-slate-200 u-radius-6px u-fs-76 u-scroll-x u-maxh-240px">
            {info.upgrade_log}
          </pre>
        </details>
      )}

      {Array.isArray(info.recent_commits) && info.recent_commits.length > 0 && (
        <details className="u-mt-25">
          <summary className="u-cursor-pointer u-fs-84 u-text-blue-600">
            Recent GitHub Commits ({info.repo})
          </summary>
          <ul className="u-m-p4rem-0-0-1p1rem u-p-0 u-fs-82 u-leading-1p55">
            {info.recent_commits.map((c) => (
              <li key={c.full_sha}>
                <code>{c.sha}</code> — {c.message}
              </li>
            ))}
          </ul>
        </details>
      )}

      {!info.upgrade_supported && (
        <div className="muted u-fs-80 u-mt-25">
          In-app 1-click upgrade activates automatically on VPS deployments installed via <code>scripts/install-vps.sh</code>.
        </div>
      )}
    </div>
  );
}
