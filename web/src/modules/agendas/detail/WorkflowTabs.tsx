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
import { handleTabListKeyDown } from '../../../core/a11y.js';

interface WorkflowTabsProps {
  activeTab: string;
  isMeetingStage: boolean;
  setTab: (tab: string) => void;
}

export default function WorkflowTabs({ activeTab, isMeetingStage, setTab }: WorkflowTabsProps) {
  return (
    <div className="tabs" role="tablist" aria-label="Agenda workflow stages" onKeyDown={handleTabListKeyDown}>
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === 'edit'}
        tabIndex={activeTab === 'edit' ? 0 : -1}
        className={`btn sm${activeTab === 'edit' ? ' active' : ''}`}
        onClick={() => setTab('edit')}
      >
        1. Build &amp; Items
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === 'contents'}
        tabIndex={activeTab === 'contents' ? 0 : -1}
        className={`btn sm${activeTab === 'contents' ? ' active' : ''}`}
        onClick={() => setTab('contents')}
      >
        2. Packet &amp; Publish
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={isMeetingStage}
        tabIndex={isMeetingStage ? 0 : -1}
        className={`btn sm${isMeetingStage ? ' active' : ''}`}
        onClick={() => setTab(activeTab === 'minutes' ? 'minutes' : 'live')}
      >
        3. Meeting &amp; Minutes
      </button>
    </div>
  );
}
