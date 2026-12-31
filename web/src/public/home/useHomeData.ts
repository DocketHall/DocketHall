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

import { useEffect, useMemo, useState } from 'react';
import { usePublicApi } from '../../core/usePublicApi.js';
import { fetchBrandingWithRetry, loadCachedBranding } from '../../core/theme.js';
import { expireFieldWork } from '../../core/fieldWork.js';
import { saveKnownContact } from '../../core/contactPrefill.js';
import { loadSignedInUser } from '../../core/signedIn.js';
import { safeAppRedirectPath } from '../../core/safeUrl.js';
import { withModulesOff } from '../../core/siteParts.js';
import usePublicPage from './usePublicPage.js';
import type { CatalogState, ModulePageInfo, PublicBranding, PublicFeatures, PublicUser } from '../types.js';
import type { PublicModulesOut } from '../../core/apiTypes/index.js';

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

const NO_FEATURES: PublicFeatures = {};
const NO_PAGES: ModulePageInfo[] = [];
const NO_MODULES: string[] = [];

/** Branding, the visitor, the module list and which page is showing. */
export type HomeData = ReturnType<typeof useHomeData>;

export default function useHomeData(params: URLSearchParams) {
  const [branding, setBranding] = useState<PublicBranding>(() => loadCachedBranding());
  const catalog = usePublicApi<PublicModulesOut>('/api/modules/public');
  const catalogState: CatalogState = catalog.data ? 'ready' : catalog.error ? 'error' : 'loading';
  // null until the city's modules are known.
  const enabledModules = catalog.data ? catalog.data.enabled || NO_MODULES : catalog.error ? NO_MODULES : null;
  const publicFeatures: PublicFeatures = catalog.data?.features || NO_FEATURES;
  // The pages that modules supply: {id, label, description, action_label, category}.
  const modulePages: ModulePageInfo[] = catalog.data?.pages || NO_PAGES;
  // A module that is turned off reports no switches, so say its switches are off.
  const switches = useMemo(() => (
    enabledModules ? withModulesOff(publicFeatures, enabledModules) : publicFeatures
  ), [enabledModules, publicFeatures]);
  // undefined until /api/me answers, then the signed-in user or null.
  const [me, setMe] = useState<PublicUser | null | undefined>(undefined);

  useEffect(() => {
    const cancelBranding = fetchBrandingWithRetry((b: PublicBranding) => {
      setBranding(b);
    });
    loadMe(params, setMe);
    return cancelBranding;
  }, [params]);

  const hiddenCards = useMemo(
    () => new Set((Array.isArray(branding.home_hidden_cards) ? branding.home_hidden_cards : []).map((c) => String(c).toLowerCase())),
    [branding.home_hidden_cards],
  );
  const page = usePublicPage(enabledModules, publicFeatures, hiddenCards);

  return {
    branding, setBranding, enabledModules, publicFeatures, modulePages, switches, me, setMe, catalogState,
    reloadCatalog: catalog.reload, hiddenCards, ...page,
  };
}
