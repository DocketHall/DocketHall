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
import BacklogPage from './BacklogPage.jsx';
import { useFeature } from '../../core/features.js';
import LoadError from '../../core/LoadError.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement } from '../../core/useViewFocus.js';
import { agendaReturn } from './agendaReturn.js';
import AgendaFilterBar from './list/AgendaFilterBar.jsx';
import AgendaListHeader from './list/AgendaListHeader.jsx';
import AgendaListTabs from './list/AgendaListTabs.jsx';
import NextMeetingDialog from './list/NextMeetingDialog.jsx';
import NewAgendaCard from './list/NewAgendaCard.jsx';
import PaginatedAgendaSection from './list/PaginatedAgendaSection.jsx';
import ProposalsCard from './list/ProposalsCard.jsx';
import QuickStartCard from './list/QuickStartCard.jsx';
import { queueName } from './list/queueName.js';
import useAgendaFilters from './list/useAgendaFilters.js';
import useAgendaListData from './list/useAgendaListData.js';
import useNewAgenda from './list/useNewAgenda.js';

const AGENDA_LIST_TABS = ['agendas', 'queue', 'create'];

interface AgendasListPageProps {
  onNavigate: (hash: string) => void;
  onBadge?: (name: string, count: number) => void;
  initialTab?: string;
}

export default function AgendasListPage({ onNavigate, onBadge, initialTab = 'agendas' }: AgendasListPageProps) {
  const [guideOpen, setGuideOpen] = useState(false);
  const [nextOpen, setNextOpen] = useState(false);

  const backlogOn = useFeature('agendas', 'backlog');
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const queueOn = backlogOn || proposalsOn;
  const queueLabel = queueName(backlogOn, proposalsOn);
  const tabs = useMemo(() => AGENDA_LIST_TABS.filter((t) => t !== 'queue' || queueOn), [queueOn]);
  const [tab, setTab] = useUrlTab('agendas', tabs, 'agendas', initialTab);
  const showToast = useToast();
  const form = useNewAgenda(onNavigate);
  const {
    agendas, bodies, proposalBodies, categories, templates, submissions, dueBacklogCount, loaded, loading, loadError, reload,
    subsErr, loadSubs, loadAll,
  } = useAgendaListData({
    backlogOn, proposalsOn, onBadge, setBody: form.setBody, setMeetingTime: form.setMeetingTime,
  });
  const filters = useAgendaFilters({ agendas, bodies, categories });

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
        title={tab === 'queue' ? (backlogOn ? 'Submission Backlog' : queueLabel) : 'Manage Agendas'}
        agendas={agendas}
        onStartNext={() => setNextOpen(true)}
        onOpenGuide={() => setGuideOpen(true)}
        onNavigate={onNavigate}
      />

      {tab === 'agendas' && <QuickStartCard onOpenGuide={() => setGuideOpen(true)} />}

      {nextOpen && <NextMeetingDialog bodies={bodies} onClose={() => setNextOpen(false)} onNavigate={onNavigate} />}
      {guideOpen && <AgendaQuickGuideModal onClose={() => setGuideOpen(false)} onNavigate={onNavigate} />}

      <AgendaListTabs
        tab={tab}
        setTab={setTab}
        agendaCount={agendas.length}
        queueOn={queueOn}
        queueLabel={queueLabel}
        queueCount={submissions.length + dueBacklogCount}
      />

      {!loaded && (loadError
        ? <div className="card"><LoadError message={loadError} busy={loading} onRetry={reload} /></div>
        : <div className="card muted" role="status">Loading agendas…</div>)}

      {loaded && tab === 'queue' && (
        <>
          {proposalsOn && (
            <ProposalsCard
              submissions={submissions}
              subsErr={subsErr}
              agendas={agendas}
              proposalBodies={proposalBodies}
              categories={categories}
              loadAll={loadAll}
              loadSubs={loadSubs}
              onNavigate={onNavigate}
            />
          )}
          {backlogOn && <BacklogPage embedded onNavigate={onNavigate} onBadge={onBadge} onAgendasChanged={loadAll} />}
        </>
      )}

      {loaded && tab === 'create' && <NewAgendaCard form={form} bodies={bodies} templates={templates} onNavigate={onNavigate} />}

      {loaded && tab === 'agendas' && (
      <div className="card">
        <AgendaFilterBar filters={filters} />

        {filters.groupedSections.map(sec => (
          <PaginatedAgendaSection
            key={sec.name}
            sec={sec}
            onNavigate={onNavigate}
            onReloadAll={loadAll}
            showToast={showToast}
          />
        ))}
      </div>
      )}
    </section>
  );
}
