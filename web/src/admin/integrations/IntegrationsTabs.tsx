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

interface IntegrationsTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  isManagedLocked: boolean;
  subTotal: number;
}

export default function IntegrationsTabs({ tab, setTab, isManagedLocked, subTotal }: IntegrationsTabsProps) {
  return (
    <TabList
      label="Integrations sections"
      prefix="integrations"
      tab={tab}
      onTab={setTab}
      tabs={[
        ['email', 'Outgoing Email (SMTP)'],
        ['subscribers', `Subscribers & Bulletins (${subTotal})`],
        ['payments', 'Payments (Stripe)'],
        !isManagedLocked && ['print_mail', 'Print & Mail'],
        !isManagedLocked && ['webhooks', 'Webhooks'],
        ['o365', 'Microsoft 365 SSO'],
        !isManagedLocked && ['google', 'Google Cloud'],
        !isManagedLocked && ['gemini', 'AI Assistant'],
      ]}
    />
  );
}
