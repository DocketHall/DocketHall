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

import type { ElementType } from 'react';
import { generatePath, matchPath } from 'react-router';
import type { Params } from 'react-router';
import { hasPermission } from '../api.js';
import type { UserPayload } from '../types.js';

/** A page of the workspace. */
export interface PageRoute {
  /**
   * Its address after `/app/`, as React Router writes it: `agendas/:agendaId/:tab?`. A part named `id`, or whose name
   * ends in `Id`, is a number. The page reads its tab and its open record from the address itself (core/address.ts).
   */
  path: string | string[];
  /** Who may open it: anyone with the permission, or with one of several. */
  permission?: string | string[];
  component: ElementType;
  props?: object | ((params: Params) => object);
  /** The menu entry it belongs to. Left out, the first part of the address. */
  section?: string;
}

/** An address that a page used to have. Emails and bookmarks still have it. */
export interface MovedRoute {
  path: string;
  /** `*` is what followed in the old address. */
  movedTo: string;
}

export type WorkspaceRoute = PageRoute | MovedRoute;

export interface ResolvedPage {
  component: ElementType;
  props: object;
  activeSection: string;
}

function matching(pattern: string, path: string): Params | null {
  const params = matchPath(`/${pattern}`, `/${path}`)?.params;
  if (!params) return null;
  return Object.entries(params).every(([name, value]) => !/(^id|Id)$/.test(name) || !value || /^\d+$/.test(value)) ? params : null;
}

/** The new address of a page that has moved, or '' when `path` is not one. */
export function movedAddress(path: string, routes: WorkspaceRoute[]): string {
  for (const route of routes) {
    const params = 'movedTo' in route && matching(route.path, path);
    if (params) return generatePath(`/${route.movedTo}`, params).slice(1);
  }
  return '';
}

/** The page at an address, or null when there is none that this person may open. The first route that fits is it. */
export function resolveRoute(path: string, routes: WorkspaceRoute[], me: UserPayload | null): ResolvedPage | null {
  if (!me) return null;
  for (const route of routes) {
    if ('movedTo' in route || (route.permission && !hasPermission(me, route.permission))) continue;
    for (const pattern of [route.path].flat()) {
      const params = matching(pattern, path);
      if (!params) continue;
      const props = typeof route.props === 'function' ? route.props(params) : route.props || {};
      return { component: route.component, props, activeSection: route.section || path.split('/')[0] };
    }
  }
  return null;
}
