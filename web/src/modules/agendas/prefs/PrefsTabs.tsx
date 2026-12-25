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

interface PrefsTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  templateCount: number;
}

export default function PrefsTabs({ tab, setTab, templateCount }: PrefsTabsProps) {
  return (
    <div className="tabs" role="tablist" aria-label="Agenda settings sections" onKeyDown={handleTabListKeyDown}>
      <button role="tab" aria-selected={tab === 'cover'} tabIndex={tab === 'cover' ? 0 : -1} type="button" className={`btn sm${tab === 'cover' ? ' active' : ''}`} onClick={() => setTab('cover')}>
        Cover Sheet &amp; Timing
      </button>
      <button role="tab" aria-selected={tab === 'structure'} tabIndex={tab === 'structure' ? 0 : -1} type="button" className={`btn sm${tab === 'structure' ? ' active' : ''}`} onClick={() => setTab('structure')}>
        Bodies, Sections &amp; Categories
      </button>
      <button role="tab" aria-selected={tab === 'templates'} tabIndex={tab === 'templates' ? 0 : -1} type="button" className={`btn sm${tab === 'templates' ? ' active' : ''}`} onClick={() => setTab('templates')}>
        Meeting Templates ({templateCount})
      </button>
      <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
        Email Notifications
      </button>
    </div>

  );
}
