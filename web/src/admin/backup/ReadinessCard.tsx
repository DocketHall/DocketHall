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
import type { Readiness } from './types.js';

interface ReadinessCardProps {
  readiness: Readiness | null;
  readinessErr: string;
}

export default function ReadinessCard({ readiness, readinessErr }: ReadinessCardProps) {
  return (
    <div className="card flush">
      <h2>City Launch Readiness Checklist</h2>
      <p className="muted gap-below flush-top">
        Verify core configuration before sharing your public portal with residents.
      </p>
      {readinessErr ? (
        <p role="alert" className="error-msg">{readinessErr}</p>
      ) : !readiness ? (
        <LoadingSkeleton variant="table" label="Loading readiness checks…" />
      ) : (
        <div className="stack-md">
          {(readiness.checks || []).map((chk) => (
            <div key={chk.id} className="between panel gap-sm box-pad-sm">
              <div className="icon-row">
                <span className={`badge ${chk.done ? 'active' : chk.problem ? 'disabled' : 'draft'}`}>
                  {chk.done ? 'Done' : chk.problem ? 'Failing' : 'Pending'}
                </span>
                <span><strong>{chk.label}</strong>{chk.problem && <><br />{chk.problem}</>}</span>
              </div>
              {!chk.done && safeHttpUrl(chk.route) && (
                <a className="btn sm" aria-label={`${chk.problem ? 'Fix' : 'Configure'} ${chk.label}`} href={safeHttpUrl(chk.route)}>
                  {chk.problem ? 'Fix' : 'Configure'} <span aria-hidden="true">&rarr;</span>
                </a>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
