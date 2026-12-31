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

import React from 'react';
import { LatestBlogPreviewCard, TransparencySnapshotBar } from '../PublicHomeWidgets.jsx';
import DemoGuide from './DemoGuide.jsx';
import ServiceDirectory from './ServiceDirectory.jsx';
import StoreHero from './StoreHero.jsx';
import { isTabOn } from './tabs.js';
import type { HomeContentProps } from './PublicTabContent.jsx';
import OnDemand from '../../core/OnDemand.jsx';

const NotifyMeCard = React.lazy(() => import('../homeWidgets/NotifyMeCard.jsx'));

function HomeBlog({ branding, enabledModules, publicFeatures, selectTab }: Pick<HomeContentProps, 'branding' | 'enabledModules' | 'publicFeatures' | 'selectTab'>) {
  return (
    <LatestBlogPreviewCard
      enabled={
        isTabOn('blog', enabledModules, publicFeatures) &&
        branding.home_blog_enabled !== false
      }
      limit={branding.home_blog_count || 3}
      styleMode={branding.home_blog_style === 'full' ? 'full' : 'cards'}
      heading={branding.home_blog_heading || ''}
      onOpenPost={(slug) => selectTab('blog', slug)}
      onViewAll={() => selectTab('blog')}
    />
  );
}

export default function HomeOverview({
  branding, canEditHomeText, onEditText, selectTab, visibleTabs, me, openAuth,
  enabledModules, publicFeatures, hiddenCards, serviceCategory, setServiceCategory,
}: HomeContentProps) {
  const blog = { branding, enabledModules, publicFeatures, selectTab };
  return (
    <div className="stack-lg">
      {!branding.has_hero_image && (
        <StoreHero
          branding={branding}
          canEditHomeText={canEditHomeText}
          onEditText={onEditText}
          selectTab={selectTab}
          visibleTabs={visibleTabs}
        />
      )}

      {branding.demo_mode && <DemoGuide me={me} openAuth={openAuth} />}

      {branding.home_blog_position === 'above_services' && <HomeBlog {...blog} />}

      <ServiceDirectory
        visibleTabs={visibleTabs}
        serviceCategory={serviceCategory}
        setServiceCategory={setServiceCategory}
        selectTab={selectTab}
      />

      {branding.home_blog_position !== 'above_services' && <HomeBlog {...blog} />}

      {!hiddenCards.has('transparency') && <TransparencySnapshotBar onSelectTab={selectTab} />}

      <OnDemand><NotifyMeCard me={me} /></OnDemand>
    </div>
  );
}
