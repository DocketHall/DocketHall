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
import { safeHttpUrl, isExternalHttpUrl } from '../../../core/safeUrl.js';

/** The city's own notes on applying and paying, above the permit search. */
export default function PermitInstructions({ settings: s }) {
  return (
    <>
      {(s.general_instructions || s.required_documents_note || s.fee_schedule_url || s.payment_instructions || s.payment_url) && (
        <div className="card">
          {s.general_instructions && (
            <>
              <h2 style={{ marginTop: 0 }}>General Instructions</h2>
              <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: '0 0 1rem', lineHeight: 1.5 }}>{s.general_instructions}</pre>
            </>
          )}
          {s.required_documents_note && (
            <>
              <h3>Required Documents</h3>
              <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: '0 0 1rem', lineHeight: 1.5 }}>{s.required_documents_note}</pre>
            </>
          )}
          {(s.fee_schedule_url || s.payment_instructions || s.payment_url) && (
            <div>
              <h3>Permit Payment &amp; Fee Schedule</h3>
              {s.payment_instructions && <p className="muted" style={{ marginTop: 0 }}>{s.payment_instructions}</p>}
              <div className="actions">
                {isExternalHttpUrl(s.payment_url) && (
                  <a className="btn sm primary" href={safeHttpUrl(s.payment_url)} target="_blank" rel="noreferrer">Online Payment<span className="sr-only"> (opens in new tab)</span></a>
                )}
                {safeHttpUrl(s.fee_schedule_url) && (
                  <a className="btn sm" href={safeHttpUrl(s.fee_schedule_url)} target="_blank" rel="noreferrer">{s.fee_schedule_label || 'Fee Schedule'}<span className="sr-only"> (opens in new tab)</span></a>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}
