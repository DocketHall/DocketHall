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
import { tabPanelAttrs } from './a11y.js';
import StorageFilesPanel from './StorageFilesPanel.jsx';
import { useUrlTab } from './useUrlTab.js';
import { usePageTitle } from './pageTitle.js';
import BackupAlerts from './backup/BackupAlerts.jsx';
import BackupTabs from './backup/BackupTabs.jsx';
import ManualTab from './backup/ManualTab.jsx';
import OffsiteTab from './backup/OffsiteTab.jsx';
import OnboardingTab from './backup/OnboardingTab.jsx';
import RetentionTab from './backup/RetentionTab.jsx';
import { useArchiveForms } from './backup/useArchiveForms.js';
import { useBackupJobs } from './backup/useBackupJobs.js';
import { useBackupPolicy } from './backup/useBackupPolicy.js';
import { useReadiness } from './backup/useReadiness.js';

const BACKUP_TABS = ['manual', 'offsite', 'retention', 'storage', 'onboarding'];
const BACKUP_TABS_ADMIN_ONLY = ['manual', 'onboarding'];
const BACKUP_TABS_STAFF = ['onboarding'];

export default function BackupRestorePage({ reminderDays, onRefreshBackupBanner, onRestored, user = null, initialTab = '' }) {
  // Archives, policies and storage need infrastructure access; the reminder needs an administrator.
  const isManagedLocked = user?.can_manage_infra === false;
  const isAdmin = !user || user.role === 'admin';
  let tabs = BACKUP_TABS;
  if (isManagedLocked) tabs = isAdmin ? BACKUP_TABS_ADMIN_ONLY : BACKUP_TABS_STAFF;
  const [tab, setTab] = useUrlTab('preferences-backup', tabs, tabs[0], initialTab);
  usePageTitle({ onboarding: 'Onboarding', manual: 'Manual Backup', offsite: 'Offsite Backups', retention: 'Retention', storage: 'Storage' }[tab]);
  // One per form: { reminder, restore, offsite, retention }
  const [formErrors, setFormErrors] = useState(/** @type {Record<string, any>} */ ({}));
  const setFormError = (form, error) => setFormErrors((prev) => ({ ...prev, [form]: error }));
  const checklist = useReadiness();
  const settings = useBackupPolicy({ isManagedLocked, setFormError });
  const { policy, policyError, loadPolicy, refreshAfterJob } = settings;
  const archive = useArchiveForms({ reminderDays, onRefreshBackupBanner, onRestored, setFormError });
  const jobs = useBackupJobs({ onRefreshBackupBanner, refreshAfterJob });

  return (
    <section id="section-preferences-backup">
      <h1>Backup &amp; Restore</h1>
      <BackupAlerts policy={policy} offsiteError={jobs.offsiteError} policyError={policyError} loadPolicy={loadPolicy} />
      <BackupTabs tab={tab} setTab={setTab} tabs={tabs} isManagedLocked={isManagedLocked} />
      <div {...tabPanelAttrs('backup', tab)}>

      {tab === 'onboarding' && <OnboardingTab checklist={checklist} />}

      {tab === 'manual' && (
        <ManualTab
          isManagedLocked={isManagedLocked}
          archive={archive}
          formErrors={formErrors}
          onRefreshBackupBanner={onRefreshBackupBanner}
          refreshAfterJob={refreshAfterJob}
        />
      )}

      {tab === 'offsite' && !isManagedLocked && <OffsiteTab settings={settings} jobs={jobs} formErrors={formErrors} />}

      {tab === 'retention' && !isManagedLocked && <RetentionTab settings={settings} jobs={jobs} formErrors={formErrors} />}

      {tab === 'storage' && !isManagedLocked && <StorageFilesPanel />}
      </div>
    </section>
  );
}
