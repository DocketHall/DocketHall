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
import { api } from '../../../core/api.js';
import { useCloneAgenda } from '../rentalWarning.js';
import HeaderMenu from './HeaderMenu.jsx';
import PublishedActions from './PublishedActions.jsx';
import type { Dispatch, SetStateAction } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, AgendaCategory, FormMessage, UpdateAgenda } from '../types.js';

interface AgendaMoreActionsProps {
  me?: UserPayload | null;
  agenda: Agenda;
  setAgenda: UpdateAgenda;
  configuredCategories: AgendaCategory[];
  setSaveMsg: Dispatch<SetStateAction<FormMessage>>;
  runOnce: (action: () => Promise<void>) => Promise<void>;
  askConfirm: (options: { title: string; promptLabel: string; promptRequired?: boolean; promptDefault: string; confirmLabel: string }) => Promise<unknown>;
  onNavigate: (hash: string) => void;
}

/** What is done to a whole agenda now and then. Its PDFs have a menu of their own. */
export default function AgendaMoreActions({
  me = null, agenda, setAgenda, configuredCategories, setSaveMsg, runOnce, askConfirm, onNavigate,
}: AgendaMoreActionsProps) {
  const clone = useCloneAgenda(onNavigate);
  return (
    <HeaderMenu label="More Actions" name="More agenda actions">
      {(close) => (
        <>
          <PublishedActions me={me} agenda={agenda} configuredCategories={configuredCategories} setAgenda={setAgenda} runOnce={runOnce} closeMenu={close} />
          <button
            type="button"
            className="btn sm align-start"
            onClick={() => runOnce(async () => {
              close();
              await clone(agenda.id);
            })}
          >
            Clone Agenda
          </button>
          <button
            type="button"
            className="btn sm align-start"
            onClick={async () => {
              close();
              // A prompt resolves with the typed text, or null.
              const name = (await askConfirm({
                title: 'Save as Template',
                promptLabel: 'Template name',
                promptRequired: true,
                promptDefault: `${agenda.body || 'Meeting'} Template`,
                confirmLabel: 'Save Template',
              })) as string | null;
              if (!name) return;
              try {
                await api(`/api/agendas/${agenda.id}/save-template`, {
                  method: 'POST', body: JSON.stringify({ name: name.trim() }),
                });
                setSaveMsg({ text: 'Template saved.', isError: false });
              } catch (err) {
                // What a failed request or upload throws is an Error.
                setSaveMsg({ text: (err as Error).message, isError: true });
              }
            }}
          >
            Save as Template
          </button>
        </>
      )}
    </HeaderMenu>
  );
}
