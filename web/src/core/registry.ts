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

import type { ComponentType } from 'react';
import type { JsonAnswer } from './types.js';

/**
 * The staff pages of each feature a city can turn off, found by looking in src/modules.
 *
 * A folder is loaded when the server lists a module with the folder's name. Its index.jsx exports:
 *   - id: string (matches backend CivicModule.id)
 *   - routes: Array<{ match: (hash) => object | null, permission?: string, component: React.LazyExoticComponent }>
 *   - prefNavItems: Array<{ section: string, label: string, permission?: string }>
 *   - menuEntries: { [address]: section }, for an address that belongs to another entry of the menu
 *   - advancedSections: string[], the entries that only the full menu shows
 *   - featurePages: Array<[RegExp, string]>, pages that exist only while a switch of the module is on
 *   - badges: Array<{ name, permission, count: () => Promise<number> }>, a number beside the menu entry whose
 *     `badge` is this name, which is also the name of the switch it belongs to
 *   - HeaderTool: a component in the header, for staff
 *   - ResidentTool: { Tool, feature }, a component on residents' pages while that switch of the module is on
 */
export interface ModuleBadge {
  name: string;
  permission: string;
  count: () => Promise<number>;
}

/** What a module's index.jsx exports, as listed above. */
export interface FrontendModule {
  id: string;
  routes?: { match: (hash: string) => object | null; permission?: string; component: ComponentType<JsonAnswer> }[];
  prefNavItems?: { section: string; label: string; permission?: string }[];
  menuEntries?: Record<string, string>;
  advancedSections?: string[];
  featurePages?: [RegExp, string][];
  badges?: ModuleBadge[];
  HeaderTool?: ComponentType<JsonAnswer>;
  ResidentTool?: { Tool: ComponentType<JsonAnswer>; feature: string };
}

const FOLDERS = import.meta.glob('../modules/*/index.{jsx,tsx}');
const MODULE_LOADERS = Object.fromEntries(
  Object.entries(FOLDERS).map(([path, load]) => [path.split('/').at(-2), load]),
);

/** `loaders` are the folders to look in; tests pass their own. */
export async function loadEnabledFrontendModules(
  enabledModuleIds: string[], loaders: Record<string, () => Promise<JsonAnswer>> = MODULE_LOADERS,
) {
  const loaded: Record<string, FrontendModule> = {};
  await Promise.all(
    enabledModuleIds
      .filter((id) => Object.hasOwn(loaders, id))
      .map(async (id) => {
        const mod = await loaders[id]();
        const found = mod.default || mod;
        // Two modules may share one set of pages, which is then added once.
        loaded[found.id] = found;
      }),
  );
  return loaded;
}
