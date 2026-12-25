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
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import AgendaQuickGuideModal from './AgendaQuickGuideModal.jsx';
import BacklogPage from './BacklogPage.jsx';
import { useFeature } from '../../core/features.js';
import LoadError from '../../core/LoadError.jsx';
import { confirmCategoryChange } from './agendaStatus.js';
import { useUrlTab } from '../../core/useUrlTab.js';
import { announce } from '../../core/announce.js';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { focusElement } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { agendaReturn } from './agendaReturn.js';
import AgendaFilterBar from './list/AgendaFilterBar.jsx';
import AgendaListTabs from './list/AgendaListTabs.jsx';
import NewAgendaCard from './list/NewAgendaCard.jsx';
import PaginatedAgendaSection from './list/PaginatedAgendaSection.jsx';
import ProposalsCard from './list/ProposalsCard.jsx';
import QuickStartCard from './list/QuickStartCard.jsx';
import { queueName } from './list/queueName.js';
import useAgendaFilters from './list/useAgendaFilters.js';
import useAgendaListData from './list/useAgendaListData.js';
import useNewAgenda from './list/useNewAgenda.js';
import type { UserPayload } from '../../core/types.js';
import type { AgendaSummary } from './types.js';

const AGENDA_LIST_TABS = ['agendas', 'queue', 'create'];

interface AgendasListPageProps {
  me?: UserPayload | null;
  onNavigate: (hash: string) => void;
  onBadge?: (name: string, count: number) => void;
  initialTab?: string;
}

export default function AgendasListPage({ me = null, onNavigate, onBadge, initialTab = 'agendas' }: AgendasListPageProps) {
  const [guideOpen, setGuideOpen] = useState(false);
  const [statusErr, setStatusErr] = useState<Error | null>(null);

  const backlogOn = useFeature('agendas', 'backlog');
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const queueOn = backlogOn || proposalsOn;
  const queueLabel = queueName(backlogOn, proposalsOn);
  const tabs = useMemo(() => AGENDA_LIST_TABS.filter((t) => t !== 'queue' || queueOn), [queueOn]);
  const [tab, setTab] = useUrlTab('agendas', tabs, 'agendas', initialTab);
  const showToast = useToast();
  const form = useNewAgenda(onNavigate);
  const {
    agendas, bodies, categories, templates, submissions, dueBacklogCount, loaded, loadErr, setLoadErr,
    subsErr, notice, loadSubs, loadAll, loadFirst,
  } = useAgendaListData({
    backlogOn, proposalsOn, onBadge, setBody: form.setBody, setMeetingTime: form.setMeetingTime,
  });
  const filters = useAgendaFilters({ agendas, bodies, categories });

  const handleStatusChange = async (a: AgendaSummary, nextCat: string) => {
    setStatusErr(null);
    if (nextCat === a.status) return;
    if (!(await confirmCategoryChange({
      agenda: a, nextStatus: nextCat, categories, noticeHours: notice.hours, defaultMeetingTime: notice.time,
    }))) return;
    try {
      await api(`/api/agendas/${a.id}`, { method: 'PATCH', body: JSON.stringify({ status: nextCat }) });
      const restore = holdFocus();
      await loadAll();
      announce(`${a.title} moved to ${nextCat || 'no category'}`);
      restore();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setStatusErr(new Error(`${a.title} was not moved. ${(err as Error).message}`));
    }
  };

  usePageTitle(tab === 'queue' ? queueLabel : tab === 'create' ? 'New Agenda' : '');

  useEffect(() => {
    if (!loaded || agendaReturn.id === null) return;
    const id = agendaReturn.id;
    agendaReturn.id = null;
    focusElement(document.querySelector(`[data-focus-key="agenda-open-${id}"]`)
      || document.querySelector('#section-agendas h1'));
  }, [loaded]);

  const hasAnyAgenda = agendas.length > 0;
  const hasFinalizedAgenda = agendas.some(a => {
    const cfg = categories.find(c => c.name === a.status);
    return Boolean(cfg?.warn_on_leave || (a.status || '').toLowerCase().startsWith('finalized'));
  });
  const hasTemplate = templates.length > 0;
  return (
    <section id="section-agendas">
      <div className="between gap-below">
        <h1 className="flush">{tab === 'queue' ? (backlogOn ? 'Submission Backlog' : queueLabel) : 'Manage Agendas'}</h1>
        <div className="actions">
          <button type="button" className="btn sm" onClick={() => onNavigate('#preferences-agenda')}>
            Boards &amp; Templates
          </button>
          <button type="button" className="btn sm" onClick={() => setGuideOpen(true)}>
            Clerk &amp; Council Quick Guide
          </button>
        </div>
      </div>

      <QuickStartCard
        hasAnyAgenda={hasAnyAgenda}
        hasTemplate={hasTemplate}
        hasFinalizedAgenda={hasFinalizedAgenda}
        queueOn={queueOn}
        backlogOn={backlogOn}
        proposalsOn={proposalsOn}
        queueLabel={queueLabel}
        setTab={setTab}
        onOpenGuide={() => setGuideOpen(true)}
        onNavigate={onNavigate}
      />

      <AgendaQuickGuideModal open={guideOpen} onClose={() => setGuideOpen(false)} onNavigate={onNavigate} />

      <AgendaListTabs
        tab={tab}
        setTab={setTab}
        agendaCount={agendas.length}
        queueOn={queueOn}
        queueLabel={queueLabel}
        queueCount={submissions.length + dueBacklogCount}
      />

      <FormError error={statusErr} />

      {!loaded && (loadErr
        ? <div className="card"><LoadError message={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} /></div>
        : <div className="card muted" role="status">Loading agendas…</div>)}

      {loaded && tab === 'queue' && (
        <>
          {proposalsOn && (
            <ProposalsCard
              submissions={submissions}
              subsErr={subsErr}
              agendas={agendas}
              categories={categories}
              loadAll={loadAll}
              loadSubs={loadSubs}
              onNavigate={onNavigate}
            />
          )}
          {backlogOn && <BacklogPage me={me} embedded onNavigate={onNavigate} onBadge={onBadge} onAgendasChanged={loadAll} />}
        </>
      )}

      {loaded && tab === 'create' && <NewAgendaCard form={form} bodies={bodies} templates={templates} onNavigate={onNavigate} />}

      {loaded && tab === 'agendas' && (
      <div className="card">
        <p className="muted flush-top small-text">Changing an agenda&rsquo;s category saves at once.</p>
        <AgendaFilterBar filters={filters} agendas={agendas} categories={categories} />

        {filters.groupedSections.map(sec => (
          <PaginatedAgendaSection
            key={sec.name}
            sec={sec}
            categories={categories}
            onNavigate={onNavigate}
            onStatusChange={handleStatusChange}
            onReloadAll={loadAll}
            showToast={showToast}
          />
        ))}
      </div>
      )}
    </section>
  );
}
