/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useCallback, useEffect, useState } from 'react';
import { guardNavigation, rememberUrl } from './unsavedChanges.js';

export const APP_NAVIGATED_EVENT = 'dockethall:navigated';

/**
 * Change the workspace URL and tell CoreShell. `history.pushState` fires no event, so
 * calling it directly leaves the shell's route stale and later links appear dead.
 */
export function pushAppUrl(url, { replace = false } = {}) {
  if (typeof history === 'undefined') return;
  history[replace ? 'replaceState' : 'pushState'](null, '', url);
  rememberUrl();
  window.dispatchEvent(new CustomEvent(APP_NAVIGATED_EVENT));
}

/**
 * Sync an in-page tab state with `/app/<baseSection>/<tab>` URLs
 * so every sub-view has its own bookmarkable/shareable URL.
 */
export function useUrlTab(baseSection, validTabs, defaultTab, initialTab = '') {
  const resolveTab = useCallback(() => {
    const clean = String(initialTab || '').trim();
    if (clean && validTabs.includes(clean)) return clean;
    if (typeof location !== 'undefined') {
      const m = location.pathname.match(new RegExp(`^/app/${baseSection}/([^/?#]+)`));
      if (m && validTabs.includes(m[1])) return m[1];
    }
    return defaultTab;
  }, [baseSection, defaultTab, initialTab, validTabs]);

  const [tab, setTabState] = useState(resolveTab);

  useEffect(() => {
    setTabState(resolveTab());
  }, [resolveTab]);

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    const onPop = () => setTabState(resolveTab());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, [resolveTab]);

  const setTab = useCallback(
    (next, { skipUrl = false } = {}) => {
      if (!validTabs.includes(next)) return;
      const go = () => {
        setTabState(next);
        if (
          !skipUrl
          && typeof history !== 'undefined'
          && typeof location !== 'undefined'
          && (location.pathname === `/app/${baseSection}` || location.pathname.startsWith(`/app/${baseSection}/`))
        ) {
          const search = location.search || '';
          const target = (next === defaultTab ? `/app/${baseSection}` : `/app/${baseSection}/${next}`) + search;
          if ((location.pathname + search) !== target) {
            pushAppUrl(target);
          }
        }
      };
      guardNavigation(go);
    },
    [baseSection, defaultTab, validTabs],
  );

  return [tab, setTab];
}

/**
 * Sync an item-detail selection ID with `/app/<baseSection>/<id>` URLs
 * so opening/closing a record updates the browser URL and supports reload/Back.
 */
export function useUrlItemId(baseSection, initialId = null) {
  const resolveId = useCallback(() => {
    if (initialId !== null && initialId !== undefined && initialId !== '') {
      const n = Number(initialId);
      if (Number.isFinite(n) && n > 0) return n;
    }
    if (typeof location !== 'undefined') {
      const m = location.pathname.match(new RegExp(`^/app/${baseSection}/(\\d+)(?:/|$)`));
      if (m) return Number(m[1]);
    }
    return null;
  }, [baseSection, initialId]);

  const [selectedId, setSelectedIdState] = useState(resolveId);

  useEffect(() => {
    setSelectedIdState(resolveId());
  }, [resolveId]);

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    const onPop = () => setSelectedIdState(resolveId());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, [resolveId]);

  const setSelectedId = useCallback(
    (nextId, { skipUrl = false } = {}) => {
      const clean = nextId ? Number(nextId) : null;
      guardNavigation(() => {
        setSelectedIdState(clean);
        if (
          !skipUrl
          && typeof history !== 'undefined'
          && typeof location !== 'undefined'
          && (location.pathname === `/app/${baseSection}` || location.pathname.startsWith(`/app/${baseSection}/`))
        ) {
          const search = location.search || '';
          const target = (clean ? `/app/${baseSection}/${clean}` : `/app/${baseSection}`) + search;
          if ((location.pathname + search) !== target) {
            pushAppUrl(target);
          }
        }
      });
    },
    [baseSection],
  );

  return [selectedId, setSelectedId];
}
