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
import Kept from '../../core/Kept.jsx';
import { tabPanelAttrs } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import { useTab } from '../../core/address.js';
import { PrintMailCard, StripePaymentsCard } from './IntegrationsCards.jsx';
import WebhooksTab from './WebhooksTab.jsx';
import UnsentMessagesCard from './UnsentMessagesCard.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import EmailTab from './EmailTab.jsx';
import GeminiTab from './GeminiTab.jsx';
import GoogleTab from './GoogleTab.jsx';
import IntegrationsHeader from './IntegrationsHeader.jsx';
import IntegrationsTabs from './IntegrationsTabs.jsx';
import O365Tab from './O365Tab.jsx';
import SectionLoadError from './SectionLoadError.jsx';
import SubscribersTab from './SubscribersTab.jsx';
import { useSubscribers } from './useSubscribers.js';

const INTEGRATIONS_TABS = ['email', 'subscribers', 'payments', 'print_mail', 'webhooks', 'google', 'gemini', 'o365'];
const TAB_TITLES: Record<string, string> = { email: 'Outgoing Email', subscribers: 'Subscribers', payments: 'Payments', print_mail: 'Print & Mail', webhooks: 'Webhooks', o365: 'Microsoft 365', google: 'Google Cloud', gemini: 'AI Assistant' };

interface IntegrationsPageProps {
  user?: { can_manage_infra?: boolean; is_platform_support?: boolean } | null;
}

export default function IntegrationsPage({ user = null }: IntegrationsPageProps) {
  // Email, Google, AI, Print & Mail and webhook settings need infrastructure access.
  const isManagedLocked = user?.can_manage_infra === false;
  const showToast = useToast();
  const [tab, setTab] = useTab('integrations', INTEGRATIONS_TABS);
  usePageTitle(TAB_TITLES[tab]);
  const subscribers = useSubscribers(showToast);

  return (
    <section id="section-integrations">
      <IntegrationsHeader user={user} isManagedLocked={isManagedLocked} />
      <IntegrationsTabs tab={tab} setTab={setTab} isManagedLocked={isManagedLocked} subTotal={subscribers.subTotal} />
      <div {...tabPanelAttrs('integrations', tab)}>

      {/* What is typed in these survives switching tabs. */}
      <Kept shown={tab === 'o365'}><O365Tab /></Kept>
      {!isManagedLocked && <Kept shown={tab === 'gemini'}><GeminiTab /></Kept>}
      {!isManagedLocked && <Kept shown={tab === 'google'}><GoogleTab /></Kept>}
      <Kept shown={tab === 'email'}><EmailTab isManagedLocked={isManagedLocked} /></Kept>

      {tab === 'email' && <UnsentMessagesCard />}

      {tab === 'subscribers' && <SectionLoadError message={subscribers.loadError} onRetry={subscribers.reload} />}
      {tab === 'subscribers' && <SubscribersTab subscribers={subscribers} showToast={showToast} />}

      {tab === 'payments' && <StripePaymentsCard showToast={showToast} />}
      {tab === 'print_mail' && !isManagedLocked && <PrintMailCard showToast={showToast} />}
      {tab === 'webhooks' && !isManagedLocked && <WebhooksTab />}
      </div>
    </section>
  );
}
