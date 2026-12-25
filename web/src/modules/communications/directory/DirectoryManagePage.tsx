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

import { useMemo, type Ref } from 'react';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { useFeature } from '../../../core/features.js';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { DIRECTORY_TABS } from './manage/constants.js';
import { useDirectoryData } from './manage/useDirectoryData.js';
import { useDirectoryEditors } from './manage/useDirectoryEditors.js';
import ContactsTab from './manage/ContactsTab.jsx';
import ResourcesTab from './manage/ResourcesTab.jsx';
import BoardsTab from './manage/BoardsTab.jsx';
import FaqsTab from './manage/FaqsTab.jsx';
import LocationsTab from './manage/LocationsTab.jsx';
import DirectoryTabs from './manage/DirectoryTabs.jsx';

export default function DirectoryManagePage({ initialTab = '' }: { initialTab?: string }) {
  const keepRef = useKeepFocus();
  const resourcesOn = useFeature('communications', 'resources');
  const tabs = useMemo(() => DIRECTORY_TABS.filter((t) => t !== 'resources' || resourcesOn), [resourcesOn]);
  const [tab, setTab] = useUrlTab('directory-manage', tabs, 'contacts', initialTab);
  const data = useDirectoryData(resourcesOn);
  const vm = { ...data, ...useDirectoryEditors(data), tab, setTab, tabs, resourcesOn };
  const { loadError, loadAll } = vm;

  // Keyed by tab, which the address decides.
  usePageTitle(({ contacts: 'Directory', resources: 'Local Resources', boards: 'Boards and Commissions', locations: 'Locations and Parks', faqs: 'FAQs' } as Record<string, string>)[tab]);

  return (
    <section ref={keepRef as Ref<HTMLElement> /* useKeepFocus is JavaScript, typed from its empty start */} id="section-directory-manage">
      <div className="between gap-below">
        <h1 className="flush">{tab === 'boards' ? 'Boards & Commissions' : tab === 'faqs' ? 'Public FAQs' : 'Directory & Locations'}</h1>
        <a href="/directory" target="_blank" rel="noreferrer" className="btn sm">View Public Directory<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {loadError && (
        <div role="alert" className="error-msg">
          Could not load: {loadError}.{' '}
          <button type="button" className="btn sm" onClick={loadAll}>Try Again</button>
        </div>
      )}

      <DirectoryTabs vm={vm} />

      {tab === 'contacts' && <ContactsTab vm={vm} />}

      {tab === 'resources' && <ResourcesTab vm={vm} />}

      {tab === 'boards' && <BoardsTab vm={vm} />}

      {tab === 'faqs' && <FaqsTab vm={vm} />}

      {tab === 'locations' && <LocationsTab vm={vm} />}
    </section>
  );
}
