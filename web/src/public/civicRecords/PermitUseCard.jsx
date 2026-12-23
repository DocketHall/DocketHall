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
      style={{
        border: '1px solid var(--cd-border-interactive)',
        borderRadius: 16,
        padding: '1.15rem 1.25rem',
        background: 'var(--cd-white)',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        gap: '.75rem',
      }}
    >
      <div>
        {t?.name && (
          <span className="badge neutral" style={{ marginBottom: '.4rem', display: 'inline-block' }}>
            {t.name}
          </span>
        )}
        <h3 style={{ margin: '0 0 .3rem', fontSize: '1.02rem' }}>{u.name}</h3>
        {u.description && (
          <p className="muted" style={{ margin: '0 0 .5rem', fontSize: '.88rem', lineHeight: 1.45 }}>
            {u.description}
          </p>
        )}
        <p style={{ margin: 0, fontSize: '.88rem' }}>
          <strong>Bring:</strong> {reqDocs.length ? reqDocs.join(', ') : 'Application form only'}
        </p>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '.5rem', flexWrap: 'wrap', paddingTop: '.55rem', borderTop: '1px solid var(--cd-slate-100)' }}>
        <span style={{ fontSize: '.86rem', fontWeight: 600, color: 'var(--cd-slate-800)' }}>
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
