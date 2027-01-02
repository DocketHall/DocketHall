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

import { useState } from 'react';
import { formatDateOnly, hasPermission } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import Field from '../../core/Field.jsx';
import FileInput from '../../core/FileInput.jsx';
import FilterChips from '../../core/FilterChips.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { LoadMore } from '../../core/LoadMore.jsx';
import { useSettled } from '../../core/loaded.js';
import PageHeader from '../../core/PageHeader.jsx';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import type { UserPayload } from '../../core/types.js';
import { usePages, useRows } from '../../core/useApi.js';
import { uploadFile } from '../../core/uploadFile.js';
import { counted } from '../../core/words.js';
import type { ClaimOut, ClaimsImportOut, SpendingApprovalOut } from '../../core/apiTypes/index.js';
import ClaimRow from './ClaimRow.jsx';

const SHOWN = [{ id: '', label: 'All' }, { id: 'not_counted', label: 'Without an Approval' }, { id: 'look', label: 'Look at These' }];

function ImportForm({ onImported }: { onImported: () => void }) {
  const [done, setDone] = useState<ClaimsImportOut | null>(null);
  const [round, setRound] = useState(0);
  const form = useAppForm({
    values: { file: null as File | null },
    blankAfter: true,
    send: ({ file }) => {
      setDone(null);
      if (!file) throw new Error('Choose the report first.');
      return uploadFile<ClaimsImportOut>('/api/spending/claims/import', file);
    },
    done: (result) => { setDone(result); setRound((n) => n + 1); onImported(); },
  });
  return (
    <div className="card">
      <Form of={form}>
        <Field label="Claims History Report (PDF)" hint="The Claims History report of CTAS, or a meeting packet that has it.">
          <FileInput key={round} kind="claims_report" onChange={(e) => form.set('file', e.target.files?.[0] || null)} />
        </Field>
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Reading…' : 'Import Claims'}</BusyButton>
      </Form>
      {done && (
        <div role="status">
          <p>
            {counted(done.added, 'claim')} added, {done.changed} changed, {done.unchanged} unchanged. The claims of {formatDateOnly(done.first_on)} to{' '}
            {formatDateOnly(done.last_on)} add up to {done.total}, without those that were voided.
          </p>
          {done.counted_differently.length > 0 && (
            <p className="notice warning">
              These claims have another amount than the invoice that counts them toward an approval: {done.counted_differently.join(', ')}. Delete that invoice and count the claim again.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** What the city was asked to pay, beside what the council approved. */
export default function ClaimsPage({ me }: { me?: UserPayload | null }) {
  const canManage = hasPermission(me, 'spending.manage');
  const [show, setShow] = useState('');
  const [typed, setTyped] = useState('');
  const words = useSettled(typed.trim(), 150);
  const list = usePages<ClaimOut>(`/api/spending/claims?${new URLSearchParams({ show, q: words })}`, 100, { keep: true });
  const approvals = useRows<SpendingApprovalOut>(canManage ? '/api/spending/approvals?show=open' : null);
  return (
    <div className="stack-lg">
      <PageHeader title="Claims" subtitle="What the city was asked to pay, from the report of your accounting program. Nothing is paid here." />
      {canManage && <ImportForm onImported={() => void list.reload()} />}
      <div className="card cluster-tight">
        <input
          className="input field-md" maxLength={SEARCH_LENGTH} aria-label="Search claims"
          placeholder="Search vendor, description, account or check" value={typed} onChange={(e) => setTyped(e.target.value)}
        />
        <FilterChips label="Show claims" choices={SHOWN} value={show} onChange={setShow} />
      </div>
      {list.error && <LoadError message={list.error} onRetry={list.reload} />}
      {list.loading && <LoadingSkeleton variant="table" label="Loading claims…" />}
      {!list.loading && !list.error && !list.items.length && <EmptyState>{words || show ? 'No claims match.' : 'No claims yet.'}</EmptyState>}
      {list.items.length > 0 && (
        <div className="card">
          <div className="scroll-x" role="region" aria-label="Claims (scrollable)" tabIndex={0}>
            <DataTable aria-label="Claims">
              <thead>
                <tr>
                  <th scope="col">Date</th><th scope="col">Claim</th><th scope="col">Vendor</th><th scope="col">Amount</th><th scope="col">Accounts</th>
                  <th scope="col">Approval</th>
                </tr>
              </thead>
              <tbody>
                {list.items.map((claim) => (
                  <ClaimRow key={claim.id} claim={claim} approvals={canManage ? approvals.data ?? [] : []} onCounted={() => void list.reload()} />
                ))}
              </tbody>
            </DataTable>
          </div>
          <LoadMore list={list} noun="claims" />
        </div>
      )}
    </div>
  );
}
