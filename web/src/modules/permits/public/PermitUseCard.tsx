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

import Tag from '../../../core/Tag.jsx';
import React from 'react';
import type { PermitType, PermitUse } from '../detailTypes.js';

const REQUIRED_DOCS: ['requires_plans' | 'requires_survey' | 'requires_coi', string][] = [
  ['requires_plans', 'Plans'],
  ['requires_survey', 'Site survey'],
  ['requires_coi', 'Certificate of insurance'],
];

export default function PermitUseCard({ u, type: t, onApply: handleApply }: {
  u: PermitUse; type?: PermitType; onApply: (typeId: number, useId: number) => void;
}) {
  const ifContractor = t?.kind === 'annual_license' ? '' : ' (if a contractor does the work)';
  const reqDocs = REQUIRED_DOCS.filter(([key]) => u[key]).map(([key, label]) => (key === 'requires_coi' ? label + ifContractor : label))
    .concat((u.extra_documents || []).map((d) => (d.required ? d.name : `${d.name} (optional)`)));

  return (
    <article
      className="card stack flush"
    >
      <div>
        {t?.name && (
          <Tag className="gap-below-sm">
            {t.name}
          </Tag>
        )}
        <h3 className="panel-title">{u.name}</h3>
        {u.description && (
          <p className="muted small-text gap-below flush-top">
            {u.description}
          </p>
        )}
        <p className="small-text flush-top flush-bottom">
          <strong>Bring:</strong> {reqDocs.length ? reqDocs.join(', ') : 'Application form only'}
        </p>
      </div>
      <div className="cluster-between divided">
        <span className="item-title">
          {u.apply_fee_text}
        </span>
        {t?.comes_with_purchase ? (
          <a className="btn sm pill primary" href="/reserve" aria-label={`Reserve to get ${u.name}`}>Reserve a Spot</a>
        ) : (
          <button
            type="button"
            className="btn sm pill primary"
            aria-label={`Apply Online for ${t?.name ? `${t.name} — ` : ''}${u.name}`}
            onClick={() => handleApply(u.permit_type_id, u.id)}
          >
            Apply Online
          </button>
        )}
      </div>
    </article>
  );
}
