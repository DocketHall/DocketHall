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
import Tag from '../../../core/Tag.jsx';
import { handleTabListKeyDown } from '../../../core/a11y.js';

interface AgendaListTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  agendaCount: number;
  queueOn: boolean;
  queueLabel: string;
  queueCount: number;
}

export default function AgendaListTabs({ tab, setTab, agendaCount, queueOn, queueLabel, queueCount }: AgendaListTabsProps) {
  return (
    <div className="tabs" role="tablist" aria-label="Agendas filter tabs" onKeyDown={handleTabListKeyDown}>
      <button role="tab" aria-selected={tab === 'agendas'} tabIndex={tab === 'agendas' ? 0 : -1} type="button" className={`btn sm${tab === 'agendas' ? ' active' : ''}`} onClick={() => setTab('agendas')}>
        Agendas ({agendaCount})
      </button>
      {queueOn && (
      <button role="tab" aria-selected={tab === 'queue'} tabIndex={tab === 'queue' ? 0 : -1}
        type="button"
        className={`btn sm${tab === 'queue' ? ' active' : ''} icon-label`}
        onClick={() => setTab('queue')}
      >
          <span>{queueLabel}</span>
        {queueCount > 0 && (
          <Tag tone="warn">
            {queueCount}
          </Tag>
        )}
      </button>
      )}
      <button role="tab" aria-selected={tab === 'create'} tabIndex={tab === 'create' ? 0 : -1} type="button" className={`btn sm${tab === 'create' ? ' active' : ''}`} onClick={() => setTab('create')}>
        + New Agenda
      </button>
    </div>

  );
}
