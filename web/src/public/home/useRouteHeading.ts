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

import { useEffect, useMemo, useRef, useState } from 'react';
import { setSectionTitle } from '../../core/pageTitle.js';
import { fallbackHeading } from './tabs.js';
import type { CatalogState, PublicBranding, PublicFeatures, ServiceCard } from '../types.js';

/** The page heading and document title, with the announcement and focus move on navigation. */
export default function useRouteHeading({
  activeTab, activeItemSlug, reserveTitle, visibleTabs, notFound, publicFeatures, branding, catalogState,
}: {
  activeTab: string;
  activeItemSlug: string;
  reserveTitle: string;
  visibleTabs: ServiceCard[];
  notFound: boolean;
  publicFeatures: PublicFeatures;
  branding: PublicBranding;
  catalogState: CatalogState;
}) {
  const [routeAnnouncement, setRouteAnnouncement] = useState('');
  const mainRef = useRef<HTMLElement>(null);
  const lastTabRef = useRef<string | null>(null);

  const activeTabHeading = useMemo(() => {
    if (notFound) return 'Page not found';
    if (activeTab === 'overview') return '';
    if (activeTab === 'reserve' && activeItemSlug && reserveTitle) return reserveTitle;
    const activeTabMeta = visibleTabs.find((vt) => vt.id === activeTab);
    if (activeTabMeta?.label) return activeTabMeta.label;
    return fallbackHeading(activeTab, publicFeatures);
  }, [activeTab, activeItemSlug, reserveTitle, visibleTabs, notFound, publicFeatures]);

  useEffect(() => {
    const cityTitle = (branding?.city_title || '').trim();
    const baseTitle = cityTitle ? `${cityTitle} - DocketHall` : 'DocketHall — Public Portal';
    setSectionTitle(activeTabHeading, baseTitle);
    // Move focus only for navigation, not when branding or headings finish loading.
    if (catalogState === 'loading') return;
    // Each thing that can be reserved is a page of its own.
    const page = activeTab === 'reserve' && activeItemSlug ? `reserve/${activeItemSlug}` : activeTab;
    if (lastTabRef.current !== null && lastTabRef.current !== page) {
      setRouteAnnouncement(activeTabHeading ? `Navigated to ${activeTabHeading}` : 'Navigated to Public Portal Home');
      mainRef.current?.focus?.();
    }
    lastTabRef.current = page;
  }, [activeTab, activeItemSlug, activeTabHeading, branding?.city_title, catalogState]);

  return { activeTabHeading, routeAnnouncement, mainRef };
}
