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
import { tabPanelAttrs } from '../../core/a11y.js';
import StorageFilesPanel from './StorageFilesPanel.jsx';
import Kept from '../../core/Kept.jsx';
import { useTab } from '../../core/address.js';
import { usePageTitle } from '../../core/pageTitle.js';
import BackupAlerts from './BackupAlerts.jsx';
import BackupTabs from './BackupTabs.jsx';
import ManualTab from './ManualTab.jsx';
import OffsiteTab from './OffsiteTab.jsx';
import OnboardingTab from './OnboardingTab.jsx';
import RetentionTab from './RetentionTab.jsx';
import { useBackupPolicy } from './useBackupPolicy.js';
import { useReadiness } from './useReadiness.js';
import { isAdministrator } from '../../core/roles.js';

const BACKUP_TABS = ['manual', 'offsite', 'retention', 'storage', 'onboarding'];
const BACKUP_TABS_ADMIN_ONLY = ['manual', 'onboarding'];
const BACKUP_TABS_STAFF = ['onboarding'];

const TAB_TITLES: Record<string, string> = { onboarding: 'Onboarding', manual: 'Manual Backup', offsite: 'Offsite Backups', retention: 'Retention', storage: 'Storage' };

interface BackupRestorePageProps {
  reminderDays?: number;
  user?: { permissions?: string[]; can_manage_infra?: boolean } | null;
}

export default function BackupRestorePage({ user = null }: BackupRestorePageProps) {
  // Archives, policies and storage need infrastructure access; the reminder needs an administrator.
  const isManagedLocked = user?.can_manage_infra === false;
  const isAdmin = !user || isAdministrator(user);
  let tabs = BACKUP_TABS;
  if (isManagedLocked) tabs = isAdmin ? BACKUP_TABS_ADMIN_ONLY : BACKUP_TABS_STAFF;
  const [tab, setTab] = useTab('preferences-backup', tabs);
  usePageTitle(TAB_TITLES[tab]);
  const checklist = useReadiness();
  const { policy, error, reload } = useBackupPolicy({ hidden: isManagedLocked });
  const [offsiteError, setOffsiteError] = useState('');

  return (
    <section id="section-preferences-backup">
      <h1>Backup &amp; Restore</h1>
      <BackupAlerts policy={policy} offsiteError={offsiteError} policyError={error} loadPolicy={reload} />
      <BackupTabs tab={tab} setTab={setTab} tabs={tabs} isManagedLocked={isManagedLocked} />
      <div {...tabPanelAttrs('backup', tab)}>

      {tab === 'onboarding' && <OnboardingTab checklist={checklist} isAdmin={isAdmin} />}

      {/* What is typed in these survives switching tabs. */}
      <Kept shown={tab === 'manual'}><ManualTab isManagedLocked={isManagedLocked} /></Kept>
      {!isManagedLocked && <Kept shown={tab === 'offsite'}><OffsiteTab onRunError={setOffsiteError} /></Kept>}
      {!isManagedLocked && <Kept shown={tab === 'retention'}><RetentionTab /></Kept>}

      {tab === 'storage' && !isManagedLocked && <StorageFilesPanel />}
      </div>
    </section>
  );
}
