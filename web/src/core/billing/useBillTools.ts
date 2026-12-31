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
import { api } from '../api.js';
import { refresh } from '../loaded.js';
import { useToast } from '../toast.jsx';
import type { Ledger } from './constants.js';
import { inWords, counted } from '../words.js';
import type { BillImportOut, LateFeesOut } from '../apiTypes/index.js';
import type { BillTools } from '../componentTypes.js';

/** CSV import and late fees. Held by the page so that results survive a change of tab. */
export function useBillTools({ ledger }: { ledger: Ledger }) {
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  const showToast = useToast();
  const [sendImportEmails, setSendImportEmails] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importErrors, setImportErrors] = useState<NonNullable<BillTools['importErrors']>>([]);
  const [lateFeeType, setLateFeeType] = useState(hasTypeChoice ? '' : allTypes);
  const [lateFeeFlat, setLateFeeFlat] = useState('10.00');
  const [lateFeeEmails, setLateFeeEmails] = useState(false);
  const [applyingLateFees, setApplyingLateFees] = useState(false);
  const csvRef = useRef<HTMLInputElement>(null);

  const [importError, setImportError] = useState<unknown>(null);
  const handleImportCsv = async (e: FormEvent) => {
    e.preventDefault();
    setImportError(null);
    const file = csvRef.current?.files?.[0];
    if (!file) return;
    setImporting(true);
    setImportErrors([]);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('send_emails', String(sendImportEmails));
      const res = await api<BillImportOut>('/api/payments/bills/import-csv', { method: 'POST', body: fd });
      const failed = res.errors || [];
      setImportErrors(failed);
      showToast(
        `Imported CSV: ${res.created} created, ${res.updated} updated, ${res.emailed} emailed${failed.length ? `, ${failed.length} not imported` : ''}`,
        failed.length ? 'error' : 'ok',
      );
      if (csvRef.current) csvRef.current.value = '';
      await refresh('/api/payments');
    } catch (err) {
      setImportError(err);
    } finally {
      setImporting(false);
    }
  };

  const [lateFeeError, setLateFeeError] = useState<unknown>(null);
  const handleApplyLateFees = async (e: FormEvent) => {
    e.preventDefault();
    setLateFeeError(null);
    setApplyingLateFees(true);
    try {
      const res = await api<LateFeesOut>('/api/payments/bills/apply-late-fees', {
        method: 'POST',
        body: { bill_type: lateFeeType, flat_fee: lateFeeFlat, send_emails: lateFeeEmails },
      });
      showToast(
        res.applied
          ? `Applied late fees to ${counted(res.applied, 'overdue bill')} (${res.emailed} emailed)`
          : `No overdue bills of type "${inWords('bill_type', lateFeeType)}" need a late fee${res.left_out ? `. ${res.left_out}` : ''}`,
        'ok',
      );
      await refresh('/api/payments');
    } catch (err) {
      setLateFeeError(err);
    } finally {
      setApplyingLateFees(false);
    }
  };

  return {
    csvRef, sendImportEmails, setSendImportEmails, importing, importErrors, importError, handleImportCsv,
    lateFeeType, setLateFeeType, lateFeeFlat, setLateFeeFlat, lateFeeEmails, setLateFeeEmails,
    applyingLateFees, lateFeeError, handleApplyLateFees,
  };
}
