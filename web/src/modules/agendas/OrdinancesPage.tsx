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

import React, { useState } from 'react';
import EmptyState from '../../core/EmptyState.jsx';
import FilterChips from '../../core/FilterChips.jsx';
import { listOf } from '../../core/loaded.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import PageHeader from '../../core/PageHeader.jsx';
import { useRows } from '../../core/useApi.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import OrdinanceCard from './ordinances/OrdinanceCard.jsx';
import OrdinanceDialog from './ordinances/OrdinanceDialog.jsx';
import type { OrdinanceOut } from '../../core/apiTypes/index.js';

const SHOWN = [{ id: 'under_way', label: 'Under Way' }, { id: 'all', label: 'All' }];

interface OrdinancesPageProps {
  onNavigate: (hash: string) => void;
}

/** The ordinances the city is working on, and what each still needs. */
export default function OrdinancesPage({ onNavigate }: OrdinancesPageProps) {
  const keepRef = useKeepFocus();
  const [show, setShow] = useState('under_way');
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<OrdinanceOut | null>(null);
  const { data, error, reload } = useRows<OrdinanceOut>(`/api/agendas/ordinances?show=${show}`, { fallback: 'Ordinances could not be loaded.' });
  const ordinances = listOf(data);
  const close = () => { setAdding(false); setEditing(null); };
  useEditAddress('ordinance', { rows: ordinances, editingId: editing?.id, open: setEditing, close });

  return (
    <section ref={keepRef}>
      <PageHeader
        title="Ordinances"
        subtitle="What each ordinance still needs, from the first reading to the city code."
        actions={<button type="button" className="btn primary" onClick={() => setAdding(true)}>Add Ordinance</button>}
      />
      <FilterChips label="Ordinances shown" choices={SHOWN} value={show} onChange={setShow} className="actions gap-below" />
      {error && <div className="card"><LoadError message={error} onRetry={reload} /></div>}
      {!data && !error && <LoadingSkeleton variant="table" label="Loading ordinances…" />}
      {data && !ordinances.length && <div className="card"><EmptyState>{show === 'all' ? 'No ordinances yet.' : 'No ordinances are under way.'}</EmptyState></div>}
      {ordinances.map((ordinance) => (
        <OrdinanceCard key={ordinance.id} ordinance={ordinance} onEdit={() => setEditing(ordinance)} onDeleted={reload} onNavigate={onNavigate} />
      ))}
      {(adding || editing) && (
        <OrdinanceDialog key={editing?.id ?? 'new'} ordinance={editing} onClose={close} onSaved={() => { close(); void reload(); }} />
      )}
    </section>
  );
}
