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

import React, { useEffect, useMemo, useState } from 'react';
import { useToast } from '../../core/toast.jsx';
import AgendaQuickGuideModal from './AgendaQuickGuideModal.jsx';
import { useFeature } from '../../core/features.js';
import LoadError from '../../core/LoadError.jsx';
import { useTab } from '../../core/address.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement } from '../../core/useViewFocus.js';
import { agendaReturn } from './agendaReturn.js';
import { BoardScope, useAllBoards } from './AllBoards.jsx';
import AgendaFilterBar from './list/AgendaFilterBar.jsx';
import AgendaListHeader from './list/AgendaListHeader.jsx';
import AgendaListTabs from './list/AgendaListTabs.jsx';
import NewAgendaDialog from './list/NewAgendaDialog.jsx';
import PaginatedAgendaSection from './list/PaginatedAgendaSection.jsx';
import QueueTab from './list/QueueTab.jsx';
import QuickStartCard from './list/QuickStartCard.jsx';
import { queueName } from './list/queueName.js';
import { matching, NO_FILTER, sectionsOf } from './list/agendaFilter.js';
import useAgendaListData from './list/useAgendaListData.js';
import type { UserPayload } from '../../core/types.js';

// `create` is the list with the New Agenda dialog over it, so that the dialog has an address.
const AGENDA_LIST_TABS = ['agendas', 'queue', 'create'];

interface AgendasListPageProps {
  me?: UserPayload | null;
  onNavigate: (hash: string) => void;
}

export default function AgendasListPage({ me = null, onNavigate }: AgendasListPageProps) {
  return <BoardScope me={me}><AgendasList onNavigate={onNavigate} /></BoardScope>;
}

/** Nobody has chosen a board for this person yet, so there is nothing to write an agenda for. */
function useNoBoardYet(loaded: boolean, bodies: unknown[]) {
  const allBoards = useAllBoards();
  return loaded && !allBoards && !bodies.length;
}

function AgendasList({ onNavigate }: { onNavigate: (hash: string) => void }) {
  const [guideOpen, setGuideOpen] = useState(false);

  const backlogOn = useFeature('agendas', 'backlog');
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const queueOn = backlogOn || proposalsOn;
  const queueLabel = queueName(proposalsOn);
  const tabs = useMemo(() => AGENDA_LIST_TABS.filter((t) => t !== 'queue' || queueOn), [queueOn]);
  const [tab, setTab] = useTab('agendas', tabs);
  const showToast = useToast();
  const {
    agendas, bodies, proposalBodies, categories, templates, submissions, dueBacklogCount, loaded, loadError, reload,
    subsErr, retrySubs,
  } = useAgendaListData({ backlogOn, proposalsOn });
  const noBoardYet = useNoBoardYet(loaded, bodies);
  const [filter, setFilter] = useState(NO_FILTER);
  const matched = useMemo(() => matching(agendas, filter), [agendas, filter]);

  usePageTitle(tab === 'queue' ? queueLabel : tab === 'create' ? 'New Agenda' : '');

  useEffect(() => {
    if (!loaded || agendaReturn.id === null) return;
    const id = agendaReturn.id;
    agendaReturn.id = null;
    focusElement(document.querySelector(`[data-focus-key="agenda-open-${id}"]`)
      || document.querySelector('#section-agendas h1'));
  }, [loaded]);

  return (
    <section id="section-agendas">
      <AgendaListHeader
        title={tab === 'queue' ? queueLabel : 'Manage Agendas'}
        onNewAgenda={() => setTab('create')}
        onOpenGuide={() => setGuideOpen(true)}
        onNavigate={onNavigate}
      />

      {tab !== 'queue' && <QuickStartCard onOpenGuide={() => setGuideOpen(true)} />}

      {noBoardYet && (
        <div className="card box-info">No board is set up for you yet. Ask the clerk to choose your boards under <strong>Agenda Preferences</strong>.</div>
      )}

      {loaded && tab === 'create' && !noBoardYet && (
        <NewAgendaDialog bodies={bodies} templates={templates} agendas={agendas} onClose={() => setTab('agendas')} onNavigate={onNavigate} />
      )}
      {guideOpen && <AgendaQuickGuideModal onClose={() => setGuideOpen(false)} onNavigate={onNavigate} />}

      <AgendaListTabs
        tab={tab === 'create' ? 'agendas' : tab}
        setTab={setTab}
        agendaCount={agendas.length}
        queueOn={queueOn}
        queueLabel={queueLabel}
        queueCount={proposalsOn ? submissions.length : dueBacklogCount}
      />

      {loadError && <div className="card"><LoadError message={loadError} onRetry={reload} /></div>}
      {!loaded && !loadError && <div className="card muted" role="status">Loading agendas…</div>}

      {loaded && tab === 'queue' && (
        <QueueTab
          backlogOn={backlogOn}
          proposalsOn={proposalsOn}
          submissions={submissions}
          subsErr={subsErr}
          dueCount={dueBacklogCount}
          agendas={agendas}
          proposalBodies={proposalBodies}
          categories={categories}
          retrySubs={retrySubs}
          onNavigate={onNavigate}
        />
      )}

      {loaded && tab !== 'queue' && (
      <div className="card">
        <AgendaFilterBar agendas={agendas} bodies={bodies} categories={categories} filter={filter} onFilter={setFilter} matched={matched} />

        {sectionsOf(matched, filter.stage, categories).map(sec => (
          <PaginatedAgendaSection
            key={sec.name}
            sec={sec}
            onNavigate={onNavigate}
            showToast={showToast}
          />
        ))}
      </div>
      )}
    </section>
  );
}
