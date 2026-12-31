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

import { clearClientSessionCaches, forgetOtherUsers } from './session.js';
import { publicFetch } from './publicFetch.js';
import type { ApiError } from './http.js';
import type { MePayload } from './types.js';
import type { MeOut } from './apiTypes/index.js';

/** publicFetch throws nothing else that has a status. */
const notSignedIn = (err: unknown) => (err as ApiError).status === 401;

/**
 * For pages anyone may open: the signed-in user, or null for nobody. Rejects when the server
 * cannot say. Also removes what earlier users of this browser left behind.
 */
export async function loadSignedInUser(): Promise<MePayload | null> {
  const user = await publicFetch<MeOut>('/api/me').catch((err) => {
    if (notSignedIn(err)) return null;
    throw err;
  });
  forgetOtherUsers(user);
  return user;
}

/**
 * Sign out. Screens use signOutWithFieldWork(), which calls this. Resolves false (keeping the user signed in on screen) if the server did
 * not confirm, so a shared computer never looks signed out when it is not.
 */
export async function signOut(): Promise<boolean> {
  try {
    await publicFetch('/api/logout', { method: 'POST' });
  } catch (err) {
    if (!notSignedIn(err)) return false;
  }
  clearClientSessionCaches();
  return true;
}
