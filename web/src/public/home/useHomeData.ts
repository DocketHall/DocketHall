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

import { useCallback, useEffect, useMemo, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import { fetchBrandingWithRetry, loadCachedBranding } from '../../core/theme.js';
import { expireFieldWork } from '../../core/fieldWork.js';
import { saveKnownContact } from '../../core/contactPrefill.js';
import { loadSignedInUser } from '../../core/signedIn.js';
import { safeAppRedirectPath } from '../../core/safeUrl.js';
import { onLocationChange, replaceUrl } from '../../core/router.js';
import { withModulesOff } from '../../core/siteParts.js';
import { cardOf, findTab, findTabByAlias, isPageName, isPublicTabAllowed, parsePublicLocation, publicPath } from './tabs.js';
import type { CatalogState, ModulePageInfo, PublicBranding, PublicFeatures, PublicUser } from '../types.js';
import type { PublicModulesOut } from '../../core/apiTypes/index.js';

/** What opening the starting page sets. */
interface PageSetters {
  setActiveTab: (tabId: string) => void;
  setActiveItemSlug: (slug: string) => void;
  setNotFound: (notFound: boolean) => void;
}

function loadMe(params: URLSearchParams, setMe: (me: PublicUser | null) => void) {
  loadSignedInUser()
    .then((user) => {
      setMe(user);
      void expireFieldWork(user);
      if (user?.email) saveKnownContact({ email: user.email });
      if (user && params.has('next')) {
        const candidate = safeAppRedirectPath(params.get('next'), '');
        if (candidate) {
          location.replace(candidate.includes('#') ? candidate : `${candidate}${location.hash || ''}`);
        }
      }
    })
    .catch(() => setMe(null));
}

function openStartingPage(list: string[], feats: PublicFeatures, { setActiveTab, setActiveItemSlug, setNotFound }: PageSetters) {
  let parsed: { tab: string; slug: string; fromHash: boolean } = parsePublicLocation(location.pathname, location.hash);
  const wasHash = parsed.fromHash;
  const aliased = findTabByAlias(parsed.tab);
  if (aliased) parsed = { tab: aliased.id, slug: parsed.slug, fromHash: true };
  const moved = findTab(parsed.tab)?.movedTo?.(new URLSearchParams(location.search));
  if (moved) parsed = { ...moved, fromHash: true };
  if (isPageName(parsed.tab) && isPublicTabAllowed(parsed.tab, list, feats, parsed.slug)) {
    setActiveTab(parsed.tab);
    setActiveItemSlug(parsed.slug || '');
    if (parsed.fromHash) {
      const cleanUrl = publicPath(parsed.tab, parsed.slug);
      // Keep the query string: Stripe returns with ?payment=success&session_id=…
      // Keep the hash only when redirecting a path (not an old #tab hash link).
      replaceUrl(`${cleanUrl}${location.search || ''}${wasHash ? '' : location.hash || ''}`);
    }
  } else {
    setActiveTab('overview');
    setActiveItemSlug('');
    // An old #hash link falls back to the home page; an unknown address says so.
    setNotFound(!parsed.fromHash && parsed.tab !== 'overview');
  }
}

function loadCatalog(setters: PageSetters & {
  setEnabledModules: (list: string[]) => void;
  setPublicFeatures: (features: PublicFeatures) => void;
  setModulePages: (pages: ModulePageInfo[]) => void;
  setCatalogState: (state: CatalogState) => void;
}) {
  const { setEnabledModules, setPublicFeatures, setModulePages, setCatalogState } = setters;
  publicFetch<PublicModulesOut>('/api/modules/public')
    .then((d) => {
      const list = Array.isArray(d.enabled) ? d.enabled : [];
      const feats = d && typeof d.features === 'object' && d.features ? d.features : {};
      setEnabledModules(list);
      setPublicFeatures(feats);
      setModulePages(Array.isArray(d.pages) ? d.pages : []);
      setCatalogState('ready');
      openStartingPage(list, feats, setters);
    })
    .catch(() => { setEnabledModules([]); setPublicFeatures({}); setCatalogState('error'); });
}

/** Branding, the visitor, the module list and which page is showing. */
export type HomeData = ReturnType<typeof useHomeData>;

export default function useHomeData(params: URLSearchParams) {
  const [branding, setBranding] = useState<PublicBranding>(() => loadCachedBranding());
  const [enabledModules, setEnabledModules] = useState<string[] | null>(null);
  const [publicFeatures, setPublicFeatures] = useState<PublicFeatures>({});
  // The pages that modules supply: {id, label, description, action_label, category}.
  const [modulePages, setModulePages] = useState<ModulePageInfo[]>([]);
  // A module that is turned off reports no switches, so say its switches are off.
  const switches = useMemo(() => (
    Array.isArray(enabledModules) ? withModulesOff(publicFeatures, enabledModules) : publicFeatures
  ), [enabledModules, publicFeatures]);
  // undefined until /api/me answers, then the signed-in user or null.
  const [me, setMe] = useState<PublicUser | null | undefined>(undefined);
  const [catalogState, setCatalogState] = useState<CatalogState>('loading');
  const [activeTab, setActiveTab] = useState('overview');
  const [activeItemSlug, setActiveItemSlug] = useState('');
  const [notFound, setNotFound] = useState(false);

  const reloadCatalog = useCallback(() => loadCatalog({
    setEnabledModules, setPublicFeatures, setModulePages, setCatalogState, setActiveTab, setActiveItemSlug, setNotFound,
  }), []);

  useEffect(() => {
    const cancelBranding = fetchBrandingWithRetry((b: PublicBranding) => {
      setBranding(b);
    });
    loadMe(params, setMe);
    reloadCatalog();
    return cancelBranding;
  }, [params, reloadCatalog]);

  useEffect(() => {
    const onRoute = () => {
      setNotFound(false);
      const parsed = parsePublicLocation(location.pathname, location.hash);
      if (!parsed.tab || parsed.tab === 'overview') {
        setActiveTab('overview');
        setActiveItemSlug('');
      } else if (isPublicTabAllowed(parsed.tab, enabledModules, publicFeatures, parsed.slug)) {
        setActiveTab(parsed.tab);
        setActiveItemSlug(parsed.slug || '');
      } else if (!parsed.fromHash) {
        setNotFound(true);
      }
    };
    return onLocationChange(onRoute, { hash: true });
  }, [enabledModules, publicFeatures]);

  const hiddenCards = useMemo(
    () => new Set((Array.isArray(branding.home_hidden_cards) ? branding.home_hidden_cards : []).map((c) => String(c).toLowerCase())),
    [branding.home_hidden_cards],
  );

  useEffect(() => {
    if (activeTab !== 'overview' && hiddenCards.has(cardOf(activeTab))) {
      setActiveTab('overview');
      setActiveItemSlug('');
    }
  }, [activeTab, hiddenCards]);

  return {
    branding, setBranding, enabledModules, publicFeatures, modulePages, switches, me, setMe, catalogState, reloadCatalog,
    activeTab, setActiveTab, activeItemSlug, setActiveItemSlug, notFound, setNotFound, hiddenCards,
  };
}
