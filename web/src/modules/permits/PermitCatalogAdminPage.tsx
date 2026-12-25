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

import type { ComponentProps, ComponentType } from 'react';
import type { RefCallback } from 'react';
import { handleTabListKeyDown } from '../../core/a11y.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { PERMIT_NOTIFICATION_EVENTS } from './catalog/constants.js';
import { useCatalogAdmin } from './catalog/useCatalogAdmin.js';
import PortalSettingsForm from './catalog/PortalSettingsForm.jsx';
import PermitCategoriesCard from './catalog/PermitCategoriesCard.jsx';
import ValuationBracketsCard from './catalog/ValuationBracketsCard.jsx';

// The card is JavaScript, and its default makes TypeScript think it takes no events.
const NotificationsCard = ModuleNotificationsCard as ComponentType<
  Omit<ComponentProps<typeof ModuleNotificationsCard>, 'events'> & { events: typeof PERMIT_NOTIFICATION_EVENTS }
>;

export default function PermitCatalogAdminPage({ initialTab = '' }: { initialTab?: string }) {
  const keepRef = useKeepFocus() as RefCallback<HTMLElement>; // the hook is JavaScript and does not say what it holds
  const vm = useCatalogAdmin(initialTab);
  const { types, loadError, loadFirst, tab, setTab } = vm;

  return (
    <section ref={keepRef} id="section-permits-catalog-admin">
      <div className="between page-heading">
        <h1>Permit Preferences</h1>
        <a href="/permits" target="_blank" rel="noreferrer" className="btn sm">Open Public Permits Page<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <div className="tabs" role="tablist" aria-label="Permit catalog sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'catalog'} tabIndex={tab === 'catalog' ? 0 : -1} type="button" className={`btn sm${tab === 'catalog' ? ' active' : ''}`} onClick={() => setTab('catalog')}>
          Permit Catalog &amp; Fees ({types.length})
        </button>
        <button role="tab" aria-selected={tab === 'portal'} tabIndex={tab === 'portal' ? 0 : -1} type="button" className={`btn sm${tab === 'portal' ? ' active' : ''}`} onClick={() => setTab('portal')}>
          Portal Instructions &amp; Links
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>

      {/* Settings that were not read must not be saved over. */}
      {loadError && tab !== 'notifications' && (
        <div role="alert" className="error-msg">
          {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadFirst}>Try Again</button>
        </div>
      )}
      {tab === 'portal' && !loadError && <PortalSettingsForm vm={vm} />}

      {tab === 'catalog' && !loadError && (
      <>
      <PermitCategoriesCard vm={vm} />

      <ValuationBracketsCard vm={vm} />
      </>
      )}

      {tab === 'notifications' && (
      <NotificationsCard
        moduleId="permits"
        title="Permit Email Notifications"
        events={PERMIT_NOTIFICATION_EVENTS}
      />
      )}
    </section>
  );
}
