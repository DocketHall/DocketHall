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

import { useEffect, useState } from 'react';
import { useOpenRecord, useSetQuery } from '../../core/address.js';
import { hasPermission } from '../../core/api.js';
import CreatePanel from '../../core/CreatePanel.jsx';
import CsvLink from '../../core/CsvLink.jsx';
import FilterChips from '../../core/FilterChips.jsx';
import { useSettled } from '../../core/loaded.js';
import PageHeader from '../../core/PageHeader.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import { useToast } from '../../core/toast.jsx';
import type { UserPayload } from '../../core/types.js';
import { usePages } from '../../core/useApi.js';
import type { SpendingApprovalOut } from '../../core/apiTypes/index.js';
import ApprovalDetail from './ApprovalDetail.jsx';
import ApprovalForm from './ApprovalForm.jsx';
import ApprovalList from './ApprovalList.jsx';

const SHOWN = [
  { id: '', label: 'All' },
  { id: 'open', label: 'Open' },
  { id: 'near', label: 'Near the Limit' },
  { id: 'over', label: 'Over the Limit' },
  { id: 'closed', label: 'Closed' },
];

/** What a link, such as one from a decision of the council, fills in on the form for a new approval. */
function filledIn() {
  const query = new URLSearchParams(window.location.search);
  const named = (name: string, most: number) => (query.get(name) || '').slice(0, most);
  return { purpose: named('purpose', 300), decided_on: named('decided_on', 10), reference: named('reference', 300) };
}

/** What an empty list says when nothing was searched for. */
const NONE: Record<string, string> = { '': 'No approvals yet.', open: 'No approvals are open.' };

export default function SpendingPage({ me }: { me?: UserPayload | null }) {
  const showToast = useToast();
  const canManage = hasPermission(me, 'spending.manage');
  const [openId, open] = useOpenRecord('spending');
  const [show, setShow] = useState('open');
  const [typed, setTyped] = useState('');
  const words = useSettled(typed.trim(), 150);
  const [start] = useState(filledIn);
  const setQuery = useSetQuery();
  // It is in the form now. In the address it would fill in the next one too.
  useEffect(() => { if (start.purpose) setQuery({ purpose: '', decided_on: '', reference: '' }); }, [start, setQuery]);
  const query = String(new URLSearchParams({ show, q: words }));
  const list = usePages<SpendingApprovalOut>(openId ? null : `/api/spending/approvals?${query}`, 100, { keep: true });
  usePageTitle('Spending Approvals');

  if (openId) return <ApprovalDetail key={openId} id={openId} canManage={canManage} onClose={(saved) => open(null, { saved })} />;
  return (
    <div className="stack-lg">
      <PageHeader
        title="Spending Approvals"
        subtitle="What the council approved to spend, the invoices against it, and what is left. This is not accounting: it holds no funds and pays nobody."
        actions={<CsvLink className="btn" href={`/api/spending/approvals.csv?${query}`}>Export CSV</CsvLink>}
      />
      {canManage && (
        <CreatePanel label="+ Add Approval" startOpen={Boolean(start.purpose)}>
          <ApprovalForm start={start} onSaved={(made) => { showToast('Approval added', 'ok'); open(made.id, { saved: true }); }} />
        </CreatePanel>
      )}
      <div className="card cluster-tight">
        <input
          className="input field-md" maxLength={SEARCH_LENGTH} aria-label="Search approvals"
          placeholder="Search purpose, vendor, account or reference" value={typed} onChange={(e) => setTyped(e.target.value)}
        />
        <FilterChips label="Show approvals" choices={SHOWN} value={show} onChange={setShow} />
      </div>
      <ApprovalList list={list} empty={(!words && NONE[show]) || 'No approvals match.'} onOpen={(id) => open(id)} />
    </div>
  );
}
