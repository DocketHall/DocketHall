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
import LoadError from '../../../core/LoadError.jsx';
import TabList from '../../../core/TabList.jsx';
import { api } from '../../../core/api.js';
import { listOf, refresh, together } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { useToast } from '../../../core/toast.jsx';
import { useTab } from '../../../core/address.js';

const PAGES_TABS = ['pages', 'links', 'fees'];
import BusyButton from '../../../core/BusyButton.jsx';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import InfoPagesTab from './InfoPagesTab.jsx';
import QuickLinksTab from './QuickLinksTab.jsx';
import FeesTab from '../fees/FeesTab.jsx';
import { counted } from '../../../core/words.js';
import type { QuickLinkOut, SeededPagesOut, StaffPageOut } from '../../../core/apiTypes/index.js';

export default function PagesManagePage() {
  const keepRef = useKeepFocus();
  const [tab, setTab] = useTab('pages-manage', PAGES_TABS);
  const loadedPages = useApi<StaffPageOut[]>('/api/pages', { fallback: 'Pages could not be loaded' });
  const loadedLinks = useApi<QuickLinkOut[]>('/api/pages/quick-links', { fallback: 'Pages could not be loaded' });
  const { error: loadError, reload } = together(loadedPages, loadedLinks);
  const pages = listOf(loadedPages.data);
  const links = listOf(loadedLinks.data);

  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  // Keyed by tab, which the address decides.
  usePageTitle(({ pages: 'Info Pages', links: 'Quick Links', fees: 'Fee Schedule' } as Record<string, string>)[tab]);

  return (
    <section ref={keepRef} id="section-pages-manage">
      <div className="between gap-below">
        <h1 className="flush">City Pages &amp; Quick Links</h1>
        <div className="actions">
          <BusyButton
            type="button"
            className="btn sm"
            busy={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const res = await api<SeededPagesOut>('/api/pages/seed-legal-templates', { method: 'POST' });
                showToast(
                  res.created?.length
                    ? `Created ${counted(res.created.length, 'hidden draft page')}. Review each one, then publish it.`
                    : 'All legal & accessibility pages already exist',
                  'ok',
                );
                await refresh('/api/pages');
              } catch (err) {
                showToast((err as Error /* api() throws nothing else */).message, 'error');
              } finally {
                setBusy(false);
              }
            }}
          >
            Seed Legal &amp; Accessibility Templates
          </BusyButton>
          <a href="/pages" target="_blank" rel="noreferrer" className="btn sm">View Public Pages &amp; Links<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      {loadError && (
        <LoadError what="Pages and links" message={loadError} onRetry={reload} />
      )}

      <TabList
        label="Website pages sections"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['pages', `City Info Pages (${pages.length})`],
          ['links', `Quick Links (${links.length})`],
          ['fees', 'Fee Schedule'],
        ]}
      />

      {tab === 'pages' && <InfoPagesTab pages={pages} />}

      {tab === 'links' && <QuickLinksTab links={links} />}

      {tab === 'fees' && <FeesTab />}
    </section>
  );
}
