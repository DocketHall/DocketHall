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
import { toTimeInputValue } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { MeetingTemplate } from '../types.js';
import type useNewAgenda from './useNewAgenda.js';

interface NewAgendaCardProps {
  form: ReturnType<typeof useNewAgenda>;
  bodies: string[];
  templates: MeetingTemplate[];
  onNavigate: (hash: string) => void;
}

export default function NewAgendaCard({ form, bodies, templates, onNavigate }: NewAgendaCardProps) {
  const {
    title, setTitle, body, setBody, meetingDate, setMeetingDate, meetingTime, setMeetingTime, timeTyped, setTimeTyped,
    templateId, setTemplateId, formErr, creating, handleCreate,
  } = form;
  return (
    <div className="card">
      <div className="between gap-below">
        <h2 className="flush">New Agenda</h2>
        <button type="button" className="link-btn small-text" onClick={() => onNavigate('#preferences-agenda')}>
          Manage Boards &amp; Templates <span aria-hidden="true">&rarr;</span>
        </button>
      </div>
      <form onSubmit={handleCreate}>
        <div className="row">
          <div className="field field-main">
            <label htmlFor="agenda-title">Meeting Name (required)</label>
            <input id="agenda-title" required placeholder="e.g. Regular Meeting" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field field-md">
            <label htmlFor="agenda-body">Governing Body (required)</label>
            <select id="agenda-body" required value={body} onChange={(e) => setBody(e.target.value)}>
              {bodies.map(b => <option key={b} value={b}>{b}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="agenda-date">Meeting Date (required)</label>
            <input id="agenda-date" type="date" required value={meetingDate} onChange={(e) => setMeetingDate(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="agenda-time">Meeting Time</label>
            <input id="agenda-time" type="time" value={meetingTime} onChange={(e) => { setMeetingTime(e.target.value); setTimeTyped(e.target.value !== ''); }} />
          </div>
          <div className="field field-md">
            <label htmlFor="agenda-template">Start From Template</label>
            <select
              id="agenda-template"
              value={templateId}
              onChange={(e) => {
                const id = e.target.value;
                setTemplateId(id);
                const tpl = templates.find(t => String(t.id) === id);
                if (tpl) {
                  if (tpl.body && bodies.includes(tpl.body)) setBody(tpl.body);
                  if (tpl.meeting_time && !timeTyped) setMeetingTime(prev => toTimeInputValue(tpl.meeting_time) || prev);
                }
              }}
            >
              <option value="">(Blank Agenda)</option>
              {templates.map(t => (
                <option key={t.id} value={t.id}>{t.name} ({t.item_count} items)</option>
              ))}
            </select>
          </div>
          <BusyButton type="submit" className="btn primary" busy={creating}>Create Agenda</BusyButton>
        </div>
        <FormError error={formErr} fields={{ title: 'agenda-title', body: 'agenda-body', meeting_date: 'agenda-date', meeting_time: 'agenda-time', template_id: 'agenda-template' }} />
      </form>
    </div>
  );
}
