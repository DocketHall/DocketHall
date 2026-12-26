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

import type { Ref } from 'react';
import type { Complaint } from '../types.js';

export default function CaseSummary({ selected, canViewPrivate, headingRef, onClose }: {
  selected: Complaint;
  canViewPrivate: boolean;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: () => void;
}) {
  return (
    <>
      <div className="head-row">
        <h2 ref={headingRef} tabIndex={-1} className="flush shrinkable wrap-anywhere">{selected.complaint_number}</h2>
        <button
          type="button"
          className="btn sm"
          onClick={() => onClose()}
        >
          Close
        </button>
      </div>

      <div
        className="box-warn box-pad small-text"
      >
        <strong>Confidential Complainant Data (Never in Public Log):</strong>
        {!canViewPrivate ? (
          <div className="muted">
            Only people with the permission “View Confidential Complainant Identity &amp; Private Data” can see this.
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

      <div className="small-text">
        <strong>Date Observed:</strong> {selected.date_observed || 'Not given'}
      </div>

      <div className="small-text">
        <strong>Conduct Reported:</strong> {selected.conduct_description}
      </div>
    </>
  );
}
