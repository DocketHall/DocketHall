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
import { PERMIT_NOTIFICATION_EVENTS } from './catalog/constants.js';
import { useCatalogAdmin } from './catalog/useCatalogAdmin.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import PortalSettingsForm from './catalog/PortalSettingsForm.jsx';
import PermitCategoriesCard from './catalog/PermitCategoriesCard.jsx';
import ValuationBracketsCard from './catalog/ValuationBracketsCard.jsx';

export default function PermitCatalogAdminPage({ initialTab = '' }: { initialTab?: string }) {
  const keepRef = useKeepFocus();
  const vm = useCatalogAdmin(initialTab);
  const { types, loadError, reload, settingsLoaded, tab, setTab } = vm;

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
      {tab !== 'notifications' && !loadError && !settingsLoaded && <LoadingSkeleton variant="table" label="Loading permit settings…" />}
      {tab === 'portal' && !loadError && settingsLoaded && <PortalSettingsForm vm={vm} />}

      {tab === 'catalog' && !loadError && settingsLoaded && (
      <>
      <PermitCategoriesCard vm={vm} />

      <ValuationBracketsCard vm={vm} />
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
