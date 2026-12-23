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

export default function CaseSummary({ selected, canViewPrivate, headingRef, onClose }) {
  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
        <h2 ref={headingRef} tabIndex={-1} style={{ margin: 0, minWidth: 0, overflowWrap: 'anywhere' }}>{selected.complaint_number}</h2>
        <button
          type="button"
          className="btn sm"
          onClick={() => onClose()}
        >
          Close
        </button>
      </div>

      <div
        style={{
          background: 'var(--cd-amber-50)',
          border: '1px solid var(--cd-amber-300)',
          borderRadius: 6,
          padding: 10,
          fontSize: '.8125rem',
        }}
      >
        <strong>Confidential Complainant Data (Never in Public Log):</strong>
        {!canViewPrivate ? (
          <div className="muted">
            Restricted — requires <code>complaints.view_private</code> permission.
          </div>
        ) : selected.is_anonymous ? (
          <div>Filed anonymously</div>
        ) : (
          <div>
            {selected.complainant_name || 'No name'} · {selected.complainant_email || 'No email'} ·{' '}
            {selected.complainant_phone || 'No phone'}
            {selected.complainant_address ? ` · ${selected.complainant_address}` : ''}
          </div>
        )}
      </div>

      <div style={{ fontSize: '.8125rem' }}>
        <strong>Conduct Reported:</strong> {selected.conduct_description}
      </div>
    </>
  );
}
