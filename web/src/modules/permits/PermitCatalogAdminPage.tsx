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

import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import LoadError from '../../core/LoadError.jsx';
import TabList from '../../core/TabList.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useApi } from '../../core/useApi.js';
import { useTab } from '../../core/address.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { listOf } from '../../core/loaded.js';
import { PERMIT_ADMIN_TABS, PERMIT_NOTIFICATION_EVENTS } from './catalog/constants.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import PortalSettingsForm from './catalog/PortalSettingsForm.jsx';
import PermitCategoriesCard from './catalog/PermitCategoriesCard.jsx';
import ValuationBracketsCard from './catalog/ValuationBracketsCard.jsx';
import type { PortalSettingsOut, StaffCatalogOut } from '../../core/apiTypes/index.js';

const TITLES: Record<string, string> = { catalog: 'Catalog', portal: 'Portal Settings', notifications: 'Notifications' };

export default function PermitCatalogAdminPage() {
  const keepRef = useKeepFocus();
  const { data, error: loadError, reload, change } = useApi<StaffCatalogOut>('/api/permits/admin/catalog', { fallback: 'The permit settings could not be loaded.' });
  const [tab, setTab] = useTab('preferences-permits', PERMIT_ADMIN_TABS);
  usePageTitle(TITLES[tab]);
  const settings = data?.settings;
  const types = listOf(data?.types);
  const putSettings = (saved: PortalSettingsOut) => change((now) => ({ ...now, settings: saved }));

  return (
    <section ref={keepRef} id="section-permits-catalog-admin">
      <div className="between page-heading">
        <h1>Permit Preferences</h1>
        <a href="/permits" target="_blank" rel="noreferrer" className="btn sm">Open Public Permits Page<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <TabList
        label="Permit catalog sections"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['catalog', `Permit Catalog & Fees (${types.length})`],
          ['portal', 'Portal Instructions & Links'],
          ['notifications', 'Email Notifications'],
        ]}
      />

      {/* Settings that were not read must not be saved over. */}
      {loadError && tab !== 'notifications' && (
        <LoadError message={loadError} onRetry={reload} />
      )}
      {tab !== 'notifications' && !loadError && !settings && <LoadingSkeleton variant="table" label="Loading permit settings…" />}
      {tab === 'portal' && !loadError && settings && <PortalSettingsForm settings={settings} onSaved={putSettings} />}

      {tab === 'catalog' && !loadError && settings && (
      <>
      <PermitCategoriesCard types={types} uses={listOf(data?.uses)} />

      <ValuationBracketsCard settings={settings} onSaved={putSettings} />
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="permits"
        title="Permit Email Notifications"
        events={PERMIT_NOTIFICATION_EVENTS}
      />
      )}
    </section>
  );
}
