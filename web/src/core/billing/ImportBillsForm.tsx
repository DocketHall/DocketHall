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

import React from 'react';
import type { Ledger } from '../componentTypes.js';
import type { BillTools } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import FormError from '../FormError.jsx';
import RequiredMark from '../RequiredMark.jsx';
import MailOffNote from '../MailOffNote.jsx';
import { UPLOAD_TYPES } from '../uploadTypes.js';

type ImportBillsFormProps = { ledger: Ledger } & Pick<BillTools,
  'csvRef' | 'sendImportEmails' | 'setSendImportEmails' | 'importing' | 'importError' | 'handleImportCsv'>;

export default function ImportBillsForm({ ledger, csvRef, sendImportEmails, setSendImportEmails, importing, importError, handleImportCsv }: ImportBillsFormProps) {
  return (
    <form onSubmit={handleImportCsv} className="row">
      <FormError error={importError} fields={{ file: 'bill-csv-file' }} />
      <div className="field field-lg">
        <label htmlFor="bill-csv-file">{`Import ${ledger.noun === 'citation' ? 'citation' : 'bill'}s from a CSV file`}<RequiredMark /></label>
        <input id="bill-csv-file" ref={csvRef} type="file" accept={UPLOAD_TYPES.csv} required />
      </div>
      <label className="icon-label pad-below">
        <input type="checkbox" checked={sendImportEmails} onChange={e => setSendImportEmails(e.target.checked)} />
        Email notices
      </label>
      <MailOffNote>no notice will be emailed for imported bills.</MailOffNote>
      <a className="btn sm" href="/api/payments/bills/import-template.csv" download="dockethall-bills-import-template.csv">
        Download Template CSV
      </a>
      <BusyButton type="submit" className="btn sm primary" busy={importing}>
        {importing ? 'Importing…' : 'Import CSV'}
      </BusyButton>
    </form>
  );
}
