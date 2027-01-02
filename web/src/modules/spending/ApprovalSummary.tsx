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
import { formatDateOnly } from '../../core/format.js';
import type { SpendingApprovalDetailOut, SpendingApprovalOut } from '../../core/apiTypes/index.js';
import { limitWords } from './limitWords.js';
import ApprovalBadges from './ApprovalBadges.jsx';

/** What was approved and what is left. The server works out the amounts. */
export default function ApprovalSummary({ approval, headingRef, canManage, onStatus, onDelete }: {
  approval: SpendingApprovalDetailOut;
  headingRef: Ref<HTMLHeadingElement>;
  canManage: boolean;
  onStatus: (status: SpendingApprovalOut['status']) => void;
  onDelete: () => void;
}) {
  const open = approval.status === 'open';
  const facts = [
    ['Limit', limitWords(approval)],
    ['Spent', approval.percent === null ? approval.spent : `${approval.spent} (${approval.percent}%)`],
    ['Left', approval.left || '—'],
    ['Approved', formatDateOnly(approval.approved_on)],
    ['Account Code', approval.account_code || '—'],
    ['Last Day', formatDateOnly(approval.ends_on, '—')],
  ];
  return (
    <section className="card stack" aria-labelledby="spending-approval">
      <div className="head-row">
        <h1 id="spending-approval" ref={headingRef} tabIndex={-1} className="flush wrap-anywhere">{approval.purpose}</h1>
        <ApprovalBadges approval={approval} />
      </div>
      <p className="muted flush">{[approval.code, approval.vendor].filter(Boolean).join(' · ')}</p>
      <dl className="card-grid flush">
        {facts.map(([name, value]) => <div key={name}><dt className="muted small-text">{name}</dt><dd className="flush">{value}</dd></div>)}
      </dl>
      {canManage && (
        <div className="actions">
          <button type="button" className="btn" onClick={() => onStatus(open ? 'closed' : 'open')}>{open ? 'Close Approval' : 'Reopen Approval'}</button>
          {!approval.invoices.length && <button type="button" className="btn danger" onClick={onDelete}>Delete Approval</button>}
        </div>
      )}
    </section>
  );
}
