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

/** A press the browser handles itself, such as opening the link in a new tab. */
export const opensElsewhere = (e) => e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button > 0;

/**
 * An entry of the workspace menu. It is a real link, so it can be opened in a new tab; an
 * ordinary click moves within the workspace, which first asks about unsaved changes.
 *
 * @param {{ section: string, navigate: (hash: string) => void, active?: boolean, title?: string,
 *   children: import('react').ReactNode }} props
 */
export default function NavLink({ section, navigate, active = false, title, children }) {
  return (
    <a
      href={`/app/${section}`}
      className={`nav-link${active ? ' active' : ''}`}
      aria-current={active ? 'page' : undefined}
      title={title}
      onClick={(e) => {
        if (opensElsewhere(e)) return;
        e.preventDefault();
        navigate(`#${section}`);
      }}
    >
      {children}
    </a>
  );
}
