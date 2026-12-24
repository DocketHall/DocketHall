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
      <div className="u-display-flex u-justify-space-between u-items-flex-start u-gap-12px">
        <h2 ref={headingRef} tabIndex={-1} className="u-m-0 u-minw-0 u-overflow-wrap-anywhere">{selected.complaint_number}</h2>
        <button
          type="button"
          className="btn sm"
          onClick={() => onClose()}
        >
          Close
        </button>
      </div>

      <div
        className="u-bg-amber-50 u-border-1px-solid-amber-300 u-radius-6px u-p-10px u-fs-p8125rem"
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

      <div className="u-fs-p8125rem">
        <strong>Conduct Reported:</strong> {selected.conduct_description}
      </div>
    </>
  );
}
