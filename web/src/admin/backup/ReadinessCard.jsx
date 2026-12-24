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
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';

export default function ReadinessCard({ readiness, readinessErr }) {
  return (
    <div className="card u-mb-0">
      <h2 className="u-mt-0">City Launch Readiness Checklist</h2>
      <p className="muted u-mt-0">
        Verify core configuration before sharing your public portal with residents.
      </p>
      {readinessErr ? (
        <p role="alert" className="error-msg">{readinessErr}</p>
      ) : !readiness ? (
        <LoadingSkeleton variant="table" label="Loading readiness checks…" />
      ) : (
        <div className="u-display-grid u-gap-50">
          {(readiness.checks || []).map((chk) => (
            <div key={chk.id} className="between u-p-p55rem-p75rem u-border-1px-solid-slate-200 u-radius-6px u-gap-50">
              <div className="u-display-flex u-items-center u-gap-55">
                <span className={`badge ${chk.done ? 'active' : 'draft'}`}>{chk.done ? 'Done' : 'Pending'}</span>
                <strong>{chk.label}</strong>
              </div>
              {!chk.done && safeHttpUrl(chk.route) && (
                <a className="btn sm" aria-label={`Configure ${chk.label}`} href={safeHttpUrl(chk.route)}>
                  Configure <span aria-hidden="true">&rarr;</span>
                </a>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
