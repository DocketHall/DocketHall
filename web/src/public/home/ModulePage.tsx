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

import React, { lazy } from 'react';
import type { ComponentType } from 'react';
import type { PublicUser } from '../types.js';

/** What a module's page is given. */
export interface ModulePageProps {
  me?: PublicUser | null;
  slug?: string;
  onSelect?: (slug?: string) => void;
  features?: Record<string, boolean>;
  onRequireAuth?: (nextUrl?: string, register?: boolean, reason?: string) => void;
}

// The public page of each module that has one, by folder name: src/modules/<module id>/PublicPage.tsx.
const PAGES = Object.fromEntries(
  Object.entries(import.meta.glob('../../modules/*/PublicPage.{jsx,tsx}'))
    .map(([path, load]) => [path.split('/').at(-2), lazy(load as () => Promise<{ default: ComponentType<ModulePageProps> }>)]),
);

/** Whether a module supplies a page of its own. */
export const hasModulePage = (id: string) => Object.hasOwn(PAGES, id);

/** A page that a module supplies. It is given the visitor, the rest of its address and the module's switches. */
export default function ModulePage({ id, pages = PAGES, me, slug, onSelect, features, onRequireAuth }: ModulePageProps & {
  id: string;
  pages?: Record<string, ComponentType<ModulePageProps>>;
}) {
  const Page = Object.hasOwn(pages, id) ? pages[id] : null;
  if (!Page) return null;
  return <Page me={me} slug={slug} onSelect={onSelect} features={features} onRequireAuth={onRequireAuth} />;
}
