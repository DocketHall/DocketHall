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
import LoadError from '../../core/LoadError.jsx';
import { useApi } from '../../core/useApi.js';
import type { PermitDetailOut } from '../../core/apiTypes/index.js';
import PermitDetailWorkspace from './PermitDetailWorkspace.jsx';
import type { Me, PermitDetail } from './detailTypes.js';

interface OpenPermitProps {
  id: number;
  me: Me | null;
  isManager: boolean;
  inspectionsEnabled: boolean;
  /** The permit as a save left it, for the list that it was opened from. */
  onUpdated: (permit: PermitDetail) => void;
  onDeleted?: (permit: PermitDetail) => void;
  onBack: () => void;
}

/** One permit opened from a list. The list has only a line of it, so the full record is asked for here. */
export default function OpenPermit({ id, onUpdated, onBack, ...rest }: OpenPermitProps) {
  const { data: permit, error, reload, change } = useApi<PermitDetailOut>(`/api/permits/${id}`, { fallback: 'The permit could not be loaded.' });
  if (permit) {
    return (
      <PermitDetailWorkspace
        {...rest}
        permit={permit}
        onUpdated={(updated) => {
          change((now) => (now.id === updated.id ? updated : now));
          onUpdated(updated);
        }}
        onBack={onBack}
      />
    );
  }
  return (
    <>
      <div className="gap-below"><button type="button" className="btn sm" onClick={onBack}><span aria-hidden="true">←</span> Back to Permits</button></div>
      {error ? <LoadError message={error} onRetry={reload} /> : <div className="card muted" role="status">Loading the permit…</div>}
    </>
  );
}
