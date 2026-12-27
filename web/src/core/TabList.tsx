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

import React from 'react';
import type { ReactNode } from 'react';
import { handleTabListKeyDown, tabAttrs } from './a11y.js';

interface TabListProps<K extends string> {
  /** What the tabs are of, for screen readers. */
  label: string;
  /** Each tab's id and what it says. One that is not offered may be false. */
  tabs: readonly (readonly [K, ReactNode] | false | null | undefined)[];
  tab: string;
  onTab: (tab: K) => void;
  /** Names the panel that has the `tabPanelAttrs` of the same prefix. */
  prefix?: string;
  className?: string;
}

/** The tabs above a page's sections. The arrow keys, Home and End move between them (WAI-ARIA tabs pattern). */
export default function TabList<K extends string>({ label, tabs, tab, onTab, prefix, className = '' }: TabListProps<K>) {
  return (
    <div className={`tabs ${className}`.trim()} role="tablist" aria-label={label} onKeyDown={handleTabListKeyDown}>
      {tabs.map((item) => {
        if (!item) return null;
        const [id, words] = item;
        const chosen = id === tab;
        return (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={chosen}
            {...(prefix ? tabAttrs(prefix, id, tab) : {})}
            tabIndex={chosen ? 0 : -1}
            className={`btn sm${chosen ? ' active' : ''}`}
            onClick={() => onTab(id)}
          >
            {words}
          </button>
        );
      })}
    </div>
  );
}
