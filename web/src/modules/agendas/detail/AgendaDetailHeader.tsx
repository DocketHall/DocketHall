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
import { api, categoryBadgeClass, formatDate } from '../../../core/api.js';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import { confirmCategoryChange } from '../agendaStatus.js';
import AgendaMoreActions from './AgendaMoreActions.jsx';
import SelectThenApply from '../../../core/SelectThenApply.jsx';
import type { ComponentProps, RefObject } from 'react';
import type { Agenda, AgendaCategory, UpdateAgenda } from '../types.js';

type MenuProps = ComponentProps<typeof AgendaMoreActions>;

interface OwnProps extends MenuProps {
  agenda: Agenda;
  setAgenda: UpdateAgenda;
  headingRef: RefObject<HTMLHeadingElement | null>;
  catNames: string[];
  configuredCategories: AgendaCategory[];
  postingNoticeHours: number;
  defaultMeetingTime: string;
}

/** Title, category, the PDF link for this stage and the More Actions menu. */
export default function AgendaDetailHeader({
  me = null, agenda, setAgenda, headingRef, catNames, configuredCategories, postingNoticeHours, defaultMeetingTime,
  activeTab, loadAll, setSaveMsg, runOnce, askConfirm, onNavigate, handleStandalonePdfUpload,
}: OwnProps) {
  return (
    <div className="between gap-below">
      <div className="cluster-tight">
        <button type="button" className="btn sm" onClick={() => onNavigate('#agendas')}><span aria-hidden="true">←</span> Back to Agendas</button>
        <h1 ref={headingRef} tabIndex={-1} className="flush">
          <InlineEditable
            value={agenda.title}
            required
            title="Click to edit meeting name"
            onSave={async (next: string) => setAgenda(await api(`/api/agendas/${agenda.id}`, {
              method: 'PATCH', body: JSON.stringify({ title: next }),
            }))}
          />
        </h1>
        {agenda.status && (
          <span className={categoryBadgeClass(agenda.status, configuredCategories)}>{agenda.status}</span>
        )}
        {agenda.amended_at && (
          <span className="badge draft" title={`Amended ${formatDate(agenda.amended_at)}`}>Amended</span>
        )}
      </div>
      <div className="actions">
        <SelectThenApply
          label="Agenda Category"
          action="Save"
          showLabel
          className="btn fit-width"
          value={agenda.status || ''}
          onApply={async (nextStatus: string) => {
            if (!(await confirmCategoryChange({
              agenda, nextStatus, categories: configuredCategories, noticeHours: postingNoticeHours, defaultMeetingTime,
            }))) return;
            await runOnce(async () => setAgenda(await api(`/api/agendas/${agenda.id}`, {
              method: 'PATCH', body: JSON.stringify({ status: nextStatus }),
            })));
          }}
        >
          <option value="">(No Category)</option>
          {catNames.map(cn => <option key={cn} value={cn}>{cn}</option>)}
        </SelectThenApply>
        {activeTab === 'minutes' ? (
          <a className="btn primary" href={`/api/agendas/${agenda.id}/minutes.pdf`} target="_blank" rel="noreferrer">View Minutes PDF<span className="sr-only"> (opens in new tab)</span></a>
        ) : (
          <a className="btn primary" href={`/api/agendas/${agenda.id}/packet.pdf`} target="_blank" rel="noreferrer">View Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
        )}
        <AgendaMoreActions
          me={me}
          agenda={agenda}
          activeTab={activeTab}
          loadAll={loadAll}
          setSaveMsg={setSaveMsg}
          runOnce={runOnce}
          askConfirm={askConfirm}
          onNavigate={onNavigate}
          handleStandalonePdfUpload={handleStandalonePdfUpload}
        />
      </div>
    </div>
  );
}
