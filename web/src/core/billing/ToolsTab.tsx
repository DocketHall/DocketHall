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
import ImportErrors from '../ImportErrors.jsx';
import ImportChanges from './ImportChanges.jsx';
import ImportBillsForm from './ImportBillsForm.jsx';
import LateFeeForm from './LateFeeForm.jsx';

export default function ToolsTab({ fixedBillType, ledger, tools }: { fixedBillType: string; ledger: Ledger; tools: BillTools }) {
  const { csvRef, sendImportEmails, setSendImportEmails, importing, importError, handleImportCsv, importErrors, importChanges, confirmImport, cancelImport } = tools;
  return (
      <div className="card stack-lg">
      {fixedBillType !== 'utility' && (
        <ImportBillsForm
          ledger={ledger}
          csvRef={csvRef}
          sendImportEmails={sendImportEmails}
          setSendImportEmails={setSendImportEmails}
          importing={importing}
          importError={importError}
          handleImportCsv={handleImportCsv}
        />
      )}
      <ImportChanges waiting={importChanges} importing={importing} onConfirm={confirmImport} onCancel={cancelImport} />
      <ImportErrors errors={importErrors} />

      <LateFeeForm fixedBillType={fixedBillType} ledger={ledger} tools={tools} />
    </div>
  );
}
