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
import TabList from '../../core/TabList.jsx';

interface BackupTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  tabs: string[];
  isManagedLocked: boolean;
}

export default function BackupTabs({ tab, setTab, tabs, isManagedLocked }: BackupTabsProps) {
  return (
    <TabList
      label="Backup and restore sections"
      prefix="backup"
      tab={tab}
      onTab={setTab}
      tabs={[
        tabs.includes('manual') && ['manual', 'Manual Backup & Restore'],
        !isManagedLocked && ['offsite', 'Scheduled Offsite (S3)'],
        !isManagedLocked && ['retention', 'Record Retention'],
        !isManagedLocked && ['storage', 'Storage & Files'],
        ['onboarding', 'Launch & Demo Setup'],
      ]}
    />
  );
}
