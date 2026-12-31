/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useState } from 'react';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import { counted } from '../../../core/words.js';
import type { Thrown } from '../types.js';
import type { MailedBillsOut } from '../../../core/apiTypes/index.js';

/** Statements are bills too, and the ledger shows them. */
export const refreshStatements = () => refresh('/api/utilities', '/api/payments/bills');

/** Emails the statements that wait at `url`, of a batch or of one bill. */
export function useStatementEmail() {
  const showToast = useToast();
  return async (url: string) => {
    try {
      const { emailed } = await api<{ emailed: number }>(url, { method: 'POST' });
      showToast(`Emailed ${counted(emailed, 'statement')}`, 'ok');
    } catch (err) {
      showToast((err as Thrown).message || 'The statements were not emailed', 'error');
    }
    await refreshStatements();
  };
}

/** Mailing and emailing whole batches. Kept by the workspace, so that it still says how far it is after a look at another tab. */
export function useBatchSending() {
  const showToast = useToast();
  const sendEmails = useStatementEmail();
  const [mailingId, setMailingId] = useState('');
  const [progress, setProgress] = useState('');
  const [emailingId, setEmailingId] = useState('');

  async function mail(batchId: string) {
    setMailingId(batchId);
    try {
      // The server asks once, mails a limited number per request and reports how many are left. Sending that number back goes on without a new question.
      let sent = 0;
      let failed = 0;
      let remaining = 0;
      try {
        do {
          setProgress(sent ? `Mailing batch ${batchId}: ${sent} sent, ${remaining} to go…` : `Mailing batch ${batchId}…`);
          const res = await api<MailedBillsOut>(`/api/utilities/batches/${encodeURIComponent(batchId)}/mail${remaining ? `?remaining=${remaining}` : ''}`, { method: 'POST' });
          sent += res.sent_count || 0;
          failed += res.failed_count || 0;
          remaining = res.remaining_count || 0;
          if (res.failed_count || !res.sent_count) break;
        } while (remaining > 0);
      } catch (err) {
        throw new Error(`${(err as Thrown).message || 'Mail dispatch failed'}${sent ? ` (${counted(sent, 'statement was', 'statements were')} mailed first)` : ''}`);
      } finally {
        setProgress('');
        await refreshStatements();
      }
      showToast(
        `Mailed ${counted(sent, 'statement')}${failed ? ` (${failed} failed)` : ''}${remaining ? `; ${remaining} not sent yet. Send again to continue.` : ''}`,
        failed || remaining ? 'error' : 'ok',
      );
    } catch (err) {
      showToast((err as Thrown).message || 'Mail dispatch failed', 'error');
    } finally {
      setMailingId('');
    }
  }

  async function email(batchId: string) {
    setEmailingId(batchId);
    await sendEmails(`/api/utilities/batches/${encodeURIComponent(batchId)}/email`);
    setEmailingId('');
  }

  return { mailingId, progress, mail, emailingId, email };
}

export type BatchSending = ReturnType<typeof useBatchSending>;
