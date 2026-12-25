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
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { todayIso } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import LoadError from '../../core/LoadError.jsx';
import { usePdfUpload } from '../../core/usePdfUpload.js';
import { warnUploadCheck } from '../../core/warnPdf.js';
import { useUrlTab } from '../../core/useUrlTab.js';
import AddBacklogCard from './backlog/AddBacklogCard.jsx';
import BacklogFilterBar from './backlog/BacklogFilterBar.jsx';
import BacklogItemCard from './backlog/BacklogItemCard.jsx';
import useAddBacklogItem from './backlog/useAddBacklogItem.js';
import useBacklogData from './backlog/useBacklogData.js';
import useBacklogFilters from './backlog/useBacklogFilters.js';
import type { UserPayload } from '../../core/types.js';
import type { AgendaDoc, BacklogItem } from './types.js';

export { isAgendaFinalized, recurrenceLabel } from './backlog/agendaRules.js';
export { default as CreateTodoModal } from './backlog/CreateTodoModal.jsx';

const BACKLOG_TABS = ['list', 'add'];

interface BacklogPageProps {
  me?: UserPayload | null;
  onNavigate: (hash: string) => void;
  onBadge?: (name: string, count: number) => void;
  embedded?: boolean;
  onAgendasChanged?: () => void;
}

export default function BacklogPage({ me = null, onNavigate, onBadge, embedded = false, onAgendasChanged }: BacklogPageProps) {
  const { items, agendas, bodies, sections, loaded, loadErr, setLoadErr, loadAll, loadFirst } = useBacklogData(onBadge);

  // The same list is reached from the Agendas tabs and from its own menu entry.
  const base = window.location.pathname.startsWith('/app/backlog') ? 'backlog' : 'agendas/queue';
  const [tab, setTab] = useUrlTab(base, BACKLOG_TABS, 'list', '', { guard: false });
  const [dragOverId, setDragOverId] = useState<number | null>(null);
  const showToast = useToast();
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const filters = useBacklogFilters(items);
  const { folderOptions, filteredItems } = filters;
  const form = useAddBacklogItem({ showToast, setTab, loadAll });

  const uploadDoc = async (itemId: number, file: File) => {
    const backlog = await uploadFile(`/api/agendas/backlog/${itemId}/documents`, file);
    const stored = (Array.isArray(backlog) ? backlog : []).find((it: BacklogItem) => it.id === itemId);
    showToast(`Uploaded "${file.name}"`, 'ok');
    await loadAll();
    warnUploadCheck(stored?.documents?.find((d: AgendaDoc) => d.upload_check)?.upload_check, file, showToast);
  };

  const today = todayIso();

  const Wrapper = embedded ? 'div' : 'section';
  const wrapperProps = embedded ? {} : { id: 'section-backlog' };
  return (
    <Wrapper {...wrapperProps}>
      {!embedded && <h1>Todos &amp; Item Backlog</h1>}

      <datalist id="backlog-sections-datalist">
        {sections.map(s => <option key={s} value={s} />)}
      </datalist>
      <datalist id="backlog-folders-datalist">
        {folderOptions.map(f => <option key={f} value={f} />)}
      </datalist>

      <div className="tabs" role="tablist" aria-label="Backlog filter tabs" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'list'} tabIndex={tab === 'list' ? 0 : -1} type="button" className={`btn sm${tab === 'list' ? ' active' : ''}`} onClick={() => setTab('list')}>
          Todos &amp; Backlog ({filteredItems.length})
        </button>
        <button role="tab" aria-selected={tab === 'add'} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
          + Add Todo Item
        </button>
      </div>

      {tab === 'add' && <AddBacklogCard form={form} bodies={bodies} />}

      {tab === 'list' && (
      <div className="card">
        <BacklogFilterBar filters={filters} bodies={bodies} />

        {!loaded ? (loadErr
          ? <LoadError message={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} />
          : <LoadingSkeleton variant="table" label="Loading…" />
        ) : !filteredItems.length ? (
          <EmptyState>No matching todos or backlog items.</EmptyState>
        ) : (
          <div className="stack">
            {filteredItems.map(it => (
              <BacklogItemCard
                key={it.id}
                it={it}
                today={today}
                agendas={agendas}
                dragOverId={dragOverId}
                setDragOverId={setDragOverId}
                uploadDoc={uploadDoc}
                loadAll={loadAll}
                onAgendasChanged={onAgendasChanged}
                onNavigate={onNavigate}
              />
            ))}
          </div>
        )}
      </div>
      )}
      {overrideDialog}
    </Wrapper>
  );
}
