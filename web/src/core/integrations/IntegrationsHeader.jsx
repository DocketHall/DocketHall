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

/** The page heading, and who manages the settings a locked-out city cannot change. */
export default function IntegrationsHeader({ user, isManagedLocked }) {
  return (
    <>
      <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem', marginBottom: '.5rem' }}>
        <h1 style={{ margin: 0 }}>Email &amp; Integrations</h1>
        {user?.is_platform_support && (
          <span className="badge active">Platform Support Access</span>
        )}
      </div>
      {isManagedLocked && (
        <div
          style={{
            background: 'var(--cd-slate-50)',
            border: '1px solid var(--cd-slate-300)',
            borderRadius: 6,
            padding: '.65rem .85rem',
            marginBottom: '.75rem',
            fontSize: '.88rem',
            color: 'var(--cd-slate-700)',
          }}
        >
          Email (SMTP), Google Cloud, and AI Assistant credentials, Print &amp; Mail, and webhooks are managed by your hosting provider. You can manage Subscribers &amp; Bulletins, Stripe payments, and Microsoft 365 SSO here.
        </div>
      )}
    </>
  );
}
