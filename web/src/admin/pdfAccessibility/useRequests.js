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
import { fetchAllPages } from '../../core/fetchAllPages.js';

/** Residents' requests for accessible versions. */
export function useRequests({ loadAudit, showToast }) {
  const [requests, setRequests] = useState([]);
  const [requestsErr, setRequestsErr] = useState('');
  const [loadingReqs, setLoadingReqs] = useState(false);
  const [reqNoteById, setReqNoteById] = useState(/** @type {Record<string, string>} */ ({}));
  const requestsHeadingRef = useRef(null);

  const loadRequests = useCallback(async () => {
    setLoadingReqs(true);
    try {
      setRequests(await fetchAllPages('/api/pdf/remediation-requests', { rowsOf: (answer) => answer.items || [], firstPageBare: true }));
      setRequestsErr('');
    } catch (err) {
      setRequestsErr(err.message || 'Failed to load accessibility requests');
    } finally {
      setLoadingReqs(false);
    }
  }, []);

  async function updateRequestStatus(reqItem, nextStatus) {
    try {
      await api(`/api/pdf/remediation-requests/${reqItem.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: nextStatus,
          // Only an edited note is sent, so a status change alone never clears the stored one
          ...(reqItem.id in reqNoteById ? { resolution_note: reqNoteById[reqItem.id] } : {}),
        }),
      });
      setReqNoteById(({ [reqItem.id]: _sent, ...rest }) => rest);
      showToast(`Updated request #${reqItem.id} to ${nextStatus}`, 'ok');
      // The pressed button is removed with the status change, so keep focus nearby
      requestsHeadingRef.current?.focus();
      await loadRequests();
      await loadAudit();
    } catch (err) {
      showToast(err.message || 'Failed to update request', 'error');
    }
  }

  return { requests, requestsErr, loadingReqs, reqNoteById, setReqNoteById, requestsHeadingRef, loadRequests, updateRequestStatus };
}
