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
import AuditRow from './AuditRow.jsx';
import type { AuditView } from './useAuditActions.js';

export default function AuditResults(props: AuditView) {
  const { auditItems, loadingAudit, auditErr, auditSummary } = props;
  if (auditItems.length === 0) {
    if (loadingAudit || auditErr) return null;
    return <p className="muted flush">{auditSummary?.has_more ? 'No match in the PDFs checked so far.' : 'No stored PDFs match the current filter.'}</p>;
  }
  return (
    <div role="region" aria-label="PDF accessibility audit results" tabIndex={0} className="scroll-x">
      <table aria-label="PDF accessibility audit results" className="table responsive-cards">
        <thead>
          <tr>
            <th scope="col">Select</th>
            <th scope="col">Document</th>
            <th scope="col">Module</th>
            <th scope="col">Triage</th>
            <th scope="col">Automatic checks</th>
            <th scope="col">Findings</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {auditItems.map((it) => <AuditRow key={`${it.source_type}:${it.source_id}`} {...props} it={it} />)}
        </tbody>
      </table>
    </div>
  );
}
