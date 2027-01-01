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

import React, { useId } from 'react';
import { api } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import { isAdministrator } from '../../../core/roles.js';
import { isAgendaFinalized, isFinalCategory } from '../backlog/agendaRules.js';
import { meetingIsOver } from '../postBy.js';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, AgendaCategory, UpdateAgenda } from '../types.js';

export interface PublishedActionsProps {
  me?: UserPayload | null;
  agenda: Agenda;
  configuredCategories: AgendaCategory[];
  setAgenda: UpdateAgenda;
  runOnce: (action: () => Promise<void>) => Promise<void>;
  closeMenu: () => void;
}

/** For an agenda that residents can see: cancel its meeting, or take it off the website. The server asks before each. */
export default function PublishedActions({ me, agenda, configuredCategories, setAgenda, runOnce, closeMenu }: PublishedActionsProps) {
  const nameId = useId();
  if (!isAgendaFinalized(agenda, configuredCategories)) return null;
  const change = (path: string, options: object, done: string) => {
    closeMenu();
    void runOnce(async () => {
      setAgenda(await api(`/api/agendas/${agenda.id}${path}`, options));
      announce(done);
    });
  };
  const draftCategory = configuredCategories.find((c) => !isFinalCategory(c.name, configuredCategories))?.name;
  return (
    <div role="group" aria-labelledby={nameId} className="stack-sm">
      <div id={nameId} className="kicker">Published Meeting</div>
      {!meetingIsOver(agenda) && (agenda.cancelled_at ? (
        <button type="button" className="btn sm align-start" onClick={() => change('/uncancel', { method: 'POST' }, 'The meeting will be held')}>Hold the Meeting After All</button>
      ) : (
        <button type="button" className="btn sm danger align-start" onClick={() => change('/cancel', { method: 'POST' }, 'Meeting cancelled')}>Cancel Meeting</button>
      ))}
      {isAdministrator(me) && draftCategory && (
        <button
          type="button"
          className="btn sm danger align-start"
          onClick={() => change('', { method: 'PATCH', body: JSON.stringify({ status: draftCategory }) }, 'Agenda taken off the website')}
        >
          Take Off the Website
        </button>
      )}
      <div className="ruled" />
    </div>
  );
}
