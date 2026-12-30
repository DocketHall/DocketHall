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
import type { AgendaSummary } from '../types.js';

interface AgendaListHeaderProps {
  title: string;
  agendas: AgendaSummary[];
  onStartNext: () => void;
  onOpenGuide: () => void;
  onNavigate: (hash: string) => void;
}

export default function AgendaListHeader({ title, agendas, onStartNext, onOpenGuide, onNavigate }: AgendaListHeaderProps) {
  // Some board has a published meeting to start the next one from.
  const canStartNext = agendas.some((a) => a.finalized_at);
  return (
    <div className="between gap-below">
      <h1 className="flush">{title}</h1>
      <div className="actions">
        {canStartNext && (
          <button type="button" className="btn primary" onClick={onStartNext}>Start Next Meeting</button>
        )}
        <button type="button" className="btn sm" onClick={() => onNavigate('#preferences-agenda')}>
          Boards &amp; Templates
        </button>
        <button type="button" className="btn sm" onClick={onOpenGuide}>
          Clerk &amp; Council Quick Guide
        </button>
      </div>
    </div>
  );
}
