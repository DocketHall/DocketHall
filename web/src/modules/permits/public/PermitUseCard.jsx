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

const REQUIRED_DOCS = [
  ['requires_plans', 'Plans'],
  ['requires_survey', 'Site survey'],
  ['requires_coi', 'Certificate of insurance'],
];

export default function PermitUseCard({ u, type: t, onApply: handleApply }) {
  const reqDocs = REQUIRED_DOCS.filter(([key]) => u[key]).map(([, label]) => label);

  return (
    <article
      className="u-border-1px-solid-border-interactive u-radius-16px u-p-1p25rem-1p25rem u-bg-white u-display-flex u-dir-column u-justify-space-between u-gap-75"
    >
      <div>
        {t?.name && (
          <span className="badge neutral u-mb-50 u-display-inline-block">
            {t.name}
          </span>
        )}
        <h3 className="u-m-0-0-p25rem u-fs-100">{u.name}</h3>
        {u.description && (
          <p className="muted u-m-0-0-p5rem u-fs-90 u-leading-1p45">
            {u.description}
          </p>
        )}
        <p className="u-m-0 u-fs-90">
          <strong>Bring:</strong> {reqDocs.length ? reqDocs.join(', ') : 'Application form only'}
        </p>
      </div>
      <div className="u-display-flex u-items-center u-justify-space-between u-gap-50 u-wrap-wrap u-pt-50 u-border-top-1px-solid-slate-100">
        <span className="u-fs-85 u-fw-600 u-text-slate-800">
          {u.fee_amount || 'Fee assessed on review'}
        </span>
        <button
          type="button"
          className="btn sm pill primary"
          aria-label={`Apply Online for ${t?.name ? `${t.name} — ` : ''}${u.name}`}
          onClick={() => handleApply(u.permit_type_id, u.id)}
        >
          Apply Online
        </button>
      </div>
    </article>
  );
}
