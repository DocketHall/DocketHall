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

import { useEffect } from 'react';
import { replaceUrl } from '../router.js';
import { rememberUrl } from '../unsavedChanges.js';
import type { UserPayload } from '../types.js';

export function useHomeRedirect({ me, resolved, startup, hash, homeSection, setHash }: {
  me: UserPayload | null;
  resolved: unknown;
  startup: string;
  hash: string;
  homeSection: string | null | undefined;
  setHash: (hash: string) => void;
}) {
  // /app opens the first page this person works from. An address that does not exist
  // is reported below instead, so a bad link never looks like a different page.
  useEffect(() => {
    if (!me || resolved || startup !== 'ready' || hash.split('?')[0] || !homeSection) return;
    const target = `${homeSection}${location.search || ''}`;
    replaceUrl(`/app/${target}`);
    rememberUrl();
    setHash(target);
  }, [me, resolved, startup, hash, homeSection, setHash]);
}
