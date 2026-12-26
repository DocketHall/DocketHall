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

import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { confirmAction } from '../ConfirmDialog.jsx';
import { ApiError, api } from '../api.js';
import { centsToAmount } from '../billPayments.js';
import { useToast } from '../toast.jsx';
import { BILL_TYPE_LABELS } from './constants.js';
import type { Ledger } from './constants.js';
import type { ImportChangesWaiting } from '../componentTypes.js';
import type { JsonAnswer } from '../types.js';
import { mailIsSetUp } from '../mailStatus.js';

/** CSV import and late fees. Held by the page so that results survive a change of tab. */
export function useBillTools({ ledger, loadBills }: { ledger: Ledger; loadBills: () => unknown }) {
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  const showToast = useToast();
  const [sendImportEmails, setSendImportEmails] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importErrors, setImportErrors] = useState<JsonAnswer[]>([]);
  const [lateFeeType, setLateFeeType] = useState(hasTypeChoice ? '' : allTypes);
  const [lateFeeFlat, setLateFeeFlat] = useState('10.00');
  const [lateFeeEmails, setLateFeeEmails] = useState(false);
  const [applyingLateFees, setApplyingLateFees] = useState(false);
  const csvRef = useRef<HTMLInputElement>(null);

  const [importError, setImportError] = useState<unknown>(null);
  const [importChanges, setImportChanges] = useState<ImportChangesWaiting | null>(null);
  const importFile = async (confirm: string) => {
    setImportError(null);
    const file = csvRef.current?.files?.[0];
    if (!file) return;
    setImporting(true);
    setImportErrors([]);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('send_emails', String(sendImportEmails));
      if (confirm) fd.append('confirm', confirm);
      const res = await api('/api/payments/bills/import-csv', { method: 'POST', body: fd });
      setImportChanges(null);
      const failed = res.errors || [];
      setImportErrors(failed);
      showToast(
        `Imported CSV: ${res.created} created, ${res.updated} updated, ${res.emailed} emailed${failed.length ? `, ${failed.length} not imported` : ''}`,
        failed.length ? 'error' : 'ok',
      );
      if (csvRef.current) csvRef.current.value = '';
      await loadBills();
    } catch (err) {
      const waiting = err instanceof ApiError && err.status === 409 ? err.detail as ImportChangesWaiting | null : null;
      setImportChanges(waiting?.changes ? waiting : null);
      if (!waiting?.changes) setImportError(err);
    } finally {
      setImporting(false);
    }
  };
  const handleImportCsv = (e: FormEvent) => {
    e.preventDefault();
    void importFile('');
  };
  const confirmImport = () => { void importFile(importChanges?.confirm ?? ''); };
  const cancelImport = () => {
    setImportChanges(null);
    csvRef.current?.focus();
  };

  const [lateFeeError, setLateFeeError] = useState<unknown>(null);
  const handleApplyLateFees = async (e: FormEvent) => {
    e.preventDefault();
    setLateFeeError(null);
    setApplyingLateFees(true);
    try {
      const post = (dry_run: boolean) => api('/api/payments/bills/apply-late-fees', {
        method: 'POST',
        body: JSON.stringify({ bill_type: lateFeeType, flat_fee: lateFeeFlat, send_emails: lateFeeEmails, dry_run }),
      });
      const preview = await post(true);
      const mailOff = lateFeeEmails && (await mailIsSetUp()) === false;
      const typeLabel = BILL_TYPE_LABELS[lateFeeType] || lateFeeType;
      if (!preview.applied) {
        showToast(`No overdue bills of type "${typeLabel}" need a late fee`, 'ok');
        return;
      }
      const ok = await confirmAction({
        title: 'Apply late fees?',
        message: `Add late fees totaling $${centsToAmount(preview.fee_total_cents)} to ${preview.applied} overdue bill(s) of type "${typeLabel}"`
          + `${lateFeeEmails && !mailOff ? ` and email ${preview.emails} payer(s)` : ''}?`
          + `${mailOff ? ' Outgoing email is not set up, so no payer will be emailed.' : ''}`,
        confirmLabel: 'Apply late fees',
        danger: true,
      });
      if (!ok) return;
      const res = await post(false);
      showToast(`Applied late fees to ${res.applied} overdue bill(s) (${res.emailed} emailed)`, 'ok');
      await loadBills();
    } catch (err) {
      setLateFeeError(err);
    } finally {
      setApplyingLateFees(false);
    }
  };

  return {
    csvRef, sendImportEmails, setSendImportEmails, importing, importErrors, importError, handleImportCsv,
    importChanges, confirmImport, cancelImport,
    lateFeeType, setLateFeeType, lateFeeFlat, setLateFeeFlat, lateFeeEmails, setLateFeeEmails,
    applyingLateFees, lateFeeError, handleApplyLateFees,
  };
}
