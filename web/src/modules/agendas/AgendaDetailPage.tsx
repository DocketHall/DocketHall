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
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { isAgendaFinalized } from './BacklogPage.jsx';
import AgendaItemsTab from './AgendaItemsTab.jsx';
import ImportAgendaDialog from './ImportAgendaDialog.jsx';
import { announce } from '../../core/announce.js';
import { confirmCategoryChange } from './agendaStatus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { usePdfUpload } from '../../core/usePdfUpload.js';
import { warnUploadCheck } from '../../core/warnPdf.js';
import AgendaCommentsPanel from './detail/AgendaCommentsPanel.jsx';
import AgendaDetailHeader from './detail/AgendaDetailHeader.jsx';
import AgendaStatusSummary from './detail/AgendaStatusSummary.jsx';
import BacklogSuggestions from './detail/BacklogSuggestions.jsx';
import MeetingDetailsForm from './detail/MeetingDetailsForm.jsx';
import MeetingStage from './detail/MeetingStage.jsx';
import PacketStage from './detail/PacketStage.jsx';
import WorkflowTabs from './detail/WorkflowTabs.jsx';
import useAgendaDetail from './detail/useAgendaDetail.js';
import AgendaLoading from './detail/AgendaLoading.jsx';
import useAgendaPageFocus from './detail/useAgendaPageFocus.js';
import useMeetingDetails from './detail/useMeetingDetails.js';
import { meetingChoices } from './detail/meetingChoices.js';
import type { UserPayload } from '../../core/types.js';
import type { BacklogItem } from './types.js';

interface PageProps {
  me?: UserPayload | null;
  agendaId: number;
  tab?: string;
  onNavigate: (hash: string) => void;
  onBadge?: (name: string, count: number) => void;
}

/** Remounted per agenda, so a late response or unsaved edit never carries over to another one. */
export default function AgendaDetailPage(props: PageProps) {
  return <AgendaDetail key={props.agendaId} {...props} />;
}

function AgendaDetail({ me = null, agendaId, tab = 'edit', onNavigate, onBadge }: PageProps) {
  const {
    agenda, setAgenda, loadErr, setLoadErr, agendasList, configuredBodies, configuredSections,
    configuredCategories, defaultMeetingTime, postingNoticeHours, backlogMatches,
    popupDismissed, setPopupDismissed, loadAll, loadFirst,
  } = useAgendaDetail(agendaId, onBadge);
  const [busy, setBusy] = useState(false);

  const {
    details, changed, setDetails, markSaved, saveMsg, setSaveMsg, changeCaptions,
  } = useMeetingDetails(agendaId, agenda, setAgenda);
  const headingRef = useAgendaPageFocus(agendaId, agenda, tab);
  const [importOpen, setImportOpen] = useState(false);
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const { uploadFile, overrideDialog } = usePdfUpload(me);

  if (!agenda) {
    return <AgendaLoading loadErr={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} onNavigate={onNavigate} />;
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
    await loadAll();
    restore();
  });

  const handleStandalonePdfUpload = async (kind: string, file: File | undefined) => {
    if (!file) return;
    const isMinutes = kind === 'minutes';
    const endpoint = isMinutes ? `/api/agendas/${agenda.id}/minutes-pdf` : `/api/agendas/${agenda.id}/packet-pdf`;
    const label = isMinutes ? 'minutes' : 'agenda';
    try {
      const stored = await uploadFile(endpoint, file);
      setSaveMsg({ text: `Uploaded standalone ${label} PDF (${file.name}).`, isError: false });
      announce(`Uploaded standalone ${label} PDF`);
      await loadAll();
      warnUploadCheck(stored?.upload_check, file, showToast);
    } catch (err) {
      setSaveMsg({ text: (err as Error).message || 'Upload failed', isError: true, error: err });
    }
  };

  const publish = async () => {
    const nextStatus = configuredCategories.find((c) => c.warn_on_leave || c.name.toLowerCase().startsWith('finalized'))?.name
      || 'Finalized Agendas';
    if (!(await confirmCategoryChange({
      agenda, nextStatus, categories: configuredCategories, noticeHours: postingNoticeHours, defaultMeetingTime,
    }))) return;
    await runOnce(async () => {
      setAgenda(await api(`/api/agendas/${agenda.id}`, { method: 'PATCH', body: JSON.stringify({ status: nextStatus }) }));
      announce('Agenda published');
    });
  };

  const activeTab = (tab === 'contents' || tab === 'live' || tab === 'minutes') ? tab : 'edit';
  const isMeetingStage = activeTab === 'live' || activeTab === 'minutes';
  const setTab = (nextTab: string) => {
    const suffix = nextTab === 'edit' ? '' : `/${nextTab}`;
    onNavigate(`#agendas/${agenda.id}${suffix}`);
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
        postingNoticeHours={postingNoticeHours}
        defaultMeetingTime={defaultMeetingTime}
        activeTab={activeTab}
        loadAll={loadAll}
        setSaveMsg={setSaveMsg}
        runOnce={runOnce}
        askConfirm={askConfirm}
        onNavigate={onNavigate}
        handleStandalonePdfUpload={handleStandalonePdfUpload}
      />

      {(showFinalized || agenda.amended_at || logs.length > 0) && (
        <AgendaStatusSummary
          agenda={agenda}
          showFinalized={showFinalized}
          logs={logs}
          defaultMeetingTime={defaultMeetingTime}
          postingNoticeHours={postingNoticeHours}
        />
      )}

      <MeetingDetailsForm
        agenda={agenda}
        setAgenda={setAgenda}
        details={details}
        changed={changed}
        setDetails={setDetails}
        markSaved={markSaved}
        busy={busy}
        setBusy={setBusy}
        saveMsg={saveMsg}
        setSaveMsg={setSaveMsg}
        changeCaptions={changeCaptions}
        bodyOpts={bodyOpts}
        unreadableTime={unreadableTime}
      />

      {backlogMatches.length > 0 && !popupDismissed && !isAgendaFinalized(agenda, configuredCategories) && (
        <BacklogSuggestions
          backlogMatches={backlogMatches}
          busy={busy}
          setPopupDismissed={setPopupDismissed}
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
          onRefreshAgenda={loadAll}
        />
      )}
      {activeTab === 'contents' && <PacketStage agenda={agenda} me={me} setAgenda={setAgenda} onPublish={publish} />}
      {isMeetingStage && (
        <MeetingStage
          me={me}
          agenda={agenda}
          setAgenda={setAgenda}
          loadAll={loadAll}
          onNavigate={onNavigate}
          activeTab={activeTab}
          setTab={setTab}
        />
      )}

      <AgendaCommentsPanel agendaId={agenda.id} />

      <ImportAgendaDialog
        open={importOpen}
        currentAgendaId={agenda.id}
        onClose={() => setImportOpen(false)}
        onImported={loadAll}
      />
      {confirmDialog}
      {overrideDialog}
    </section>
  );
}
