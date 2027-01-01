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
import Tag from '../../../core/Tag.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import ErrorBoundary, { PartMissing } from '../../../core/ErrorBoundary.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import { formatDate } from '../../../core/api.js';
import { useAiReviews } from './useAiReviews.js';
import type { CheckType } from './useAiReviews.js';
import type { PermitDetail } from '../detailTypes.js';
import type { AiStateOut, PermitReviewOut } from '../../../core/apiTypes/index.js';

const MarkdownMessage = React.lazy(() => import('../../../core/MarkdownMessage.jsx'));

const CHECKS: Record<CheckType, { run: string; done: string; unchanged: string; hint: string }> = {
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

function CheckButton({ type, aiState, aiBusy, onRun }: {
  type: CheckType; aiState: AiStateOut; aiBusy: string; onRun: (type: CheckType) => void;
}) {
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

function Report({ rev }: { rev: PermitReviewOut }) {
  return (
    <div
      key={rev.id}
      className="surface box-pad small-text"
    >
      <div className="between">
        <Tag tone="info">
          {rev.check_type === 'completeness' ? 'Completeness Check' : 'City Code Check'}
        </Tag>
        <span className="muted fine-print">
          {formatDate(rev.created_at)} · by {rev.created_by || 'staff'}{rev.model ? ` · ${rev.model}` : ''}
        </span>
      </div>
      <ErrorBoundary fallback={<PartMissing />}>
        <Suspense fallback={<LoadingSkeleton variant="table" label="Loading report…" />}>
          <MarkdownMessage text={rev.report} />
        </Suspense>
      </ErrorBoundary>
    </div>
  );
}

export default function AiReviewSection({ permit }: { permit: PermitDetail }) {
  const { aiState, aiError, aiBusy, runCheck } = useAiReviews(permit);
  const { checks, reviews } = aiState;
  if (!aiState.enabled || (checks?.completeness === false && checks.code_check === false && !reviews.length)) return null;
  return (
    <div className="divided-section">
      <div className="between card-heading">
        <div>
          <h2>AI Permit Review (On-Demand)</h2>
          <div className="muted fine-print">
            Advisory only — AI may make mistakes or omit details. Always verify findings against the City Code.
          </div>
        </div>
        <div className="actions">
          {checks?.completeness !== false && (
            <CheckButton type="completeness" aiState={aiState} aiBusy={aiBusy} onRun={runCheck} />
          )}
          {checks?.code_check !== false && (
            <CheckButton type="code_check" aiState={aiState} aiBusy={aiBusy} onRun={runCheck} />
          )}
        </div>
      </div>
      {aiError && (
        <div
          role="alert"
          className="notice danger"
        >
          {aiError}
        </div>
      )}
      {reviews.length === 0 ? (
        <div className="muted">
          No AI evaluations saved on this permit yet. Click a button above to run one.
        </div>
      ) : (
        <div className="list-grid gap-above-sm">
          {reviews.map((rev) => <Report key={rev.id} rev={rev} />)}
        </div>
      )}
    </div>
  );
}
