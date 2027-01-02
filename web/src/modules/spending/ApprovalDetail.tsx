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

import { api } from '../../core/api.js';
import CreatePanel from '../../core/CreatePanel.jsx';
import { refresh } from '../../core/loaded.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import type { ApiError } from '../../core/http.js';
import type { SpendingApprovalDetailOut } from '../../core/apiTypes/index.js';
import ApprovalForm from './ApprovalForm.jsx';
import ApprovalSummary from './ApprovalSummary.jsx';
import InvoicesCard from './InvoicesCard.jsx';
import LimitDecisions from './LimitDecisions.jsx';

export default function ApprovalDetail({ id, canManage, onClose }: { id: number; canManage: boolean; onClose: (saved?: boolean) => void }) {
  const showToast = useToast();
  const keepRef = useKeepFocus();
  const address = `/api/spending/approvals/${id}`;
  const { data: approval, error, failure, reload } = useApi<SpendingApprovalDetailOut>(address);
  const headingRef = useViewFocus(approval?.id, { focusOnMount: true });
  usePageTitle(approval?.purpose || 'Spending Approvals');

  /** Each asks first on the server where it has to. */
  async function change(path: string, request: { method: string; body?: string }, said: string, after?: () => void) {
    try {
      await api(path, request);
      showToast(said, 'ok');
      after?.();
      await refresh('/api/spending');
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  }

  const canChange = canManage && approval?.status === 'open';

  return (
    <div ref={keepRef} className="stack-lg">
      <div><button type="button" className="btn" onClick={() => onClose()}>&larr; Back to Spending Approvals</button></div>
      {(failure as ApiError | null)?.status === 404 ? <NotFoundNote what="approval" /> : error && <LoadError message={error} onRetry={reload} />}
      {!approval ? !error && <LoadingSkeleton label="Loading the approval…" /> : (
        <>
          <ApprovalSummary
            approval={approval} headingRef={headingRef} canManage={canManage}
            onStatus={(status) => change(address, { method: 'PATCH', body: JSON.stringify({ status }) }, status === 'closed' ? 'Approval closed' : 'Approval reopened')}
            onDelete={() => change(address, { method: 'DELETE' }, 'Approval deleted', () => onClose(true))}
          />
          <InvoicesCard
            approval={approval} canChange={canChange}
            onDelete={(invoiceId) => change(`${address}/invoices/${invoiceId}`, { method: 'DELETE' }, 'Invoice deleted')}
          />
          <LimitDecisions approval={approval} canChange={canChange} />
          {canManage && (
            <CreatePanel label="Edit Details">
              <ApprovalForm approval={approval} onSaved={() => showToast('Details saved', 'ok')} />
            </CreatePanel>
          )}
        </>
      )}
    </div>
  );
}
