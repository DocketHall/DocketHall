/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useCallback, useEffect, useState } from 'react';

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
    (next) => {
      if (!validTabs.includes(next)) return;
      setTabState(next);
      if (
        typeof history !== 'undefined'
        && typeof location !== 'undefined'
        && (location.pathname === `/app/${baseSection}` || location.pathname.startsWith(`/app/${baseSection}/`))
      ) {
        const target = next === defaultTab ? `/app/${baseSection}` : `/app/${baseSection}/${next}`;
        if (location.pathname !== target) {
          history.pushState(null, '', target);
        }
      }
    },
    [baseSection, defaultTab, validTabs],
  );

  return [tab, setTab];
}
