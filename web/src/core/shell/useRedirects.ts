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
import { useLocation, useNavigate } from 'react-router';
import type { UserPayload } from '../types.js';

/** Corrects an address with no page of its own: `/app` opens the first page this person works from, and an old address its new one. */
export function useRedirects({ me, ready, path, movedTo, homeSection }: {
  me: UserPayload | null;
  ready: boolean;
  path: string;
  movedTo: string;
  homeSection: string | null | undefined;
}) {
  const navigate = useNavigate();
  const { search } = useLocation();
  // Any other address with no page is reported on screen, so a bad link never looks like a different page.
  const to = movedTo || (path ? '' : homeSection);
  useEffect(() => {
    if (me && ready && to) void navigate({ pathname: `/app/${to}`, search }, { replace: true });
  }, [me, ready, to, search, navigate]);
}
