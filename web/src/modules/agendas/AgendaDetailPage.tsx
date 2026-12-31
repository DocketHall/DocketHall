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
import { api } from '../../core/api.js';
import LoadError from '../../core/LoadError.jsx';
import { refresh } from '../../core/loaded.js';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { isAgendaFinalized, isFinalCategory } from './backlog/agendaRules.js';
import AgendaItemsTab from './AgendaItemsTab.jsx';
import ImportAgendaDialog from './ImportAgendaDialog.jsx';
import { announce } from '../../core/announce.js';
import { holdFocus } from '../../core/holdFocus.js';
import { uploadFile } from '../../core/uploadFile.js';
import { warnUploadCheck } from '../../core/warnPdf.js';
import AgendaCommentsPanel from './detail/AgendaCommentsPanel.jsx';
import AgendaDetailHeader from './detail/AgendaDetailHeader.jsx';
import AgendaStatusSummary from './detail/AgendaStatusSummary.jsx';
import BacklogSuggestions from './detail/BacklogSuggestions.jsx';
import MeetingDetailsCard from './detail/MeetingDetailsCard.jsx';
import MeetingStage from './detail/MeetingStage.jsx';
import NextStep from './detail/NextStep.jsx';
import useGoTo from './detail/useGoTo.js';
import useReadiness from './detail/useReadiness.js';
import PacketStage from './detail/PacketStage.jsx';
import WorkflowTabs from './detail/WorkflowTabs.jsx';
import useAgendaDetail from './detail/useAgendaDetail.js';
import AgendaLoading from './detail/AgendaLoading.jsx';
import useAgendaPageFocus from './detail/useAgendaPageFocus.js';
import useMeetingDetails from './detail/useMeetingDetails.js';
import { meetingChoices } from './detail/meetingChoices.js';
import type { UserPayload } from '../../core/types.js';
import type { BacklogItem, Readiness } from './types.js';
import type { AgendaDetailOut, MinutesUploadedOut, PacketUploadedOut } from '../../core/apiTypes/index.js';

interface PageProps {
  me?: UserPayload | null;
  agendaId: number;
  tab?: string;
  onNavigate: (hash: string) => void;
}

/** Remounted per agenda, so a late response or unsaved edit never carries over to another one. */
export default function AgendaDetailPage(props: PageProps) {
  return <AgendaDetail key={props.agendaId} {...props} />;
}

