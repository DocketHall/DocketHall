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

import React, { Suspense, lazy } from 'react';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import ModulePage from './ModulePage.jsx';
import { findTab } from './tabs.js';

const HelpPublicTab = lazy(() => import('../HelpPublicTab.jsx'));
const PayBillsPublicTab = lazy(() => import('../PayBillsPublicTab.jsx'));
const TransparencyPublicTab = lazy(() => import('../transparency/TransparencyPublicTab.jsx'));

/** The page for an address: a module's own, or one that belongs to no module. */
function CurrentPage(props) {
  const { activeTab, activeItemSlug, selectTab, me, openAuth, publicFeatures, switches, hiddenCards } = props;
  const page = {
    me,
    slug: activeItemSlug,
    onSelect: (slug) => selectTab(activeTab, slug),
    onRequireAuth: openAuth,
  };
  const tab = findTab(activeTab);
  if (tab) {
    const { branding, enabledModules, tabAllowed, setReserveTitle } = props;
    return (
      <tab.Page
        {...tab.props({
          ...page, features: publicFeatures[tab.moduleId] || {}, publicFeatures, switches, branding, enabledModules,
          tabAllowed, selectTab, setReserveTitle,
        })}
      />
    );
  }
  if (activeTab === 'help') return <HelpPublicTab />;
  if (activeTab === 'pay') return <PayBillsPublicTab me={me} publicFeatures={publicFeatures} />;
  if (activeTab === 'transparency') return hiddenCards.has('transparency') ? null : <TransparencyPublicTab />;
  return <ModulePage id={activeTab} {...page} features={publicFeatures[activeTab] || {}} />;
}

export default function PublicTabContent(props) {
  const { activeTab, activeItemSlug, activeTabHeading, selectTab, visibleTabs, t } = props;
  const icon = visibleTabs.find((vt) => vt.id === activeTab)?.icon || activeTab;
  return (
    <Suspense fallback={
      <div className="card">
        <LiveStatus className="sr-only">Loading…</LiveStatus>
        <div className="skeleton" style={{ height: 28, width: '40%', marginBottom: '.75rem' }} />
        <div className="skeleton" style={{ height: 120 }} />
      </div>
    }>
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div>
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            selectTab('overview');
          }}
          className="page-back-link"
        >
          <span aria-hidden="true">← </span>{t('← All Public Services').replace(/^←\s*/, '')}
        </a>
      </div>
      {activeTabHeading && !(findTab(activeTab)?.headsOwnItems && activeItemSlug) && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem' }}>
          <ServiceIcon id={icon} size={22} badge />
          <h1 style={{ margin: 0, fontSize: '1.75rem' }}>{activeTabHeading}</h1>
        </div>
      )}
        <CurrentPage {...props} />
    </div>
    </Suspense>
  );
}
