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
import { handleTabListKeyDown, tabAttrs } from '../../core/a11y.js';

interface PrefsTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  canManageInfra: boolean;
}

export default function PrefsTabs({ tab, setTab, canManageInfra }: PrefsTabsProps) {
  return (
  <div className="tabs" role="tablist" aria-label="General settings sections" onKeyDown={handleTabListKeyDown}>
    <button role="tab" aria-selected={tab === 'identity'} {...tabAttrs('prefs', 'identity', tab)} tabIndex={tab === 'identity' ? 0 : -1} type="button" className={`btn sm${tab === 'identity' ? ' active' : ''}`} onClick={() => setTab('identity')}>
      Identity &amp; Footer
    </button>
    <button role="tab" aria-selected={tab === 'homepage'} {...tabAttrs('prefs', 'homepage', tab)} tabIndex={tab === 'homepage' ? 0 : -1} type="button" className={`btn sm${tab === 'homepage' ? ' active' : ''}`} onClick={() => setTab('homepage')}>
      Homepage Text &amp; Alerts
    </button>
    <button role="tab" aria-selected={tab === 'theme'} {...tabAttrs('prefs', 'theme', tab)} tabIndex={tab === 'theme' ? 0 : -1} type="button" className={`btn sm${tab === 'theme' ? ' active' : ''}`} onClick={() => setTab('theme')}>
      Color Theme
    </button>
    {canManageInfra && (
      <button role="tab" aria-selected={tab === 'updates'} {...tabAttrs('prefs', 'updates', tab)} tabIndex={tab === 'updates' ? 0 : -1} type="button" className={`btn sm${tab === 'updates' ? ' active' : ''}`} onClick={() => setTab('updates')}>
        System Updates
      </button>
    )}
  </div>
  );
}
