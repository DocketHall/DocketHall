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

import React, { useCallback, useEffect, useState } from 'react';
import { useFeature } from '../../core/features.js';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import LoadError from '../../core/LoadError.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import BodiesEditor from './prefs/BodiesEditor.jsx';
import CategoriesEditor from './prefs/CategoriesEditor.jsx';
import CoverSheetFields from './prefs/CoverSheetFields.jsx';
import DocumentTemplatesCard from './prefs/DocumentTemplatesCard.jsx';
import MeetingTemplatesCard from './prefs/MeetingTemplatesCard.jsx';
import SectionsEditor from './prefs/SectionsEditor.jsx';
import usePrefsForm from './prefs/usePrefsForm.js';

const AGENDA_PREF_TABS = ['cover', 'structure', 'templates', 'notifications'];

const AGENDA_NOTIFICATION_EVENTS = [
  {
    key: 'agendas_council_submission',
    label: 'New Council Submission',
    description: 'Triggered when a councilmember submits a proposed agenda item.',
  },
  {
    key: 'agendas_public_comment',
    label: 'New Public Comment on Agenda',
    description: 'Triggered when a resident submits an online public comment on a published agenda.',
  },
  {
    key: 'agendas_speaker_signup',
    label: 'New Public Speaker Sign-Up',
    description: 'Triggered when a resident signs up to speak on a published agenda.',
  },
  {
    key: 'agendas_finalized',
    label: 'Agenda Finalized',
    description: 'Triggered when an agenda is moved to a finalized status.',
  },
];

export default function AgendaPrefsPage({ initialTab = '' }) {
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const [tab, setTab] = useUrlTab('preferences-agenda', AGENDA_PREF_TABS, 'cover', initialTab);
  const prefs = usePrefsForm();
  const { msg, loaded, loadErr, saving, loadPrefs, handleSave } = prefs;
  const [templates, setTemplates] = useState([]);
  const [tplLoading, setTplLoading] = useState(true);
  const [tplErr, setTplErr] = useState('');

  usePageTitle({ cover: 'Cover Sheet & Timing', structure: 'Bodies, Sections & Categories', templates: 'Meeting Templates', notifications: 'Email Notifications' }[tab]);

  const loadTemplates = useCallback(async () => {
    setTplLoading(true);
    setTplErr('');
    try {
      const list = await api('/api/agendas/templates');
      setTemplates(Array.isArray(list) ? list : []);
    } catch (e) {
      setTplErr(e.message || 'Templates could not be loaded.');
    } finally {
      setTplLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPrefs();
    loadTemplates();
  }, [loadPrefs, loadTemplates]);

  return (
    <section id="section-preferences-agenda">
      <h1>Agenda Preferences</h1>
      <div className="tabs" role="tablist" aria-label="Agenda settings sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'cover'} tabIndex={tab === 'cover' ? 0 : -1} type="button" className={`btn sm${tab === 'cover' ? ' active' : ''}`} onClick={() => setTab('cover')}>
          Cover Sheet &amp; Timing
        </button>
        <button role="tab" aria-selected={tab === 'structure'} tabIndex={tab === 'structure' ? 0 : -1} type="button" className={`btn sm${tab === 'structure' ? ' active' : ''}`} onClick={() => setTab('structure')}>
          Bodies, Sections &amp; Categories
        </button>
        <button role="tab" aria-selected={tab === 'templates'} tabIndex={tab === 'templates' ? 0 : -1} type="button" className={`btn sm${tab === 'templates' ? ' active' : ''}`} onClick={() => setTab('templates')}>
          Meeting Templates ({templates.length})
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>

      {(tab === 'cover' || tab === 'structure') && !loaded && (
        <div className="card">
          {loadErr ? <LoadError message={loadErr} onRetry={loadPrefs} /> : <div role="status" className="muted">Loading…</div>}
        </div>
      )}

      {(tab === 'cover' || tab === 'structure') && loaded && (
      <div className="card">
        <form onSubmit={handleSave}>
          {tab === 'cover' && <CoverSheetFields prefs={prefs} />}

          {tab === 'structure' && (
          <>
          <BodiesEditor prefs={prefs} />
          <SectionsEditor prefs={prefs} />
          <CategoriesEditor prefs={prefs} />
          </>
          )}

          <BusyButton type="submit" className="btn primary" busy={saving}>Save Preferences</BusyButton>
          {msg.text && !msg.isError && <div className="ok-msg" role="status">{msg.text}</div>}
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            fields={{ city_name: 'pref-city-name', meeting_location: 'pref-meeting-location', meeting_time: 'pref-meeting-time', other_notes: 'pref-other-notes', footer_disclosures: 'pref-footer-disclosures', posting_notice_hours: 'pref-notice-hours' }}
          />
        </form>
      </div>
      )}

      {tab === 'templates' && (
      <>
      <MeetingTemplatesCard templates={templates} tplLoading={tplLoading} tplErr={tplErr} loadTemplates={loadTemplates} />
      <DocumentTemplatesCard />
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="agendas"
        title="Agenda Email Notifications"
        events={AGENDA_NOTIFICATION_EVENTS.filter((e) => proposalsOn || e.key !== 'agendas_council_submission')}
      />
      )}
    </section>
  );
}
