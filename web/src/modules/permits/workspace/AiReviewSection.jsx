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


import React, { Suspense } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import { formatDate } from '../../../core/api.js';
const MarkdownMessage = React.lazy(() => import('../../../core/MarkdownMessage.jsx'));

const CHECKS = {
  completeness: {
    run: 'Run Completeness Check',
    done: 'Completeness Check (Up to Date)',
    unchanged: 'Permit has not changed since the last completeness check',
    hint: 'Run AI completeness check and save to this permit',
  },
  code_check: {
    run: 'Run City Code Check',
    done: 'City Code Check (Up to Date)',
    unchanged: 'Permit has not changed since the last City Code check',
    hint: 'Evaluate substantive City Code compliance and save to this permit',
  },
};

function CheckButton({ type, aiState, aiBusy, onRun }) {
  const text = CHECKS[type];
  const upToDate = aiState.up_to_date?.[type];
  let title = upToDate ? text.unchanged : text.hint;
  if (!aiState.configured) title = 'Add an AI key under Email & Integrations first';
  let label = upToDate ? text.done : text.run;
  if (aiBusy === type) label = 'Evaluating…';
  return (
    <BusyButton
      type="button"
      className="btn sm"
      busy={!!aiBusy || !aiState.configured || !!upToDate}
      onClick={() => onRun(type)}
      title={title}
    >
      {label}
    </BusyButton>
  );
}

function Report({ rev }) {
  return (
    <div
      key={rev.id}
      style={{
        background: '#f8fafc',
        border: '1px solid #e2e8f0',
        borderRadius: '8px',
        padding: '.75rem .9rem',
        fontSize: '.88rem',
      }}
    >
      <div className="between" style={{ marginBottom: '.4rem', flexWrap: 'wrap', gap: '.4rem' }}>
        <span className="badge" style={{ background: '#f5f3ff', color: '#6d28d9' }}>
          {rev.check_type === 'completeness' ? 'Completeness Check' : 'City Code Check'}
        </span>
        <span className="muted" style={{ fontSize: '.78rem' }}>
          {formatDate(rev.created_at)} · by {rev.created_by || 'staff'}{rev.model ? ` · ${rev.model}` : ''}
        </span>
      </div>
      <Suspense fallback={<LoadingSkeleton variant="table" label="Loading report…" />}>
        <MarkdownMessage text={rev.report} />
      </Suspense>
    </div>
  );
}

export default function AiReviewSection({ aiState, aiBusy, aiError, runAiEvaluation }) {
  return (
    <div style={{ marginTop: '1.25rem', borderTop: '1px solid #e2e8f0', paddingTop: '1rem' }}>
      <div className="between" style={{ marginBottom: '.5rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '1rem' }}>AI Permit Review (On-Demand)</h2>
          <div className="muted" style={{ fontSize: '.8rem', marginTop: '.15rem' }}>
            Advisory only — AI may make mistakes or omit details. Always verify findings against the City Code.
          </div>
        </div>
        <div className="actions">
          {aiState.checks?.completeness !== false && (
            <CheckButton type="completeness" aiState={aiState} aiBusy={aiBusy} onRun={runAiEvaluation} />
          )}
          {aiState.checks?.code_check !== false && (
            <CheckButton type="code_check" aiState={aiState} aiBusy={aiBusy} onRun={runAiEvaluation} />
          )}
        </div>
      </div>
      {aiError && (
        <div
          role="alert"
          style={{
            background: '#fef2f2',
            border: '1px solid #fecaca',
            color: '#991b1b',
            borderRadius: '6px',
            padding: '.5rem .75rem',
            fontSize: '.85rem',
            marginBottom: '.6rem',
          }}
        >
          {aiError}
        </div>
      )}
      {aiState.reviews.length === 0 ? (
        <div className="muted" style={{ fontSize: '.85rem' }}>
          No AI evaluations saved on this permit yet. Click a button above to run one.
        </div>
      ) : (
        <div style={{ display: 'grid', gap: '.65rem', marginTop: '.6rem' }}>
          {aiState.reviews.map((rev) => <Report key={rev.id} rev={rev} />)}
        </div>
      )}
    </div>
  );
}
