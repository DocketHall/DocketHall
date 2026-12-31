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
import SelectThenApply from '../../../core/SelectThenApply.jsx';
import { isFinalCategory } from '../backlog/agendaRules.js';
import type { Agenda, AgendaCategory, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface CategorySelectProps {
  agenda: Agenda;
  final: boolean;
  catNames: string[];
  configuredCategories: AgendaCategory[];
  setAgenda: UpdateAgenda;
  runOnce: (action: () => Promise<void>) => Promise<void>;
}

/** For a city that sorts its drafts, or its published agendas, into several categories. Publishing has its own button. */
export default function CategorySelect({ agenda, final, catNames, configuredCategories, setAgenda, runOnce }: CategorySelectProps) {
  const choices = catNames.filter((name) => isFinalCategory(name, configuredCategories) === final);
  if (choices.length < 2) return null;
  return (
    <SelectThenApply
      label="Agenda Category"
      action="Save"
      showLabel
      className="btn fit-width"
      value={agenda.status || ''}
      onApply={(status: string) => runOnce(async () => setAgenda(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, {
        method: 'PATCH', body: JSON.stringify({ status }),
      })))}
    >
      {choices.map((name) => <option key={name} value={name}>{name}</option>)}
    </SelectThenApply>
  );
}
