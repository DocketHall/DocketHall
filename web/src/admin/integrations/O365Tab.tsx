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
import Tag from '../../core/Tag.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import O365Fields from './O365Fields.jsx';
import type { O365Settings } from './useO365Settings.js';

interface O365TabProps {
  o365: O365Settings;
  reload: Parameters<O365Settings['removeO365']>[0];
}

export default function O365Tab({ o365, reload }: O365TabProps) {
  const { o365Cfg, o365Enabled, setO365Enabled, o365Busy, o365Msg, o365Error, removeO365, saveO365 } = o365;
  return (
    <div className="card">
      <div className="between gap-below">
        <div>
          <h2 className="flush">Microsoft 365 / Entra ID SSO (Optional)</h2>
          <p className="muted subtitle">
            Allow staff and council members to sign in with their municipal Microsoft 365 account via OpenID Connect.
          </p>
        </div>
        <Tag tone={o365Cfg?.enabled ? 'ok' : 'warn'}>
          {o365Cfg?.enabled ? 'Enabled' : 'Optional / Off'}
        </Tag>
      </div>
      {o365Cfg?.redirect_uri && (
        <div className="surface box-pad gap-below small-text">
          <strong>Azure Redirect URI:</strong> <code>{o365Cfg.redirect_uri}</code>
        </div>
      )}
      <form
        data-no-unsaved
        onSubmit={saveO365}
        className="single-column column-narrow"
      >
        <FormError error={o365Error} fields={{ tenant_id: 'o365-tid', client_id: 'o365-cid', client_secret: 'o365-sec', allowed_domains: 'o365-dom', default_role: 'o365-role' }} />
        <label className="check-option">
          <input type="checkbox" checked={o365Enabled} onChange={(e) => setO365Enabled(e.target.checked)} />
          <span>Enable &ldquo;Sign in with Microsoft&rdquo; on login screen</span>
        </label>
        <O365Fields o365={o365} />
        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={o365Busy || !o365Cfg}>{o365Busy ? 'Saving…' : 'Save Microsoft 365 SSO'}</BusyButton>
          {o365Cfg?.has_client_secret && (
            <BusyButton
              type="button"
              className="btn danger"
              busy={o365Busy}
              onClick={() => removeO365(reload)}
            >
              Remove
            </BusyButton>
          )}
          <LiveStatus className="ok-msg flush">{o365Msg.text}</LiveStatus>
        </div>
      </form>
    </div>
  );
}
