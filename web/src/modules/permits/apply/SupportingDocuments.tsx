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
import Tag from '../../../core/Tag.jsx';
import Field from '../../../core/Field.jsx';
import { formatSize } from '../../../core/api.js';
import DocumentChecklist from '../DocumentChecklist.jsx';
import { documentChecklist } from './missingDocuments.js';
import type { ChecklistItem, PermitUse } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';
import FileInput from '../../../core/FileInput.jsx';
import { useSizeCheck } from '../../../core/uploadKinds.js';

export default function SupportingDocuments({ form, selectedUse }: { form: ApplicationForm; selectedUse?: PermitUse | null }) {
  const { queuedDocs, setQueuedDocs, draftDocs, performedBy, contractorCheck } = form;
  const contractorInsured = performedBy === 'contractor' && contractorCheck?.contractor?.coi_on_file;
  const [docCategory, setDocCategory] = useState('Certificate of Insurance');
  const [dropActive, setDropActive] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const withinSize = useSizeCheck('permit_document');

  const addFiles = (files: FileList | File[] | null) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    setQueuedDocs(prev => [...prev, ...list.map(file => ({ file, category: docCategory }))]);
  };

  const attached = [...draftDocs, ...queuedDocs];
  const checklist = documentChecklist(selectedUse, attached.map((d) => d.category), contractorInsured, attached.map((d) => d.item));
  const addFor = (item: ChecklistItem, files: File[]) => setQueuedDocs((prev) => [
    ...prev,
    ...files.map((file) => ({ file, category: item.built_in ? item.name : 'Other', ...(item.built_in ? {} : { item: item.name }) })),
  ]);

  return (
    <>
      <DocumentChecklist items={checklist} onFiles={addFor} />
      <Field label="Document category" hint="Choose the category first, then the files that belong to it.">
        <select value={docCategory} onChange={(e) => setDocCategory(e.target.value)}>
          <option value="Certificate of Insurance">Certificate of Insurance</option>
          <option value="Design Plans">Design Plans</option>
          <option value="Land Survey / Photos">Land Survey / Photos</option>
          <option value="Other">Other</option>
        </select>
      </Field>
      <div>
        <button type="button" className="btn sm" onClick={() => fileRef.current?.click()}>Select Files</button>
        <FileInput
          ref={fileRef}
          kind="permit_document"
          multiple
          hidden
          onChange={(e) => { addFiles(e.target.files); e.target.value = ''; }}
        />
      </div>
      <div
        className={`drop-zone${dropActive ? ' file-drag-over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDropActive(true); }}
        onDragLeave={() => setDropActive(false)}
        onDrop={(e) => { e.preventDefault(); setDropActive(false); addFiles(withinSize(e.dataTransfer?.files)); }}
      >
        Drag &amp; drop supporting documents here (tagged as &ldquo;{docCategory}&rdquo;)
      </div>
      {queuedDocs.length > 0 && (
        <div className="cluster">
          {queuedDocs.map((q, idx) => (
            <Tag key={`${q.file.name}-${idx}`} className="icon-label">
              <span>[{q.item || q.category}] {q.file.name} ({formatSize(q.file.size)})</span>
              <button
                type="button"
                aria-label={`Remove ${q.file.name}`}
                className="icon-button"
                onClick={() => setQueuedDocs(prev => prev.filter((_, i) => i !== idx))}
              >
                &times;
              </button>
            </Tag>
          ))}
        </div>
      )}
    </>
  );
}