function AgendaDetail({ me = null, agendaId, tab = 'edit', onNavigate }: PageProps) {
  const {
    agenda, setAgenda, loadError, reload, agendasList, configuredBodies, configuredSections,
    configuredCategories, defaultMeetingTime, postingNoticeHours, backlogMatches,
    dismissBacklog,
  } = useAgendaDetail(agendaId);
  const [busy, setBusy] = useState(false);

  const {
    details, setDetails, saveDetails, saveMsg, setSaveMsg, changeCaptions,
  } = useMeetingDetails(agendaId, agenda, setAgenda);
  const final = isAgendaFinalized(agenda, configuredCategories);
  const { readiness, error: readinessErr, retry } = useReadiness(agenda, !final);
  const goTo = useGoTo();
  const headingRef = useAgendaPageFocus(agendaId, agenda, tab);
  const [importOpen, setImportOpen] = useState(false);
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();

  if (!agenda) {
    return <AgendaLoading loadError={loadError} onRetry={reload} onNavigate={onNavigate} />;
  }

  /** Run one action at a time, so a double click never creates things twice. */
  const runOnce = async (action: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    try {
      await action();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      showToast((err as Error).message || 'Request failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const assignBacklogItem = (it: BacklogItem, copy: boolean | string) => runOnce(async () => {
    const restore = holdFocus();
    await api(`/api/agendas/backlog/${it.id}/assign`, {
      method: 'POST', body: JSON.stringify({ target_agenda_id: agenda.id, copy }),
    });
    showToast(`${copy ? 'Copied' : 'Added'} "${it.title}" to agenda`, 'ok');
    await refresh('/api/agendas');
    restore();
  });

  const handleStandalonePdfUpload = async (kind: string, file: File | undefined) => {
    if (!file) return;
    const isMinutes = kind === 'minutes';
    const endpoint = isMinutes ? `/api/agendas/${agenda.id}/minutes-pdf` : `/api/agendas/${agenda.id}/packet-pdf`;
    const label = isMinutes ? 'minutes' : 'agenda';
    try {
      const stored = await uploadFile<MinutesUploadedOut | PacketUploadedOut>(endpoint, file);
      setSaveMsg({ text: `Uploaded standalone ${label} PDF (${file.name}).`, isError: false });
      announce(`Uploaded standalone ${label} PDF`);
      await refresh('/api/agendas');
      warnUploadCheck(stored.upload_check, file, showToast);
    } catch (err) {
      setSaveMsg({ text: (err as Error).message || 'Upload failed', isError: true, error: err });
    }
  };

  const publish = async () => {
    const nextStatus = configuredCategories.find((c) => isFinalCategory(c.name, configuredCategories))?.name
      || 'Finalized Agendas';
    await runOnce(async () => {
      setAgenda(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`, { method: 'PATCH', body: JSON.stringify({ status: nextStatus }) }));
      announce('Agenda published');
      goTo('agenda-published');  // the button is gone
    });
  };

  const activeTab = (tab === 'contents' || tab === 'live' || tab === 'minutes') ? tab : 'edit';
  const isMeetingStage = activeTab === 'live' || activeTab === 'minutes';
  const setTab = (nextTab: string) => {
    const suffix = nextTab === 'edit' ? '' : `/${nextTab}`;
    onNavigate(`#agendas/${agenda.id}${suffix}`);
  };

  const fix = ({ fix: where, item_id: itemId }: Readiness['problems'][number]) => {
    if (where === 'item') setTab('edit');
    if (where === 'recording') setTab('minutes');
    goTo({ date: 'detail-date-input', recording: 'detail-media-url', item: `agenda-item-${itemId}` }[where]);
  };

  const { unreadableTime, bodyOpts, catNames, showFinalized, logs } = meetingChoices(agenda, configuredBodies, configuredCategories);

  return (
    <section id="section-agendas">
      <AgendaDetailHeader
        me={me}
        agenda={agenda}
        setAgenda={setAgenda}
        headingRef={headingRef}
        catNames={catNames}
        configuredCategories={configuredCategories}
        setSaveMsg={setSaveMsg}
        runOnce={runOnce}
        askConfirm={askConfirm}
        onNavigate={onNavigate}
        handleStandalonePdfUpload={handleStandalonePdfUpload}
      />

      {loadError && <LoadError message={loadError} onRetry={reload} />}

      {(showFinalized || agenda.amended_at || logs.length > 0) && (
        <AgendaStatusSummary
          agenda={agenda}
          showFinalized={showFinalized}
          logs={logs}
          defaultMeetingTime={defaultMeetingTime}
          postingNoticeHours={postingNoticeHours}
        />
      )}

      <MeetingDetailsCard
        agenda={agenda}
        saveMsg={saveMsg}
        details={details}
        setDetails={setDetails}
        busy={busy}
        onSubmit={(e) => { if (busy) e.preventDefault(); else void saveDetails(e, false, setBusy); }}
        bodyOpts={bodyOpts}
        unreadableTime={unreadableTime}
      />

      <NextStep agenda={agenda} final={final} readiness={readiness} activeTab={activeTab} setTab={setTab} />

      {backlogMatches.length > 0 && !final && (
        <BacklogSuggestions
          backlogMatches={backlogMatches}
          busy={busy}
          onDismiss={dismissBacklog}
          assignBacklogItem={assignBacklogItem}
        />
      )}

      <WorkflowTabs activeTab={activeTab} isMeetingStage={isMeetingStage} setTab={setTab} />

      {activeTab === 'edit' && (
        <AgendaItemsTab
          me={me}
          agenda={agenda}
          agendasList={agendasList}
          configuredBodies={configuredBodies}
          configuredSections={configuredSections}
          onAgendaUpdated={setAgenda}
          onNavigate={onNavigate}
          onOpenImportDialog={() => setImportOpen(true)}
        />
      )}
      {activeTab === 'contents' && (
        <PacketStage
          agenda={agenda}
          categories={configuredCategories}
          me={me}
          setAgenda={setAgenda}
          readiness={readiness}
          error={readinessErr}
          retry={retry}
          busy={busy}
          onFix={fix}
          onPublish={publish}
        />
      )}
      {isMeetingStage && (
        <MeetingStage
          agenda={agenda}
          setAgenda={setAgenda}
            onNavigate={onNavigate}
          activeTab={activeTab}
          setTab={setTab}
          recording={{
            details, setDetails, saveMsg, changeCaptions, busy,
            onSubmit: (e) => { if (busy) e.preventDefault(); else void saveDetails(e, true, setBusy); },
          }}
        />
      )}

      <AgendaCommentsPanel agendaId={agenda.id} draft={!final} />

      {importOpen && <ImportAgendaDialog currentAgendaId={agenda.id} onClose={() => setImportOpen(false)} />}
      {confirmDialog}
    </section>
  );
}
