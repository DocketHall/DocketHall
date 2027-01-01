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

import React, { useRef, useState } from 'react';
import { api } from '../api.js';
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import type { ImportError, Ledger } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import ImportErrors from '../ImportErrors.jsx';
import MailOffNote from '../MailOffNote.jsx';
import FileInput from '../FileInput.jsx';
import { NOT_SENT, useAppForm } from '../form.js';
import { refresh } from '../loaded.js';
import { useToast } from '../toast.jsx';
import type { BillImportOut } from '../apiTypes/index.js';

export default function ImportBillsForm({ ledger, within }: { ledger: Ledger; within: string }) {
  const showToast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [notImported, setNotImported] = useState<ImportError[]>([]);
  const [sendEmails, setSendEmails] = useState(false);
  const form = useAppForm({
    values: { file: null as File | null, send_emails: sendEmails },
    blankAfter: true,
    within,
    send: async ({ file, send_emails }) => {
      if (!file) return NOT_SENT;
      setNotImported([]);
      const body = new FormData();
      body.append('file', file);
      body.append('send_emails', String(send_emails));
      return api<BillImportOut>('/api/payments/bills/import-csv', { method: 'POST', body });
    },
    done: async (res, sent) => {
      const failed = res.errors || [];
      setNotImported(failed);
      setSendEmails(sent.send_emails);
      showToast(
        `Imported CSV: ${res.created} created, ${res.updated} updated, ${res.emailed} emailed${failed.length ? `, ${failed.length} not imported` : ''}`,
        failed.length ? 'error' : 'ok',
      );
      if (fileRef.current) fileRef.current.value = '';
      await refresh('/api/payments');
    },
  });
  return (
    <>
      <Form of={form} fields={{ file: 'bill-csv-file' }} className="row">
        <Field label={`Import ${ledger.noun === 'citation' ? 'citation' : 'bill'}s from a CSV file`} className="field-lg" required>
          <FileInput id="bill-csv-file" ref={fileRef} kind="spreadsheet" onChange={(e) => form.set('file', e.target.files?.[0] || null)} />
        </Field>
        <label className="icon-label pad-below">
          <input type="checkbox" {...form.register('send_emails')} />
          Email notices
        </label>
        <MailOffNote>no notice will be emailed for imported bills.</MailOffNote>
        <a className="btn sm" href="/api/payments/bills/import-template.csv" download="dockethall-bills-import-template.csv">
          Download Template CSV
        </a>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          {form.busy ? 'Importing…' : 'Import CSV'}
        </BusyButton>
      </Form>
      <ImportErrors errors={notImported} />
    </>
  );
}
