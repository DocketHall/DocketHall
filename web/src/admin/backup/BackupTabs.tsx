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

interface BackupTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  tabs: string[];
  isManagedLocked: boolean;
}

export default function BackupTabs({ tab, setTab, tabs, isManagedLocked }: BackupTabsProps) {
  return (
    <div className="tabs" role="tablist" aria-label="Backup and restore sections" onKeyDown={handleTabListKeyDown}>
      {tabs.includes('manual') && (
        <button role="tab" aria-selected={tab === 'manual'} {...tabAttrs('backup', 'manual', tab)} tabIndex={tab === 'manual' ? 0 : -1} type="button" className={`btn sm${tab === 'manual' ? ' active' : ''}`} onClick={() => setTab('manual')}>
          Manual Backup &amp; Restore
        </button>
      )}
      {!isManagedLocked && (
        <button role="tab" aria-selected={tab === 'offsite'} {...tabAttrs('backup', 'offsite', tab)} tabIndex={tab === 'offsite' ? 0 : -1} type="button" className={`btn sm${tab === 'offsite' ? ' active' : ''}`} onClick={() => setTab('offsite')}>
          Scheduled Offsite (S3)
        </button>
      )}
      {!isManagedLocked && (
        <button role="tab" aria-selected={tab === 'retention'} {...tabAttrs('backup', 'retention', tab)} tabIndex={tab === 'retention' ? 0 : -1} type="button" className={`btn sm${tab === 'retention' ? ' active' : ''}`} onClick={() => setTab('retention')}>
          Record Retention
        </button>
      )}
      {!isManagedLocked && (
        <button role="tab" aria-selected={tab === 'storage'} {...tabAttrs('backup', 'storage', tab)} tabIndex={tab === 'storage' ? 0 : -1} type="button" className={`btn sm${tab === 'storage' ? ' active' : ''}`} onClick={() => setTab('storage')}>
          Storage &amp; Files
        </button>
      )}
      <button role="tab" aria-selected={tab === 'onboarding'} {...tabAttrs('backup', 'onboarding', tab)} tabIndex={tab === 'onboarding' ? 0 : -1} type="button" className={`btn sm${tab === 'onboarding' ? ' active' : ''}`} onClick={() => setTab('onboarding')}>
        Launch &amp; Demo Setup
      </button>
    </div>
  );
}
