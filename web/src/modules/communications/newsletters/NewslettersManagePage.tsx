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
import LoadError from '../../../core/LoadError.jsx';
import TabList from '../../../core/TabList.jsx';
import { api } from '../../../core/api.js';
import { tabPanelAttrs } from '../../../core/a11y.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { isAdministrator } from '../../../core/roles.js';
import type { Holder } from '../../../core/roles.js';
import { useToast } from '../../../core/toast.jsx';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { DigestsTab } from './DigestsTab.jsx';
import { MailchimpImportCard } from './MailchimpImportCard.jsx';
import { SendEmailTab } from './SendEmailTab.jsx';
import type { AudienceData, DigestIssue } from './types.js';
import type { DigestListOut, NewsletterAudiencesOut } from '../../../core/apiTypes/index.js';

const TABS = ['send', 'digests'];

export default function NewslettersManagePage({ me, initialTab = '' }: { me?: Holder; initialTab?: string }) {
  usePageTitle('Newsletters & Groups');
  const showToast = useToast();
  // The server lets only an administrator add subscribers.
  const mayImport = isAdministrator(me);
  const [tab, setTab] = useUrlTab('newsletters-manage', mayImport ? [...TABS, 'import'] : TABS, 'send', initialTab);
  const [audiences, setAudiences] = useState<AudienceData>({ lists: [], groups: [] });
  const [loadError, setLoadError] = useState('');
  const [digests, setDigests] = useState<DigestIssue[]>([]);
  const [digestError, setDigestError] = useState<unknown>(null);

  const loadAudiences = useCallback(async () => {
    try {
      const data = await api<NewsletterAudiencesOut>('/api/communications/newsletters/audiences');
      setAudiences({ lists: data.lists || [], groups: data.groups || [] });
      setLoadError('');
    } catch (err) {
      setLoadError((err as Error).message || 'Could not load audiences.');
    }
  }, []);

  const loadDigests = useCallback(async () => {
    try {
      const res = await api<DigestListOut>('/api/communications/newsletters/digests');
      setDigests(res.digests || []);
    } catch (err) {
      setDigestError(err);
    }
  }, []);

  useEffect(() => {
    void loadAudiences();
    void loadDigests();
  }, [loadAudiences, loadDigests]);

  return (
    <section id="section-newsletters-manage">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Newsletters &amp; Groups</h1>
          <p className="muted subtitle">
            Send emails and branded weekly digests to mailing list members and DocketHall groups (users, roles, boards, and departments). Recipients are deduplicated automatically.
          </p>
        </div>
      </div>

      {loadError && <LoadError what="Mailing lists and groups" message={loadError} onRetry={loadAudiences} />}

      <TabList
        label="Newsletters sections"
        prefix="newsletters-manage"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['send', 'Send Email'],
          ['digests', `Weekly Digests (${digests.length})`],
          ...(mayImport ? [['import', 'Import CSV'] as [string, string]] : []),
        ]}
      />

      <div {...tabPanelAttrs('newsletters-manage', tab)}>
        {tab === 'send' && <SendEmailTab audiences={audiences} showToast={showToast} />}
        {tab === 'digests' && (
          <DigestsTab
            audiences={audiences}
            digests={digests}
            setDigests={setDigests}
            loadDigests={loadDigests}
            digestError={digestError}
            setDigestError={setDigestError}
            showToast={showToast}
          />
        )}
        {tab === 'import' && (
          <MailchimpImportCard
            topics={audiences.lists.filter((l) => l.id !== 'all')}
            showToast={showToast}
            onImported={loadAudiences}
          />
        )}
      </div>
    </section>
  );
}
