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

import RequiredMark from '../../../core/RequiredMark.jsx';
import RowTextBox from '../../../core/RowTextBox.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { useSubmit } from '../../../core/useSubmit.js';
import BusyButton from '../../../core/BusyButton.jsx';
import React from 'react';
import { api, formatSize } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import type { ChecklistEntry, Inspection, InspectionChanges, PermitDetail, PermitDocument } from '../detailTypes.js';
import { FileButton } from '../../../core/FileInput.jsx';
import WordOptions from '../../../core/WordOptions.jsx';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** The row under an inspection with its field checklist and attached photos. */
export default function InspectionChecklist({
  permit, ins, cl, docs, isManager, patchInspection, newCheckItem, setNewCheckItem, busy, setBusy, onUpdated,
}: {
  permit: PermitDetail; ins: Inspection; cl: ChecklistEntry[]; docs: PermitDocument[]; isManager?: boolean;
  patchInspection: (ins: Inspection, body: InspectionChanges, opened?: Partial<Inspection>) => Promise<void>;
  newCheckItem: string; setNewCheckItem: (item: string) => void; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const [adding, addItem] = useSubmit(async () => {
    await patchInspection(ins, {
      checklist: [...cl, { item: newCheckItem.trim(), status: 'pending', note: '' }],
    }, { checklist: cl });
    setNewCheckItem('');
  });

  return (
    <tr>
      <td colSpan={isManager ? 7 : 6} className="surface box-pad">
        <strong className="row-title">
          Field Checklist — {ins.inspection_type}
        </strong>
        {cl.length === 0 ? (
          <p className="muted card-intro">No checklist items yet.</p>
        ) : (
          <div className="item-stack">
            {cl.map((ci, idx) => (
              <div key={idx} className="cluster-center">
                <span className="field-main">{ci.item}</span>
                {isManager ? (
                  <>
                    <select aria-label={`Status of ${ci.item}`}
                      aria-describedby="inspection-autosave-hint"
                      className="btn sm inline-select"
                      value={ci.status || 'pending'}
                      onChange={(e) => patchInspection(ins, {
                        checklist: cl.map((x, j) => (j === idx ? { ...x, status: e.target.value } : x)),
                      }, { checklist: cl })}
                    >
                      <WordOptions kind="checklist_result" />
                    </select>
                    <label className="labelled-field">
                      <span>Field note</span>
                      <RowTextBox aria-label={`Field note for ${ci.item} (optional)`}
                        placeholder="Field note (optional)"
                        saved={ci.note}
                        onSave={(note, was) => patchInspection(ins, { checklist: cl.map((x, k) => (k === idx ? { ...x, note } : x)) }, {
                          checklist: cl.map((x, k) => (k === idx && was !== (x.note || '') ? { ...x, note: was } : x)),
                        })}
                      />
                    </label>
                  </>
                ) : (
                  <StatusBadge kind="checklist_result" status={ci.status || 'pending'} />
                )}
              </div>
            ))}
          </div>
        )}
        {isManager && (
          <form
            className="row"
            onSubmit={addItem}
          >
            <label className="labelled-field">
              <span>Add custom checklist item<RequiredMark /></span>
              <input
                placeholder="Add custom checklist item…"
                required
                pattern=".*\S.*"
                value={newCheckItem}
                onChange={(e) => setNewCheckItem(e.target.value)}
              />
            </label>
            <BusyButton type="submit" className="btn sm" busy={adding} aria-label={`Add Item to ${ins.inspection_type || 'inspection'} checklist`}>+ Add Item</BusyButton>
          </form>
        )}
        <div className="divided stack-md">
          <div className="between">
            <strong>Field Photos &amp; Inspection Attachments</strong>
            <FileButton
              kind="permit_document"
              busy={busy}
              onChange={async (e) => {
                const input = e.target;
                const f = input.files?.[0];
                if (!f) return;
                const fd = new FormData();
                fd.append('file', f);
                fd.append('doc_category', 'Inspection Photo');
                fd.append('title', `${ins.inspection_type}: ${f.name}`);
                fd.append('inspection_id', String(ins.id));
                setBusy(true);
                try {
                  const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/documents`, { method: 'POST', body: fd });
                  onUpdated(updated);
                  showToast('Field photo attached to inspection', 'ok');
                } catch (err) {
                  showToast((err as Error).message, 'error');
                } finally {
                  setBusy(false);
                  input.value = '';
                }
              }}
            >
              + Upload Field Photo / File
            </FileButton>
          </div>
          {docs.filter((d) => d.inspection_id === ins.id).length === 0 ? (
            <span className="muted fine-print">No photos/files attached to this inspection yet.</span>
          ) : (
            <div className="cluster">
              {docs.filter((d) => d.inspection_id === ins.id).map((d) => (
                <a key={d.id} className="btn sm" href={`/api/permits/${permit.id}/documents/${d.id}/download`} target="_blank" rel="noreferrer">
                  {d.filename} ({formatSize(d.size_bytes)})
                <span className="sr-only"> (opens in new tab)</span></a>
              ))}
            </div>
          )}
        </div>
      </td>
    </tr>
  );
}
