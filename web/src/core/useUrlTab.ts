/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useCallback, useEffect, useState } from 'react';
import { APP_NAVIGATED_EVENT, announceNavigation, onLocationChange, pushUrl, replaceUrl } from './router.js';
import { guardNavigation } from './unsavedChanges.js';

export { APP_NAVIGATED_EVENT };

/**
 * Change the workspace URL and tell CoreShell. `history.pushState` fires no event, so
 * calling it directly leaves the shell's route stale and later links appear dead.
 */
export function pushAppUrl(url: string, { replace = false } = {}) {
  if (typeof history === 'undefined') return;
  (replace ? replaceUrl : pushUrl)(url);
  announceNavigation();
}

/**
 * Sync an in-page tab state with `/app/<baseSection>/<tab>` URLs
 * so every sub-view has its own bookmarkable/shareable URL.
 *
 * A page that keeps a draft while its tab is hidden declares it with
 * `useUnsavedChanges(dirty, { within })`, so that switching tabs does not ask about it but
 * leaving the page does. `guard: false` never asks.
 */
export function useUrlTab(
  baseSection: string, validTabs: string[], defaultTab: string, initialTab: string | null | undefined = '',
  { guard = true }: { guard?: boolean } = {},
): [string, (next: string, options?: { skipUrl?: boolean }) => void] {
  const validTabsKey = validTabs.join('\0');
  const resolveTab = useCallback(() => {
    const allowed = validTabsKey ? validTabsKey.split('\0') : [];
    const clean = String(initialTab || '').trim();
    if (clean && allowed.includes(clean)) return clean;
    if (typeof location !== 'undefined') {
      const m = location.pathname.match(new RegExp(`^/app/${baseSection}/([^/?#]+)`));
      if (m && allowed.includes(m[1])) return m[1];
    }
    return defaultTab;
  }, [baseSection, defaultTab, initialTab, validTabsKey]);

  const [tab, setTabState] = useState(resolveTab);

  useEffect(() => {
    setTabState(resolveTab());
  }, [resolveTab]);

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    return onLocationChange(() => setTabState(resolveTab()));
  }, [resolveTab]);

  const setTab = useCallback(
    (next: string, { skipUrl = false }: { skipUrl?: boolean } = {}) => {
      const allowed = validTabsKey ? validTabsKey.split('\0') : [];
      if (!allowed.includes(next)) return;
      const address = next === defaultTab ? `/app/${baseSection}` : `/app/${baseSection}/${next}`;
      const go = () => {
        setTabState(next);
        if (
          !skipUrl
          && typeof history !== 'undefined'
          && typeof location !== 'undefined'
          && (location.pathname === `/app/${baseSection}` || location.pathname.startsWith(`/app/${baseSection}/`))
        ) {
          const search = location.search || '';
          const target = address + search;
          if ((location.pathname + search) !== target) {
            pushAppUrl(target);
          }
        }
      };
      if (guard) void guardNavigation(go, { to: address });
      else go();
    },
    [baseSection, defaultTab, guard, validTabsKey],
  );

  return [tab, setTab];
}

/**
 * Sync an item-detail selection ID with `/app/<baseSection>/<id>` URLs
 * so opening/closing a record updates the browser URL and supports reload/Back.
 *
 * A page whose tabs are part of the address passes `within` (the page's own section) and
 * `closed` (the address to return to when no record is open). Pass `guard: false` to the
 * setter when the record was just saved or deleted, so there is nothing left to ask about.
 */
export function useUrlItemId(
  baseSection: string, initialId: number | string | null | undefined = null, { within = baseSection, closed = baseSection } = {},
): [number | null, (nextId: number | string | null | undefined, options?: { skipUrl?: boolean; guard?: boolean }) => void] {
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
    return onLocationChange(() => setSelectedIdState(resolveId()));
  }, [resolveId]);

  const setSelectedId = useCallback(
    (nextId: number | string | null | undefined, { skipUrl = false, guard = true }: { skipUrl?: boolean; guard?: boolean } = {}) => {
      const clean = nextId ? Number(nextId) : null;
      const go = () => {
        setSelectedIdState(clean);
        if (
          !skipUrl
          && typeof history !== 'undefined'
          && typeof location !== 'undefined'
          && (location.pathname === `/app/${within}` || location.pathname.startsWith(`/app/${within}/`))
        ) {
          const search = location.search || '';
          const target = (clean ? `/app/${baseSection}/${clean}` : `/app/${closed}`) + search;
          if ((location.pathname + search) !== target) {
            pushAppUrl(target);
          }
        }
      };
      if (guard) void guardNavigation(go);
      else go();
    },
    [baseSection, closed, within],
  );

  return [selectedId, setSelectedId];
}
