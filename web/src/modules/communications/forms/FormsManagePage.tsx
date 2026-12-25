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

import { useCallback, useRef, type Ref } from 'react';
import type { CityForm } from '../types.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { handleTabListKeyDown } from '../../../core/a11y.js';
import ModuleNotificationsCard from '../../../core/ModuleNotificationsCard.jsx';
import { pushAppUrl } from '../../../core/useUrlTab.js';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { FORM_NOTIFICATION_EVENTS } from './manage/constants.js';
import { useFormsData } from './manage/useFormsData.js';
import { useFormsEditor } from './manage/useFormsEditor.js';
import FormEditor from './manage/FormEditor.jsx';
import FormsList from './manage/FormsList.jsx';
import FormResponses, { type OpenFormVm } from './manage/FormResponses.jsx';

interface FormsManagePageProps {
  initialTab?: string;
  initialFormId?: number | null;
  initialView?: string;
}

export default function FormsManagePage({ initialTab = '', initialFormId = null, initialView = '' }: FormsManagePageProps) {
  const keepRef = useKeepFocus();
  const state = useFormsData({ initialTab });
  const { setSelectedForm, setSubmissions, setSubsError, setSubsLoading } = state;
  // The address already acted on, so that reloading the list does not open a form again.
  const openedRef = useRef('');
  const subsSeqRef = useRef(0);

  const loadSubmissions = useCallback(async (frm: CityForm, pushUrl = true) => {
    const seq = ++subsSeqRef.current;
    setSelectedForm(frm);
    // Never leave another form's responses under this title.
    setSubmissions([]);
    setSubsError('');
    setSubsLoading(true);
    if (pushUrl && typeof location !== 'undefined') {
      const target = `/app/forms-manage/${frm.id}/submissions`;
      openedRef.current = `${frm.id}/submissions`;
      if (location.pathname !== target) pushAppUrl(target);
    }
    try {
      const rows = await fetchAllPages(`/api/forms/${frm.id}/submissions`);
      if (seq === subsSeqRef.current) setSubmissions(rows);
    } catch (err) {
      if (seq === subsSeqRef.current) setSubsError((err as Error /* the request throws nothing else */).message);
    } finally {
      if (seq === subsSeqRef.current) setSubsLoading(false);
    }
  }, [setSelectedForm, setSubmissions, setSubsError, setSubsLoading]);

  const vm = { ...state, ...useFormsEditor(state, loadSubmissions, openedRef, initialFormId, initialView) };
  const { forms, tab, setTab, selectedForm, openNewForm } = vm;

  return (
    <section ref={keepRef as Ref<HTMLElement> /* useKeepFocus is JavaScript, typed from its empty start */} id="section-forms-manage">
      <div className="between gap-below">
        <h1 className="flush">Forms &amp; Opinion Polls</h1>
        <div className="actions">
          {tab !== 'create' && (
            <button type="button" className="btn primary" onClick={openNewForm}>
              + Create Form / Poll
            </button>
          )}
          <a href="/forms" target="_blank" rel="noreferrer" className="btn sm">View Public Forms &amp; Polls<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Forms management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab !== 'notifications'} tabIndex={tab !== 'notifications' ? 0 : -1} type="button" className={`btn sm${tab !== 'notifications' ? ' active' : ''}`} onClick={() => { setSelectedForm(null); setTab('list'); }}>
          Forms &amp; Polls ({forms.length})
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>
      {tab === 'create' && <FormEditor vm={vm} />}

      {tab === 'list' && (
      <>
      <FormsList vm={vm} openedRef={openedRef} loadSubmissions={loadSubmissions} />

      {selectedForm && <FormResponses vm={vm as OpenFormVm /* a form is selected */} loadSubmissions={loadSubmissions} />}
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="forms"
        title="Forms & Polls Email Notifications"
        events={FORM_NOTIFICATION_EVENTS as never[] /* the card is JavaScript, typed from its empty default */}
      />
      )}
    </section>
  );
}
