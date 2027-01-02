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

import { opensElsewhere } from '../../../core/shell/NavLink.jsx';
import type { BoardAddressOut } from '../../../core/apiTypes/index.js';

/** The page of each board, which another website can link to. */
export default function BoardLinks({ boards, current, onOpen }: { boards: BoardAddressOut[]; current: string; onOpen: (slug: string) => void }) {
  if (!boards.length) return null;
  const pages = [{ slug: '', name: 'All Meetings' }, ...boards];
  return (
    <nav aria-label="Meetings by board" className="cluster-center shrinkable gap-below">
      {pages.map(({ slug, name }) => (
        <a
          key={slug}
          className="btn sm"
          href={slug ? `/agendas/${slug}` : '/agendas'}
          aria-current={slug === current ? 'page' : undefined}
          onClick={(e) => {
            if (opensElsewhere(e)) return;
            e.preventDefault();
            onOpen(slug);
          }}
        >
          {name}
        </a>
      ))}
    </nav>
  );
}
