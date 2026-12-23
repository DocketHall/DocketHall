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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { MONTHS } from './agendaRules.js';

export default function AddBacklogCard({ form, bodies }) {
  const {
    title, setTitle, assignedTo, setAssignedTo, targetBody, setTargetBody, targetDate, setTargetDate,
    recurrence, setRecurrence, recMonth, setRecMonth, section, setSection, presenter, setPresenter,
    motion, setMotion, fiscal, setFiscal, description, setDescription, folder, setFolder, formErr, busy, handleCreate,
  } = form;
  return (
    <div className="card">
      <h2>Add Todo or Backlog Item</h2>
      <form onSubmit={handleCreate}>
        <div className="row" style={{ marginBottom: '.75rem' }}>
          <div className="field" style={{ flex: 2, minWidth: '220px' }}>
            <label htmlFor="backlog-title">Title (required)</label>
            <input id="backlog-title" required placeholder="e.g. Review Water Rates Ordinance" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '150px' }}>
            <label htmlFor="backlog-assigned">Assigned To (optional)</label>
            <input id="backlog-assigned" placeholder="e.g. City Engineer" value={assignedTo} onChange={(e) => setAssignedTo(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '160px' }}>
            <label htmlFor="backlog-target-body">Target Body</label>
            <select id="backlog-target-body" value={targetBody} onChange={(e) => setTargetBody(e.target.value)}>
              <option value="">Any Body</option>
              {bodies.map(b => <option key={b} value={b}>{b}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="backlog-target-date">Due / Pop-Up Date</label>
            <input id="backlog-target-date" type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} />
          </div>
        </div>
        <div className="row" style={{ marginBottom: '.75rem' }}>
          <div className="field" style={{ minWidth: '185px' }}>
            <label htmlFor="backlog-recurrence">Recurrence</label>
            <select id="backlog-recurrence" value={recurrence} onChange={(e) => setRecurrence(e.target.value)}>
              <option value="none">One-time</option>
              <option value="every_agenda">Every Agenda</option>
              <option value="monthly">Monthly</option>
              <option value="quarterly">Quarterly</option>
              <option value="yearly">Yearly</option>
              <option value="first_agenda_month">1st Agenda of Month…</option>
            </select>
          </div>
          {recurrence === 'first_agenda_month' && (
            <div className="field">
              <label htmlFor="backlog-recurrence-month">Month</label>
              <select id="backlog-recurrence-month" value={recMonth} onChange={(e) => setRecMonth(e.target.value)}>
                {MONTHS.slice(1).map((m, idx) => <option key={m} value={idx + 1}>{m}</option>)}
              </select>
            </div>
          )}
          <div className="field" style={{ flex: 1, minWidth: '150px' }}>
            <label htmlFor="backlog-section">Suggested Section</label>
            <input id="backlog-section" list="backlog-sections-datalist" placeholder="e.g. New Business" value={section} onChange={(e) => setSection(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '150px' }}>
            <label htmlFor="backlog-presenter">Presenter</label>
            <input id="backlog-presenter" placeholder="e.g. Public Works" value={presenter} onChange={(e) => setPresenter(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '150px' }}>
            <label htmlFor="backlog-folder">Folder (optional)</label>
            <input id="backlog-folder" list="backlog-folders-datalist" placeholder="e.g. Capital Projects" value={folder} onChange={(e) => setFolder(e.target.value)} />
          </div>
        </div>
        <div className="row" style={{ marginBottom: '.75rem' }}>
          <div className="field" style={{ flex: 1, minWidth: '200px' }}>
            <label htmlFor="backlog-motion">Recommended Motion</label>
            <input id="backlog-motion" placeholder="e.g. Move to approve..." value={motion} onChange={(e) => setMotion(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '180px' }}>
            <label htmlFor="backlog-fiscal">Fiscal Impact</label>
            <input id="backlog-fiscal" placeholder="e.g. $12,000 Water Fund" value={fiscal} onChange={(e) => setFiscal(e.target.value)} />
          </div>
        </div>
        <div className="field" style={{ marginBottom: '.75rem' }}>
          <label htmlFor="backlog-desc">Description / Notes</label>
          <textarea id="backlog-desc" rows={2} placeholder="Details, follow-up notes, or context..." value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <BusyButton type="submit" className="btn primary" busy={busy}>Add to Backlog</BusyButton>
        <FormError error={formErr} fields={{ title: 'backlog-title', assigned_to: 'backlog-assigned', target_body: 'backlog-target-body', target_date: 'backlog-target-date', recurrence: 'backlog-recurrence', recurrence_month: 'backlog-recurrence-month', section: 'backlog-section', presenter: 'backlog-presenter', folder: 'backlog-folder', recommended_motion: 'backlog-motion', fiscal_impact: 'backlog-fiscal', description: 'backlog-desc' }} />
      </form>
    </div>
  );
}
