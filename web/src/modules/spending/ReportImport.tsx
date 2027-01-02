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
import type { ReactNode } from 'react';
import { formatDateOnly } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FileInput from '../../core/FileInput.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { uploadFile } from '../../core/uploadFile.js';
import { counted } from '../../core/words.js';
import type { ReportImportOut } from '../../core/apiTypes/index.js';

interface ReportImportProps<Done> {
  address: string;
  label: string;
  hint: string;
  action: string;
  /** What the report lists, such as "claim". */
  noun: string;
  onImported: () => void;
  /** What else to say about an import. */
  children?: (done: Done) => ReactNode;
}

/** Sends a report of the accounting program, and says what it brought. */
export default function ReportImport<Done extends ReportImportOut>({ address, label, hint, action, noun, onImported, children }: ReportImportProps<Done>) {
  const [done, setDone] = useState<Done | null>(null);
  const [round, setRound] = useState(0);
  const form = useAppForm({
    values: { file: null as File | null },
    blankAfter: true,
    send: ({ file }) => {
      setDone(null);
      if (!file) throw new Error('Choose the report first.');
      return uploadFile<Done>(address, file);
    },
    done: (result) => { setDone(result); setRound((n) => n + 1); onImported(); },
  });
  return (
    <div className="card">
      <Form of={form}>
        <Field label={label} hint={hint}>
          <FileInput key={round} kind="claims_report" onChange={(e) => form.set('file', e.target.files?.[0] || null)} />
        </Field>
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Reading…' : action}</BusyButton>
      </Form>
      {done && (
        <div role="status">
          <p>
            {counted(done.added, noun)} added, {done.changed} changed, {done.unchanged} unchanged. Those of {formatDateOnly(done.first_on)} to{' '}
            {formatDateOnly(done.last_on)} add up to {done.total}, without any that were voided.
          </p>
          {children?.(done)}
        </div>
      )}
    </div>
  );
}
