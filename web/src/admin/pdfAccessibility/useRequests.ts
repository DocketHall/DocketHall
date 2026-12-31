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

import { useCallback, useRef, useState } from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import type { RemediationRequest } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';
import { inWords } from '../../core/words.js';
import type { RemediationRequestOut, RemediationRequestPageOut } from '../../core/apiTypes/index.js';

const QUESTIONS: Partial<Record<string, { title: string; confirmLabel: string }>> = {
  fulfilled: { title: 'Mark this request fulfilled?', confirmLabel: 'Mark Fulfilled' },
  declined: { title: 'Decline this request?', confirmLabel: 'Decline Request' },
};

/** What the "ready" email links to, so staff can add what it lacks. */
function linkNote({ web_version_url: url }: RemediationRequest) {
  return url
    ? ' The email links to the published web version.'
    : ' No web version of this document is published, so the email has no link. A resolution note saying where to get the accessible copy is needed.';
}

/** A resolution note that is not saved yet, and what was saved when the person began to type. */
export interface TypedNote { text: string; was: string }

/** Residents' requests for accessible versions. */
export function useRequests({ reloadIfOpened, showToast }: { reloadIfOpened: () => Promise<void>; showToast: ShowToast }) {
  const [requests, setRequests] = useState<RemediationRequest[]>([]);
  const [requestsErr, setRequestsErr] = useState('');
  const [loadingReqs, setLoadingReqs] = useState(false);
  const [reqNoteById, setReqNoteById] = useState<Record<string, TypedNote>>({});
  const [requestResult, setRequestResult] = useState('');
  const requestsHeadingRef = useRef<HTMLHeadingElement>(null);

  const loadRequests = useCallback(async () => {
    setLoadingReqs(true);
    try {
      setRequests(await fetchAllPages('/api/pdf/remediation-requests', { rowsOf: (answer: RemediationRequestPageOut) => answer.items, firstPageBare: true }));
      setRequestsErr('');
    } catch (err) {
      setRequestsErr((err as Error).message || 'Failed to load accessibility requests');
    } finally {
      setLoadingReqs(false);
    }
  }, []);

  async function updateRequestStatus(reqItem: RemediationRequest, nextStatus: string) {
    const typed = reqNoteById[reqItem.id] as TypedNote | undefined;
    const question = QUESTIONS[nextStatus];
    if (question && !(await confirmAction({
      ...question,
      message: `Request #${reqItem.id}, "${reqItem.document_title}". `
        + (reqItem.requester_email
          ? `An email with the result and your resolution note goes to ${reqItem.requester_email} now.${nextStatus === 'fulfilled' ? linkNote(reqItem) : ''}`
          : `No email will be sent, because the person gave no email address.${reqItem.requester_phone ? ` Call ${reqItem.requester_phone}.` : ''}`),
      danger: nextStatus === 'declined',
    }))) return;
    setRequestResult('');
    try {
      const res = await api<RemediationRequestOut>(`/api/pdf/remediation-requests/${reqItem.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: nextStatus,
          // Only an edited note is sent, so a status change alone never clears the stored one
          ...(typed && { resolution_note: typed.text }),
        }),
        opened: typed && { resolution_note: typed.was },
      });
      setReqNoteById(({ [reqItem.id]: _sent, ...rest }) => rest);
      const emailed = res?.result_emailed ? `An email was sent to ${reqItem.requester_email}.` : 'No email was sent.';
      setRequestResult(`Request #${reqItem.id} is now: ${inWords('document_request_status', nextStatus)}.${question ? ` ${emailed}` : ''}`);
      // The pressed button is removed with the status change, so keep focus nearby
      requestsHeadingRef.current?.focus();
      await loadRequests();
      await reloadIfOpened();
    } catch (err) {
      showToast((err as Error).message || 'The request could not be updated', 'error');
    }
  }

  return { requests, requestsErr, loadingReqs, reqNoteById, setReqNoteById, requestResult, requestsHeadingRef, loadRequests, updateRequestStatus };
}
