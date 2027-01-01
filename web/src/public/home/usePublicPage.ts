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

import { useCallback, useEffect, useMemo } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { cardOf, findTab, findTabByAlias, isPageName, isPublicTabAllowed, parsePublicLocation, publicPath } from './tabs.js';
import type { PublicFeatures } from '../types.js';

interface PublicPage {
  activeTab: string;
  activeItemSlug: string;
  notFound: boolean;
  /** The address the page has now, when this is an old one. */
  movedTo: string;
}

const HOME: PublicPage = { activeTab: 'overview', activeItemSlug: '', notFound: false, movedTo: '' };

/** The page at an address, for a city with these features. */
export function publicPageAt(
  { pathname, search, hash }: { pathname: string; search: string; hash: string },
  enabledModules: string[], features: PublicFeatures, hiddenCards: Set<string>,
): PublicPage {
  const parsed = parsePublicLocation(pathname, hash);
  const { fromHash } = parsed;
  let { tab, slug } = parsed;
  let moved = fromHash;
  const aliased = findTabByAlias(tab);
  if (aliased) { tab = aliased.id; moved = true; }
  const elsewhere = findTab(tab)?.movedTo?.(new URLSearchParams(search));
  if (elsewhere) { ({ tab, slug } = elsewhere); moved = true; }
  if (tab === 'overview') return HOME;
  if (!isPageName(tab) || !isPublicTabAllowed(tab, enabledModules, features, slug)) {
    // An old #name link shows the home page; an unknown address says so.
    return { ...HOME, notFound: !moved };
  }
  if (hiddenCards.has(cardOf(tab))) return HOME;
  // Keep the query string: Stripe returns with ?payment=success&session_id=…
  return { activeTab: tab, activeItemSlug: slug, notFound: false, movedTo: moved ? `${publicPath(tab, slug)}${search}${fromHash ? '' : hash}` : '' };
}

/** Which page is showing, and how to open another. Until the city's features are known it is the home page. */
export default function usePublicPage(enabledModules: string[] | null, features: PublicFeatures, hiddenCards: Set<string>) {
  const location = useLocation();
  const navigate = useNavigate();
  const { movedTo, ...page } = useMemo(
    () => (enabledModules?.length ? publicPageAt(location, enabledModules, features, hiddenCards) : { ...HOME }),
    [location, enabledModules, features, hiddenCards],
  );
  useEffect(() => { if (movedTo) void navigate(movedTo, { replace: true }); }, [movedTo, navigate]);

  const selectTab = useCallback((tabId: string, slug = '') => {
    if (tabId !== 'overview' && !isPublicTabAllowed(tabId, enabledModules, features)) return;
    const to = publicPath(tabId, slug);
    if (location.pathname !== to || location.hash) void navigate(to);
  }, [enabledModules, features, location, navigate]);

  return { ...page, selectTab };
}
