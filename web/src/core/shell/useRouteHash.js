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

import { useEffect, useState } from 'react';
import { setAfterWrite } from '../api.js';
import { APP_NAVIGATED_EVENT } from '../useUrlTab.js';
import { markSaved, watchUnsavedChanges } from '../unsavedChanges.js';
import { getWorkspaceRoute } from './routes.js';

/** The current address inside the workspace, updated on Back, links and in-app navigation. */
export function useRouteHash() {
  const [hash, setHash] = useState(() => getWorkspaceRoute());

  // Registered first so an unsaved form can stop Back before any page reacts to it.
  useEffect(() => {
    const stop = watchUnsavedChanges();
    setAfterWrite(markSaved);
    return () => {
      setAfterWrite(null);
      stop();
    };
  }, []);

  useEffect(() => {
    if (location.pathname === '/app' && location.hash) {
      const clean = location.hash.replace(/^#/, '');
      if (clean) {
        // Keep the query string: Stripe returns with ?payment=success&session_id=…
        const [path, hashQuery = ''] = clean.split('?');
        const query = new URLSearchParams(location.search);
        new URLSearchParams(hashQuery).forEach((v, k) => query.set(k, v));
        const qs = query.toString();
        history.replaceState(null, '', `/app/${path}${qs ? `?${qs}` : ''}`);
        setHash(getWorkspaceRoute());
      }
    }
    const onRouteChange = () => setHash(getWorkspaceRoute());
    window.addEventListener('popstate', onRouteChange);
    window.addEventListener('hashchange', onRouteChange);
    window.addEventListener(APP_NAVIGATED_EVENT, onRouteChange);
    return () => {
      window.removeEventListener('popstate', onRouteChange);
      window.removeEventListener('hashchange', onRouteChange);
      window.removeEventListener(APP_NAVIGATED_EVENT, onRouteChange);
    };
  }, []);

  return { hash, setHash };
}
