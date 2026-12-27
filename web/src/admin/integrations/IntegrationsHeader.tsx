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

interface IntegrationsHeaderProps {
  user?: { is_platform_support?: boolean } | null;
  isManagedLocked: boolean;
}

/** The page heading, and who manages the settings a locked-out city cannot change. */
export default function IntegrationsHeader({ user, isManagedLocked }: IntegrationsHeaderProps) {
  return (
    <>
      <div className="between wraps-row">
        <h1 className="flush">Email &amp; Integrations</h1>
        {user?.is_platform_support && (
          <Tag tone="ok">Platform Support Access</Tag>
        )}
      </div>
      {isManagedLocked && (
        <div
          className="surface box-pad gap-below muted"
        >
          Email (SMTP), Google Cloud, and AI Assistant credentials, Print &amp; Mail, and webhooks are managed by your hosting provider. You can manage Subscribers &amp; Bulletins, Stripe payments, and Microsoft 365 SSO here.
        </div>
      )}
    </>
  );
}
