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
import { handleTabListKeyDown } from '../../core/a11y.js';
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
import NewAgendaCard from './list/NewAgendaCard.jsx';
import PaginatedAgendaSection from './list/PaginatedAgendaSection.jsx';
import ProposalsCard from './list/ProposalsCard.jsx';
import QuickStartCard from './list/QuickStartCard.jsx';
import useAgendaFilters from './list/useAgendaFilters.js';
import useAgendaListData from './list/useAgendaListData.js';
import useNewAgenda from './list/useNewAgenda.js';

const AGENDA_LIST_TABS = ['agendas', 'queue', 'create'];

export default function AgendasListPage({ onNavigate, onBacklogCount, initialTab = 'agendas' }) {
  const [guideOpen, setGuideOpen] = useState(false);
  const [statusErr, setStatusErr] = useState(null);

  const backlogOn = useFeature('agendas', 'backlog');
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const queueOn = backlogOn || proposalsOn;
  const queueLabel = backlogOn && proposalsOn ? 'Backlog & Proposals' : backlogOn ? 'Backlog' : 'Council Proposals';
  const tabs = useMemo(() => AGENDA_LIST_TABS.filter((t) => t !== 'queue' || queueOn), [queueOn]);
  const [tab, setTab] = useUrlTab('agendas', tabs, 'agendas', initialTab);
  const showToast = useToast();
  const form = useNewAgenda(onNavigate);
  const {
    agendas, bodies, categories, templates, submissions, dueBacklogCount, loaded, loadErr, setLoadErr,
    subsErr, notice, loadSubs, loadAll, loadFirst,
  } = useAgendaListData({
    backlogOn, proposalsOn, onBacklogCount, setBody: form.setBody, setMeetingTime: form.setMeetingTime,
  });
  const filters = useAgendaFilters({ agendas, bodies, categories });

  const handleStatusChange = async (a, nextCat) => {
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
      setStatusErr(new Error(`${a.title} was not moved. ${err.message}`));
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
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <h1 style={{ margin: 0 }}>{tab === 'queue' ? (backlogOn ? 'Submission Backlog' : queueLabel) : 'Manage Agendas'}</h1>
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

      <div className="tabs" role="tablist" aria-label="Agendas filter tabs" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'agendas'} tabIndex={tab === 'agendas' ? 0 : -1} type="button" className={`btn sm${tab === 'agendas' ? ' active' : ''}`} onClick={() => setTab('agendas')}>
          Agendas ({agendas.length})
        </button>
        {queueOn && (
        <button role="tab" aria-selected={tab === 'queue'} tabIndex={tab === 'queue' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'queue' ? ' active' : ''}`}
          onClick={() => setTab('queue')}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem' }}
        >
            <span>{queueLabel}</span>
          {(submissions.length + dueBacklogCount) > 0 && (
            <span className="badge" style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>
              {submissions.length + dueBacklogCount}
            </span>
          )}
        </button>
        )}
        <button role="tab" aria-selected={tab === 'create'} tabIndex={tab === 'create' ? 0 : -1} type="button" className={`btn sm${tab === 'create' ? ' active' : ''}`} onClick={() => setTab('create')}>
          + New Agenda
        </button>
      </div>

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
          {backlogOn && <BacklogPage embedded onNavigate={onNavigate} onBacklogCount={onBacklogCount} onAgendasChanged={loadAll} />}
        </>
      )}

      {loaded && tab === 'create' && <NewAgendaCard form={form} bodies={bodies} templates={templates} onNavigate={onNavigate} />}

      {loaded && tab === 'agendas' && (
      <div className="card">
        <p className="muted" style={{ marginTop: 0, fontSize: '.84rem' }}>Changing an agenda&rsquo;s category saves at once.</p>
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
