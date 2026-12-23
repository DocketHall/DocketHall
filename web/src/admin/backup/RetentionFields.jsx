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

export default function RetentionFields({ policy, setPolicy }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '.65rem' }}>
      <div>
        <label htmlFor="backuprestorepage-closed-311-complaints-years" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Closed 311 / Complaints (Years)</label>
        <input id="backuprestorepage-closed-311-complaints-years"
          type="number"
          min={0}
          max={100}
          value={policy.retention_complaints_years}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retention_complaints_years: value })); }}
        />
      </div>
      <div>
        <label htmlFor="backuprestorepage-fulfilled-foia-requests-year" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Fulfilled FOIA Requests (Years)</label>
        <input id="backuprestorepage-fulfilled-foia-requests-year"
          type="number"
          min={0}
          max={100}
          value={policy.retention_foia_years}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retention_foia_years: value })); }}
        />
      </div>
      <div>
        <label htmlFor="backuprestorepage-audit-log-entries-years" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Audit Log Entries (Years)</label>
        <input id="backuprestorepage-audit-log-entries-years"
          type="number"
          min={0}
          max={100}
          value={policy.retention_audit_years}
          onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retention_audit_years: value })); }}
        />
      </div>
    </div>
  );
}
