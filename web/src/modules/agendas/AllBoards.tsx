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

import React, { createContext, useContext, useMemo } from 'react';
import { FeaturesContext } from '../../core/features.js';
import { hasPermission, type Holder } from '../../core/roles.js';

const AllBoardsContext = createContext(true);

/** Whether this person manages every board, and so also the to-dos, templates and numbers that the boards share. */
export const useAllBoards = () => useContext(AllBoardsContext);

/** Around a page that also opens for somebody who manages the agendas of some boards only. The server refuses them the rest. */
export function BoardScope({ me, children }: { me?: Holder; children: React.ReactNode }) {
  const features = useContext(FeaturesContext);
  const all = !me || hasPermission(me, 'agendas.manage');
  const theirs = useMemo(
    () => (all ? features : { ...features, agendas: { ...features.agendas, backlog: false, council_submissions: false } }), [all, features],
  );
  return (
    <AllBoardsContext.Provider value={all}>
      <FeaturesContext.Provider value={theirs}>{children}</FeaturesContext.Provider>
    </AllBoardsContext.Provider>
  );
}
