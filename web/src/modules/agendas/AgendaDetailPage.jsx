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

import React, { useEffect, useState } from 'react';
import { categoryBadgeClass, api, toTimeInputValue } from '../../core/api.js';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { isAgendaFinalized } from './BacklogPage.jsx';
import AgendaItemsTab from './AgendaItemsTab.jsx';
import ImportAgendaDialog from './ImportAgendaDialog.jsx';
import LoadError from '../../core/LoadError.jsx';
import { useRecordEdits } from '../../core/recordForm.js';
import { announce } from '../../core/announce.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { agendaReturn } from './agendaReturn.js';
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

/** Remounted per agenda, so a late response or unsaved edit never carries over to another one. */
export default function AgendaDetailPage(props) {
  return <AgendaDetail key={props.agendaId} {...props} />;
}

function AgendaDetail({ me = null, agendaId, tab = 'edit', onNavigate, onBadge }) {
  const {
    agenda, setAgenda, loadErr, setLoadErr, agendasList, configuredBodies, configuredSections,
    configuredCategories, defaultMeetingTime, postingNoticeHours, backlogMatches,
    popupDismissed, setPopupDismissed, loadAll, loadFirst,
  } = useAgendaDetail(agendaId, onBadge);
  const [busy, setBusy] = useState(false);

  const { values: details, changed, setValues: setDetails, markSaved } = useRecordEdits(agendaId, {
    body: agenda?.body || '',
    meeting_date: agenda?.meeting_date || '',
    meeting_time: toTimeInputValue(agenda?.meeting_time),
    media_url: agenda?.media_url || '',
    media_type: agenda?.media_type || '',
    media_transcript: agenda?.media_transcript || '',
    media_captions_confirmed: Boolean(agenda?.media_captions_confirmed),
  }, { within: `/app/agendas/${agendaId}` });
  const [saveMsg, setSaveMsg] = useState(/** @type {import('./types.js').FormMessage} */ ({ text: '', isError: false, error: null }));
  const changeCaptions = async (options, done) => {
    setSaveMsg({ text: '', isError: false });
    try {
      setAgenda(await api(`/api/agendas/${agendaId}/captions`, options));
      announce(done);
      setSaveMsg({ text: `${done}.`, isError: false });
    } catch (err) {
      setSaveMsg({ text: err.message, isError: true, error: err });
    }
  };
  const headingRef = useViewFocus(agendaId, { ready: Boolean(agenda), focusOnMount: true });
  const stageName = { edit: 'Build and Items', contents: 'Packet and Publish', live: 'Live Clerk Console', minutes: 'Minutes' }[tab] || 'Build and Items';
  usePageTitle(agenda ? `${stageName}: ${agenda.title}` : '');
  // Leaving for the list (button or browser Back) returns focus to this agenda's row.
  useEffect(() => () => {
    // The app routes by path (/app/agendas); the URL has already changed when this runs.
    if (/^\/app\/agendas(\/(agendas|queue|create))?\/?$/.test(window.location.pathname)) agendaReturn.id = agendaId;
  }, [agendaId]);
  const [importOpen, setImportOpen] = useState(false);
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const { uploadFile, overrideDialog } = usePdfUpload(me);

  if (!agenda) {
    return (
      <section id="section-agendas">
        {loadErr ? (
          <>
            <button type="button" className="btn sm" style={{ marginBottom: '.75rem' }} onClick={() => onNavigate('#agendas')}><span aria-hidden="true">←</span> Back to Agendas</button>
            <LoadError message={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} />
          </>
        ) : <div className="muted" role="status">Loading agenda…</div>}
      </section>
    );
  }

  /** Run one action at a time, so a double click never creates things twice. */
  const runOnce = async (action) => {
    if (busy) return;
    setBusy(true);
    try {
      await action();
    } catch (err) {
      showToast(err.message || 'Request failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const assignBacklogItem = (it, copy) => runOnce(async () => {
    const restore = holdFocus();
    await api(`/api/agendas/backlog/${it.id}/assign`, {
      method: 'POST', body: JSON.stringify({ target_agenda_id: agenda.id, copy }),
    });
    showToast(`${copy ? 'Copied' : 'Added'} "${it.title}" to agenda`, 'ok');
    await loadAll();
    restore();
  });

  const handleStandalonePdfUpload = async (kind, file) => {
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
      setSaveMsg({ text: err.message || 'Upload failed', isError: true, error: err });
    }
  };

  const activeTab = (tab === 'contents' || tab === 'live' || tab === 'minutes') ? tab : 'edit';
  const isMeetingStage = activeTab === 'live' || activeTab === 'minutes';
  const setTab = (nextTab) => {
    const suffix = nextTab === 'edit' ? '' : `/${nextTab}`;
    onNavigate(`#agendas/${agenda.id}${suffix}`);
  };

  const unreadableTime = agenda.meeting_time && !toTimeInputValue(agenda.meeting_time) ? agenda.meeting_time : '';
  const bodyOpts = [...configuredBodies];
  if (agenda.body && !bodyOpts.includes(agenda.body)) bodyOpts.unshift(agenda.body);

  const catNames = configuredCategories.map(c => c.name);
  if (agenda.status && !catNames.includes(agenda.status)) catNames.unshift(agenda.status);

  const showFinalized = Boolean(agenda.finalized_at && categoryBadgeClass(agenda.status, configuredCategories) === 'badge active');
  const logs = Array.isArray(agenda.activity_log) ? agenda.activity_log : [];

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
      {activeTab === 'contents' && <PacketStage agenda={agenda} me={me} />}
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
