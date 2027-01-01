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
import { FORM_NOTIFICATION_EVENTS, FORM_TABS } from './manage/constants.js';
import { useMatch, useNavigate } from 'react-router';
import { useTab } from '../../../core/address.js';
import { listOf, refresh, type Loaded } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import type { StaffFormOut } from '../../../core/apiTypes/index.js';
import type { CityForm } from '../types.js';
import { useFormRecord } from '../useFormRecord.js';
import FormEditor from './manage/FormEditor.jsx';
import FormsList from './manage/FormsList.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import OpenProblem from '../../../core/OpenProblem.jsx';
import FormResponses from './manage/FormResponses.jsx';

/** The form that the address names, to edit it. */
function useEditedForm(all: Loaded<StaffFormOut[]>, elsewhere: boolean) {
  const { record, visit, address, open } = useFormRecord<CityForm>('forms-manage', { items: listOf(all.data), ready: !all.asking && !all.error, elsewhere });
  // A list that was not read says nothing about whether the form is there.
  const notRead = !record && address.opening && all.error;
  const opened = notRead ? { missing: false, failed: notRead, opening: all.asking, retry: () => { void all.reload(); } } : address;
  return { record, visit, opened, open };
}

export default function FormsManagePage() {
  const keepRef = useKeepFocus();
  const allForms = useApi<StaffFormOut[]>('/api/forms', { fallback: 'Forms could not be loaded.' });
  const forms = listOf(allForms.data);
  // /app/forms-manage/7 edits form 7, and /app/forms-manage/7/submissions shows what it was sent.
  const navigate = useNavigate();
  const answersTo = Number(useMatch('/app/forms-manage/:id/submissions')?.params.id) || null;
  const [tab, setTab] = useTab('forms-manage', FORM_TABS, { ofRecord: answersTo ? 'list' : 'create' });

  const { record, visit, opened, open } = useEditedForm(allForms, Boolean(answersTo));
  // Until the form in the address is open, an empty one in its place would look like the saved one.
  const notOpen = opened.missing || Boolean(opened.failed) || opened.opening;
  const editHeadingRef = useViewFocus(tab === 'create' ? record?.id || 'new' : null);

  const selectedForm = forms.find((f) => f.id === answersTo);
  const responsesHeadingRef = useViewFocus(selectedForm?.id);
  const showResponses = (id: number | null) => {
    if (id === null) setTab('list', { saved: true });
    else if (id === selectedForm?.id) void refresh(`/api/forms/${id}/submissions`); // pressed again, to see what has come in
    else void navigate(`/app/forms-manage/${id}/submissions`);
  };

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
      {tab === 'create' && (notOpen ? <OpenProblem opened={opened} what="form" /> : (
        <FormEditor key={visit} saved={record} headingRef={editHeadingRef} onClose={(options) => setTab('list', options)} />
      ))}
      {tab === 'create' && opened.opening && <LoadingSkeleton label="Loading the form…" />}

      {tab === 'list' && (
      <>
      <FormsList forms={forms} error={allForms.error} onRetry={allForms.reload} selectedId={selectedForm?.id} onEdit={open} onResponses={showResponses} />

      {selectedForm && <FormResponses form={selectedForm} headingRef={responsesHeadingRef} onClose={() => setTab('list')} />}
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
