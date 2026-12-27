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
import LoadError from '../../../core/LoadError.jsx';

interface AgendaLoadingProps {
  loadError: string;
  busy: boolean;
  onRetry: () => void;
  onNavigate: (hash: string) => void;
}

/** Shown until the agenda arrives, or when it could not be loaded. */
export default function AgendaLoading({ loadError, busy, onRetry, onNavigate }: AgendaLoadingProps) {
  return (
    <section id="section-agendas">
      {loadError ? (
        <>
          <button type="button" className="btn sm gap-below" onClick={() => onNavigate('#agendas')}><span aria-hidden="true">←</span> Back to Agendas</button>
          <LoadError message={loadError} busy={busy} onRetry={onRetry} />
        </>
      ) : <div className="muted" role="status">Loading agenda…</div>}
    </section>
  );
}
