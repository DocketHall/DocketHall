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

const CARD = { padding: '.6rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: '8px' };
const VALUE = { fontWeight: 700, fontSize: '1.1rem' };

function Total({ label, color = undefined, children }) {
  return (
    <div style={CARD}>
      <div className="muted" style={{ fontSize: '.78rem' }}>{label}</div>
      <div style={color ? { ...VALUE, color } : VALUE}>{children}</div>
    </div>
  );
}

export default function AuditSummary({ auditSummary }) {
  return (
    <>
      <div
        style={{
          padding: '.5rem .75rem',
          marginBottom: '.75rem',
          borderRadius: '6px',
          background: 'var(--cd-slate-50)',
          border: '1px solid var(--cd-slate-200)',
          fontSize: '.85rem',
        }}
      >
        <strong>{auditSummary.active_needing_attention ?? 0}</strong> active files need attention &middot;{' '}
        <strong>{auditSummary.companions_approved ?? 0}</strong> web versions published &middot;{' '}
        <strong>{auditSummary.companions_stale ?? 0}</strong> out of date &middot;{' '}
        <strong>{auditSummary.archived_exempt ?? 0}</strong> exempt (archived) &middot;{' '}
        <strong>{auditSummary.open_requests ?? 0}</strong> open requests
      </div>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
          gap: '.65rem',
          marginBottom: '.85rem',
        }}
      >
        <Total label="Files checked">{auditSummary.total}</Total>
        <Total label="Average automatic score">{auditSummary.average_score == null ? '—' : `${auditSummary.average_score}%`}</Total>
        <Total label="Needs human review">{auditSummary.needs_review}</Total>
        <Total label="Needs Attention" color="var(--cd-amber-700)">{auditSummary.needs_attention}</Total>
        <Total label="Non-Compliant" color={auditSummary.non_compliant ? 'var(--cd-red-800)' : 'inherit'}>{auditSummary.non_compliant}</Total>
      </div>
    </>
  );
}
