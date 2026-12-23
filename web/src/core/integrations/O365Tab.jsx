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
import BusyButton from '../BusyButton.jsx';
import FormError from '../FormError.jsx';
import O365Fields from './O365Fields.jsx';

export default function O365Tab({ o365, reload }) {
  const { o365Cfg, o365Enabled, setO365Enabled, o365Busy, o365Msg, o365Error, removeO365, saveO365 } = o365;
  return (
    <div className="card">
      <div className="between u-margin-bottom-0p75rem">
        <div>
          <h2 className="u-margin-0">Microsoft 365 / Entra ID SSO (Optional)</h2>
          <p className="muted u-margin-4px-0-0">
            Allow staff and council members to sign in with their municipal Microsoft 365 account via OpenID Connect.
          </p>
        </div>
        <span className={`badge ${o365Cfg?.enabled ? 'active' : 'draft'}`}>
          {o365Cfg?.enabled ? 'Enabled' : 'Optional / Off'}
        </span>
      </div>
      {o365Cfg?.redirect_uri && (
        <div className="u-background-slate-50 u-border-1px-solid-slate-200 u-border-radius-6px u-padding-0p65rem u-margin-bottom-0p9rem u-font-size-0p85rem">
          <strong>Azure Redirect URI:</strong> <code>{o365Cfg.redirect_uri}</code>
        </div>
      )}
      <form
        onSubmit={saveO365}
        className="u-display-grid u-gap-0p75rem u-max-width-560px"
      >
        <FormError error={o365Error} fields={{ tenant_id: 'o365-tid', client_id: 'o365-cid', client_secret: 'o365-sec', allowed_domains: 'o365-dom', default_role: 'o365-role' }} />
        <label className="u-display-flex u-align-items-center u-gap-0p5rem u-cursor-pointer">
          <input type="checkbox" className="u-width-auto" checked={o365Enabled} onChange={(e) => setO365Enabled(e.target.checked)} />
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
          {o365Msg.text && <span role="status" className="ok-msg u-margin-0">{o365Msg.text}</span>}
        </div>
      </form>
    </div>
  );
}
