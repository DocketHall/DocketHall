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

interface IntegrationsTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  isManagedLocked: boolean;
  subTotal: number;
}

export default function IntegrationsTabs({ tab, setTab, isManagedLocked, subTotal }: IntegrationsTabsProps) {
  const button = (id: string, label: React.ReactNode) => (
    <button role="tab" aria-selected={tab === id} {...tabAttrs('integrations', id, tab)} tabIndex={tab === id ? 0 : -1} type="button" className={`btn sm${tab === id ? ' active' : ''}`} onClick={() => setTab(id)}>
      {label}
    </button>
  );
  return (
    <div className="tabs" role="tablist" aria-label="Integrations sections" onKeyDown={handleTabListKeyDown}>
      {button('email', 'Outgoing Email (SMTP)')}
      {button('subscribers', <>Subscribers &amp; Bulletins ({subTotal})</>)}
      {button('payments', 'Payments (Stripe)')}
      {!isManagedLocked && button('print_mail', 'Print & Mail')}
      {!isManagedLocked && button('webhooks', 'Webhooks')}
      {button('o365', 'Microsoft 365 SSO')}
      {!isManagedLocked && (
        <>
          {button('google', 'Google Cloud')}
          {button('gemini', 'AI Assistant')}
        </>
      )}
    </div>
  );
}
