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
import { tabPanelAttrs } from './a11y.js';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import { PrintMailCard, StripePaymentsCard } from './IntegrationsCards.jsx';
import WebhooksTab from './WebhooksTab.jsx';
import UnsentMessagesCard from './UnsentMessagesCard.jsx';
import { usePageTitle } from './pageTitle.js';
import EmailTab from './integrations/EmailTab.jsx';
import GeminiTab from './integrations/GeminiTab.jsx';
import GoogleTab from './integrations/GoogleTab.jsx';
import IntegrationsHeader from './integrations/IntegrationsHeader.jsx';
import IntegrationsTabs from './integrations/IntegrationsTabs.jsx';
import O365Tab from './integrations/O365Tab.jsx';
import SubscribersTab from './integrations/SubscribersTab.jsx';
import { useEmailSettings } from './integrations/useEmailSettings.js';
import { useGeminiSettings } from './integrations/useGeminiSettings.js';
import { useGoogleSettings } from './integrations/useGoogleSettings.js';
import { useO365Settings } from './integrations/useO365Settings.js';
import { useSettingsLoader } from './integrations/useSettingsLoader.js';
import { useSubscribers } from './integrations/useSubscribers.js';

const INTEGRATIONS_TABS = ['email', 'subscribers', 'payments', 'print_mail', 'webhooks', 'google', 'gemini', 'o365'];
const TAB_TITLES = { email: 'Outgoing Email', subscribers: 'Subscribers', payments: 'Payments', print_mail: 'Print & Mail', webhooks: 'Webhooks', o365: 'Microsoft 365', google: 'Google Cloud', gemini: 'AI Assistant' };

export default function IntegrationsPage({ user = null, initialTab = '' }) {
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
        <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
          The saved settings could not be loaded, so they cannot be changed yet. {loadErrors[tab]}{' '}
          <button type="button" className="btn sm" onClick={() => loadConfig([tab])}>Try again</button>
        </div>
      )}

      {tab === 'o365' && <O365Tab o365={o365} reload={loadConfig} />}

      {!isManagedLocked && tab === 'gemini' && <GeminiTab gemini={gemini} />}

      {!isManagedLocked && tab === 'google' && <GoogleTab google={google} />}

      {tab === 'email' && <EmailTab email={email} isManagedLocked={isManagedLocked} />}

      {tab === 'email' && <UnsentMessagesCard />}

      {tab === 'subscribers' && <SubscribersTab subscribers={subscribers} loadError={loadErrors.subscribers} showToast={showToast} />}

      {tab === 'payments' && <StripePaymentsCard showToast={showToast} />}
      {tab === 'print_mail' && !isManagedLocked && <PrintMailCard showToast={showToast} />}
      {tab === 'webhooks' && !isManagedLocked && <WebhooksTab />}
      </div>
    </section>
  );
}
