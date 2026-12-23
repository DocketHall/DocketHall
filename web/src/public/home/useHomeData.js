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
import { fetchBrandingWithRetry, loadCachedBranding } from '../../core/theme.js';
import { expireFieldWork } from '../../core/fieldWork.js';
import { saveKnownContact } from '../../core/contactPrefill.js';
import { safeAppRedirectPath } from '../../core/safeUrl.js';
import { publicData, publicRequest } from '../../core/publicRequest.js';
import { RESERVATIONS_OFF } from '../../core/features.js';
import { cardOf, isPublicTabAllowed, parsePublicLocation } from './tabs.js';

function loadMe(params, setMe) {
  publicData('/api/me', null, { credentials: 'same-origin' })
    .then((user) => {
      setMe(user);
      expireFieldWork(user);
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

function takeVerifyToken(params, setVerifyToken) {
  const verifyTok = (params.get('verify_email') || '').trim();
  if (verifyTok) {
    const nextParams = new URLSearchParams(location.search);
    nextParams.delete('verify_email');
    const qs = nextParams.toString();
    history.replaceState(null, '', `${location.pathname}${qs ? `?${qs}` : ''}${location.hash || ''}`);
    setVerifyToken(verifyTok);
  }
}

function openStartingPage(list, feats, { setActiveTab, setActiveItemSlug, setNotFound }) {
  let parsed = parsePublicLocation(location.pathname, location.hash);
  // Program confirmation emails sent before programs had their own pages point at the calendar.
  const search = new URLSearchParams(location.search);
  if (parsed.tab === 'calendar' && search.has('confirm_registration') && Number(search.get('program')) > 0) {
    parsed = { tab: 'reserve', slug: `program-${Number(search.get('program'))}`, fromHash: true };
  }
  if (isPublicTabAllowed(parsed.tab, list, feats)) {
    setActiveTab(parsed.tab);
    setActiveItemSlug(parsed.slug || '');
    if (parsed.fromHash) {
      const cleanUrl = parsed.tab === 'overview'
        ? '/'
        : (parsed.slug ? `/${parsed.tab}/${encodeURIComponent(parsed.slug)}` : `/${parsed.tab}`);
      // Keep the query string: Stripe returns with ?payment=success&session_id=…
      history.replaceState(null, '', `${cleanUrl}${location.search || ''}`);
    }
  } else {
    setActiveTab('overview');
    setActiveItemSlug('');
    // An old #hash link falls back to the home page; an unknown address says so.
    setNotFound(!parsed.fromHash && parsed.tab !== 'overview');
  }
}

function loadCatalog(setters) {
  const { setEnabledModules, setPublicFeatures, setCatalogState } = setters;
  publicRequest('/api/modules/public')
    .then((r) => {
      if (!r.ok) throw new Error('modules');
      return r.json();
    })
    .then((d) => {
      const list = Array.isArray(d.enabled) ? d.enabled : [];
      const feats = d && typeof d.features === 'object' && d.features ? d.features : {};
      setEnabledModules(list);
      setPublicFeatures(feats);
      setCatalogState('ready');
      openStartingPage(list, feats, setters);
    })
    .catch(() => { setEnabledModules([]); setPublicFeatures({}); setCatalogState('error'); });
}

/** Branding, the visitor, the module list and which page is showing. */
export default function useHomeData(params, setVerifyToken) {
  const [branding, setBranding] = useState(() => loadCachedBranding());
  const [enabledModules, setEnabledModules] = useState(null);
  const [publicFeatures, setPublicFeatures] = useState({});
  // A module that is turned off reports no switches, so say its switches are off.
  const switches = useMemo(() => (
    Array.isArray(enabledModules) && !enabledModules.includes('reservations')
      ? { ...publicFeatures, reservations: RESERVATIONS_OFF }
      : publicFeatures
  ), [enabledModules, publicFeatures]);
  // undefined until /api/me answers, then the signed-in user or null.
  const [me, setMe] = useState(undefined);
  const [catalogState, setCatalogState] = useState('loading');
  const [activeTab, setActiveTab] = useState('overview');
  const [activeItemSlug, setActiveItemSlug] = useState('');
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    const cancelBranding = fetchBrandingWithRetry((b) => {
      setBranding(b);
    });
    loadMe(params, setMe);
    takeVerifyToken(params, setVerifyToken);
    loadCatalog({
      setEnabledModules, setPublicFeatures, setCatalogState, setActiveTab, setActiveItemSlug, setNotFound,
    });
    return cancelBranding;
  }, [params, setVerifyToken]);

  useEffect(() => {
    const onRoute = () => {
      setNotFound(false);
      const parsed = parsePublicLocation(location.pathname, location.hash);
      if (!parsed.tab || parsed.tab === 'overview') {
        setActiveTab('overview');
        setActiveItemSlug('');
      } else if (isPublicTabAllowed(parsed.tab, enabledModules, publicFeatures)) {
        setActiveTab(parsed.tab);
        setActiveItemSlug(parsed.slug || '');
      }
    };
    window.addEventListener('popstate', onRoute);
    window.addEventListener('hashchange', onRoute);
    return () => {
      window.removeEventListener('popstate', onRoute);
      window.removeEventListener('hashchange', onRoute);
    };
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
    branding, setBranding, enabledModules, publicFeatures, switches, me, setMe, catalogState,
    activeTab, setActiveTab, activeItemSlug, setActiveItemSlug, notFound, setNotFound, hiddenCards,
  };
}
