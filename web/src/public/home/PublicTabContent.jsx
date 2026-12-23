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
import ModulePage from './ModulePage.jsx';
import PublicAiAssistant from './PublicAiAssistantLazy.js';

const BlogPublicTab = lazy(() => import('../../modules/blog/BlogPublicTab.jsx'));
const GalleryPublicTab = lazy(() => import('../../modules/gallery/GalleryPublicTab.jsx'));
const HelpPublicTab = lazy(() => import('../HelpPublicTab.jsx'));
const AgendasPublicTab = lazy(() => import('../AgendasPublicTab.jsx'));
const ComplaintsPublicTab = lazy(() => import('../ComplaintsPublicTab.jsx'));
const CalendarPublicTab = lazy(() => import('../CalendarPublicTab.jsx'));
const ReservePublicTab = lazy(() => import('../ReservePublicTab.jsx'));
const PayBillsPublicTab = lazy(() => import('../PayBillsPublicTab.jsx'));
const FormsPublicTab = lazy(() => import('../PagesAndFormsPublicTabs.jsx').then((m) => ({ default: m.FormsPublicTab })));
const PagesPublicTab = lazy(() => import('../PagesAndFormsPublicTabs.jsx').then((m) => ({ default: m.PagesPublicTab })));
const DirectoryPublicTab = lazy(() => import('../DirectoryAndNoticesPublicTabs.jsx').then((m) => ({ default: m.DirectoryPublicTab })));
const NoticesPublicTab = lazy(() => import('../DirectoryAndNoticesPublicTabs.jsx').then((m) => ({ default: m.NoticesPublicTab })));
const CodePublicTab = lazy(() => import('../CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.CodePublicTab })));
const PermitsPublicTab = lazy(() => import('../CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.PermitsPublicTab })));
const RecordsPublicTab = lazy(() => import('../CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.RecordsPublicTab })));
const TransparencyPublicTab = lazy(() => import('../CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.TransparencyPublicTab })));

function CivicTabs({ activeTab, activeItemSlug, selectTab, me, openAuth, branding, publicFeatures }) {
  return (
    <>
      {activeTab === 'help' && <HelpPublicTab />}
      {activeTab === 'agendas' && (
        <AgendasPublicTab
          me={me}
          onRequireAuth={openAuth}
          initialItemId={activeItemSlug}
          onItemChange={(id) => selectTab('agendas', id)}
        />
      )}
      {activeTab === 'permits' && <PermitsPublicTab me={me} onRequireAuth={openAuth} />}
      {activeTab === 'codification' && <CodePublicTab branding={branding} initialSection={activeItemSlug} />}
      {activeTab === 'records' && <RecordsPublicTab me={me} features={publicFeatures.records || {}} />}
      {activeTab === 'complaints' && (
        <ComplaintsPublicTab
          me={me}
          onRequireAuth={openAuth}
          features={publicFeatures.complaints || {}}
          initialItemId={activeItemSlug}
          onItemChange={(id) => selectTab('complaints', id)}
        />
      )}
    </>
  );
}

function BookingTabs({ activeTab, activeItemSlug, selectTab, me, enabledModules, switches, tabAllowed, setReserveTitle }) {
  return (
    <>
      {activeTab === 'calendar' && (
        <CalendarPublicTab
          me={me}
          features={{ ...switches.calendar, ...switches.reservations }}
          mode="calendar"
          onBrowseRentals={tabAllowed('reserve') ? () => selectTab('reserve') : null}
        />
      )}
      {activeTab === 'reserve' && (
        <ReservePublicTab
          me={me}
          features={switches.reservations}
          modules={enabledModules}
          slug={activeItemSlug}
          onSelect={(slug) => selectTab('reserve', slug)}
          onTitle={setReserveTitle}
        />
      )}
    </>
  );
}

function CommunityTabs({ activeTab, activeItemSlug, selectTab, me, publicFeatures }) {
  return (
    <>
      {activeTab === 'notices' && (
        <NoticesPublicTab
          me={me}
          features={publicFeatures.communications || {}}
          initialItemId={activeItemSlug}
          onItemChange={(id) => selectTab('notices', id)}
        />
      )}
      {activeTab === 'blog' && (
        <BlogPublicTab
          me={me}
          initialPostSlug={activeItemSlug}
          onSlugChange={(slug) => selectTab('blog', slug)}
        />
      )}
      {activeTab === 'gallery' && (
        <GalleryPublicTab
          me={me}
          initialAlbumSlug={activeItemSlug}
          onSlugChange={(slug) => selectTab('gallery', slug)}
        />
      )}
      {activeTab === 'directory' && (
        <DirectoryPublicTab
          features={publicFeatures.communications || {}}
          initialItemId={activeItemSlug}
          onItemChange={(id) => selectTab('directory', id)}
        />
      )}
      {activeTab === 'forms' && (
        <FormsPublicTab
          me={me}
          initialItemId={activeItemSlug}
          onItemChange={(id) => selectTab('forms', id)}
        />
      )}
      {activeTab === 'pages' && (
        <PagesPublicTab
          initialItemId={activeItemSlug}
          onItemChange={(id) => selectTab('pages', id)}
        />
      )}
    </>
  );
}

function ServiceTabs({ activeTab, publicFeatures, hiddenCards }) {
  return (
    <>
      {activeTab === 'pay' && <PayBillsPublicTab features={publicFeatures.citations} />}
      {activeTab === 'utilities' && <PayBillsPublicTab billType="utility" features={publicFeatures.citations} />}
      {activeTab === 'citations' && <PayBillsPublicTab billType="citation" features={publicFeatures.citations} />}
      {activeTab === 'transparency' && !hiddenCards.has('transparency') && <TransparencyPublicTab />}
      {activeTab === 'assistant' && !hiddenCards.has('assistant') && <PublicAiAssistant activeTab="assistant" embedded />}
    </>
  );
}

export default function PublicTabContent(props) {
  const { activeTab, activeItemSlug, activeTabHeading, selectTab, visibleTabs, me, openAuth, publicFeatures, t } = props;
  const icon = visibleTabs.find((vt) => vt.id === activeTab)?.icon || activeTab;
  return (
    <Suspense fallback={
      <div className="card" role="status">
        <span className="sr-only">Loading…</span>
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
      {activeTabHeading && !(activeTab === 'reserve' && activeItemSlug) && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem' }}>
          <ServiceIcon id={icon} size={22} badge />
          <h1 style={{ margin: 0, fontSize: '1.75rem' }}>{activeTabHeading}</h1>
        </div>
      )}
        <CivicTabs {...props} />
        <BookingTabs {...props} />
        <CommunityTabs {...props} />
        <ServiceTabs {...props} />
        <ModulePage
          id={activeTab}
          me={me}
          slug={activeItemSlug}
          onSelect={(slug) => selectTab(activeTab, slug)}
          features={publicFeatures[activeTab] || {}}
          onRequireAuth={openAuth}
        />
    </div>
    </Suspense>
  );
}
