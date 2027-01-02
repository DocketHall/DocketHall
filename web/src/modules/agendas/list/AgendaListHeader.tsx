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
import { useAllBoards } from '../AllBoards.jsx';

interface AgendaListHeaderProps {
  title: string;
  onNewAgenda: () => void;
  onOpenGuide: () => void;
  onNavigate: (hash: string) => void;
}

export default function AgendaListHeader({ title, onNewAgenda, onOpenGuide, onNavigate }: AgendaListHeaderProps) {
  const allBoards = useAllBoards();
  return (
    <div className="between gap-below">
      <h1 className="flush">{title}</h1>
      <div className="actions">
        <button type="button" className="btn primary" onClick={onNewAgenda}>New Agenda</button>
        {allBoards && <button type="button" className="btn sm" onClick={() => onNavigate('#preferences-agenda')}>
          Boards &amp; Templates
        </button>}
        {allBoards && <button type="button" className="btn sm" onClick={() => onNavigate('#agendas/past-meetings')}>
          Import Past Meetings
        </button>}
        <button type="button" className="btn sm" onClick={onOpenGuide}>
          Clerk &amp; Council Quick Guide
        </button>
      </div>
    </div>
  );
}
