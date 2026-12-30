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

import React, { useState } from 'react';
import type { ComponentProps } from 'react';
import BacklogPage from '../BacklogPage.jsx';
import MoreDetails from '../MoreDetails.jsx';
import ProposalsCard from './ProposalsCard.jsx';

interface QueueTabProps extends ComponentProps<typeof ProposalsCard> {
  backlogOn: boolean;
  proposalsOn: boolean;
  /** How many to-dos are due. */
  dueCount: number;
}

/** What people proposed, then the to-do list, which is folded while a proposal waits. */
export default function QueueTab({ backlogOn, proposalsOn, dueCount, ...proposals }: QueueTabProps) {
  // Whoever comes for the to-do list by its address finds it open.
  const [todoAsked] = useState(() => /^\/app\/(backlog|agendas\/queue\/add)/.test(window.location.pathname));
  const todoList = backlogOn && <BacklogPage embedded onNavigate={proposals.onNavigate} onAgendasChanged={proposals.loadAll} />;
  if (!proposalsOn) return todoList;
  return (
    <>
      <ProposalsCard {...proposals} />
      {todoList && (
        <MoreDetails label={dueCount ? `To-do list (${dueCount} due)` : 'To-do list'} open={todoAsked || proposals.submissions.length === 0}>
          {todoList}
        </MoreDetails>
      )}
    </>
  );
}
