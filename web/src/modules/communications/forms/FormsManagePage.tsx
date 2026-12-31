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

import TabList from '../../../core/TabList.jsx';
import ModuleNotificationsCard from '../../../core/ModuleNotificationsCard.jsx';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { FORM_NOTIFICATION_EVENTS } from './manage/constants.js';
import { useFormsData } from './manage/useFormsData.js';
import { useFormsEditor } from './manage/useFormsEditor.js';
import FormEditor from './manage/FormEditor.jsx';
import FormsList from './manage/FormsList.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import OpenProblem from '../../../core/OpenProblem.jsx';
import FormResponses, { type OpenFormVm } from './manage/FormResponses.jsx';

export default function FormsManagePage() {
  const keepRef = useKeepFocus();
  const state = useFormsData();
  const vm = { ...state, ...useFormsEditor(state) };
  const { forms, tab, setTab, selectedForm, opened } = vm;
  // Until the form in the address is open, an empty one in its place would look like the saved one.
  const notOpen = opened.missing || Boolean(opened.failed) || opened.opening;

  return (
    <section ref={keepRef} id="section-forms-manage">
      <div className="between gap-below">
        <h1 className="flush">Forms &amp; Opinion Polls</h1>
        <div className="actions">
          {tab !== 'create' && (
            <button type="button" className="btn primary" onClick={() => setTab('create')}>
              + Create Form / Poll
            </button>
          )}
          <a href="/forms" target="_blank" rel="noreferrer" className="btn sm">View Public Forms &amp; Polls<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <TabList
        label="Forms management sections"
        tab={tab === 'notifications' ? tab : 'list'}
        onTab={setTab}
        tabs={[
          ['list', `Forms & Polls (${forms.length})`],
          ['notifications', 'Email Notifications'],
        ]}
      />
      {tab === 'create' && (notOpen ? <OpenProblem opened={opened} what="form" /> : <FormEditor vm={vm} />)}
      {tab === 'create' && opened.opening && <LoadingSkeleton label="Loading the form…" />}

      {tab === 'list' && (
      <>
      <FormsList vm={vm} />

      {selectedForm && <FormResponses vm={vm as OpenFormVm /* a form is selected */} />}
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="forms"
        title="Forms & Polls Email Notifications"
        events={FORM_NOTIFICATION_EVENTS}
      />
      )}
    </section>
  );
}
