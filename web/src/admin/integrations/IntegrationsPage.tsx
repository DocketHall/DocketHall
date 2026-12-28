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
import LoadError from '../../core/LoadError.jsx';
import { tabPanelAttrs } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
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
import SubscribersTab from './SubscribersTab.jsx';
import { useEmailSettings } from './useEmailSettings.js';
import { useGeminiSettings } from './useGeminiSettings.js';
import { useGoogleSettings } from './useGoogleSettings.js';
import { useO365Settings } from './useO365Settings.js';
import { useSettingsLoader } from './useSettingsLoader.js';
import type { SettingsSection } from './useSettingsLoader.js';
import { useSubscribers } from './useSubscribers.js';

const INTEGRATIONS_TABS = ['email', 'subscribers', 'payments', 'print_mail', 'webhooks', 'google', 'gemini', 'o365'];
const TAB_TITLES: Record<string, string> = { email: 'Outgoing Email', subscribers: 'Subscribers', payments: 'Payments', print_mail: 'Print & Mail', webhooks: 'Webhooks', o365: 'Microsoft 365', google: 'Google Cloud', gemini: 'AI Assistant' };

interface IntegrationsPageProps {
  user?: { can_manage_infra?: boolean; is_platform_support?: boolean } | null;
  initialTab?: string;
}

export default function IntegrationsPage({ user = null, initialTab = '' }: IntegrationsPageProps) {
  // Email, Google, AI, Print & Mail and webhook settings need infrastructure access.
  const isManagedLocked = user?.can_manage_infra === false;
  const showToast = useToast();
  const [tab, setTab] = useUrlTab('integrations', INTEGRATIONS_TABS, 'email', initialTab);
  usePageTitle(TAB_TITLES[tab]);
  // Every section's state lives here, so what is typed survives switching tabs.
  const google = useGoogleSettings(showToast);
  const email = useEmailSettings(showToast);
  const subscribers = useSubscribers(showToast);
  const gemini = useGeminiSettings(showToast);
  const o365 = useO365Settings();
  const { loadErrors, loadConfig } = useSettingsLoader({
    applyO365: o365.applyO365,
    applyGoogle: google.applyGoogle,
    applyEmail: email.applyEmail,
    applySubscribers: subscribers.applySubscribers,
    applyGemini: gemini.applyGemini,
  });

  return (
    <section id="section-integrations">
      <IntegrationsHeader user={user} isManagedLocked={isManagedLocked} />
      <IntegrationsTabs tab={tab} setTab={setTab} isManagedLocked={isManagedLocked} subTotal={subscribers.subTotal} />
      <div {...tabPanelAttrs('integrations', tab)}>

      {loadErrors[tab] && (
        <LoadError what="The saved settings" message={loadErrors[tab]} onRetry={() => loadConfig([tab as SettingsSection]) /* only a section has a load error */}>
          They cannot be changed yet.
        </LoadError>
      )}

      {tab === 'o365' && <O365Tab o365={o365} reload={loadConfig} />}

      {!isManagedLocked && tab === 'gemini' && <GeminiTab gemini={gemini} />}

      {!isManagedLocked && tab === 'google' && <GoogleTab google={google} />}

      {tab === 'email' && <EmailTab email={email} isManagedLocked={isManagedLocked} />}

      {tab === 'email' && <UnsentMessagesCard />}

      {tab === 'subscribers' && (
        <SubscribersTab
          subscribers={subscribers}
          loadError={loadErrors.subscribers}
          showToast={showToast}
          onReload={() => loadConfig(['subscribers'])}
        />
      )}

      {tab === 'payments' && <StripePaymentsCard showToast={showToast} />}
      {tab === 'print_mail' && !isManagedLocked && <PrintMailCard showToast={showToast} />}
      {tab === 'webhooks' && !isManagedLocked && <WebhooksTab />}
      </div>
    </section>
  );
}
