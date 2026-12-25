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

import React, { useState } from 'react';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { FormEvent } from 'react';
import type { Agenda, UpdateAgenda } from '../types.js';
import { announce } from '../../../core/announce.js';

interface AddItemCardProps {
  agenda: Agenda;
  onAgendaUpdated: UpdateAgenda;
  onOpenImportDialog: () => void;
}

export default function AddItemCard({ agenda, onAgendaUpdated, onOpenImportDialog }: AddItemCardProps) {
  const [title, setTitle] = useState('');
  const [desc, setDesc] = useState('');
  const [section, setSection] = useState('');
  const [presenter, setPresenter] = useState('');
  const [motion, setMotion] = useState('');
  const [fiscal, setFiscal] = useState('');
  const [revision, setRevision] = useState('');
  const [formErr, setFormErr] = useState<unknown>(null);
  const [adding, setAdding] = useState(false);

  const handleAddItem = async (e: FormEvent) => {
    e.preventDefault();
    if (adding) return;
    setFormErr(null);
    setAdding(true);
    try {
      const updated = await api(`/api/agendas/${agenda.id}/items`, {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          description: desc.trim(),
          section: section.trim(),
          presenter: presenter.trim(),
          recommended_motion: motion.trim(),
          fiscal_impact: fiscal.trim(),
          revision_status: revision,
        }),
      });
      setTitle(''); setDesc(''); setSection(''); setPresenter(''); setMotion(''); setFiscal(''); setRevision('');
      onAgendaUpdated(updated);
      announce(`Added item ${title.trim()}`);
    } catch (err) {
      setFormErr(err);
    } finally {
      setAdding(false);
    }
  };

  return (
    <div className="card">
      <div className="between gap-below">
        <h2 className="flush">Add Agenda Item</h2>
        <button type="button" className="btn sm" onClick={onOpenImportDialog}>
          Import from Another Agenda…
        </button>
      </div>
      <form onSubmit={handleAddItem}>
        <div className="row">
          <div className="field field-sm">
            <label htmlFor="item-section">Section</label>
            <input id="item-section" list="agenda-sections-datalist" placeholder="e.g. Consent" value={section} onChange={(e) => setSection(e.target.value)} />
          </div>
          <div className="field field-main">
            <label htmlFor="item-title">Item Title (required)</label>
            <input id="item-title" required placeholder="e.g. Approval of Minutes" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field field-main">
            <label htmlFor="item-desc">Summary / Notes (optional)</label>
            <input id="item-desc" placeholder="Brief summary or notes" value={desc} onChange={(e) => setDesc(e.target.value)} />
          </div>
          <BusyButton type="submit" className="btn primary" busy={adding}>Add Item</BusyButton>
        </div>
        <div className="row gap-above-sm">
          <div className="field field-sm">
            <label htmlFor="item-presenter">Presenter (optional)</label>
            <input id="item-presenter" placeholder="e.g. City Engineer" value={presenter} onChange={(e) => setPresenter(e.target.value)} />
          </div>
          <div className="field field-main">
            <label htmlFor="item-motion">Recommended Motion (optional)</label>
            <input id="item-motion" placeholder="e.g. Move to approve Resolution 2026-14" value={motion} onChange={(e) => setMotion(e.target.value)} />
          </div>
          <div className="field field-sm">
            <label htmlFor="item-fiscal">Fiscal Impact (optional)</label>
            <input id="item-fiscal" placeholder="e.g. $25,000 General Fund" value={fiscal} onChange={(e) => setFiscal(e.target.value)} />
          </div>
          <div className="field field-sm">
            <label htmlFor="item-revision">Revision Status</label>
            <select id="item-revision" value={revision} onChange={(e) => setRevision(e.target.value)}>
              <option value="">Ready / Normal</option>
              <option value="revised">Revised</option>
              <option value="addendum">Addendum</option>
            </select>
          </div>
        </div>
        <FormError error={formErr} fields={{ title: 'item-title', description: 'item-desc', section: 'item-section', presenter: 'item-presenter', recommended_motion: 'item-motion', fiscal_impact: 'item-fiscal', revision_status: 'item-revision' }} />
      </form>
    </div>
  );
}
