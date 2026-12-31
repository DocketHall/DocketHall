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

import React, { useState } from 'react';
import { useWatch } from 'react-hook-form';
import type { NotificationEvent, NotificationRule, NotificationUser } from './componentTypes.js';
import { api } from './api.js';
import { together } from './loaded.js';
import { useApi } from './useApi.js';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import Form from './Form.jsx';
import { useAppForm } from './form.js';
import LoadError from './LoadError.jsx';
import NotificationEventRule, { EMPTY_RULE } from './NotificationEventRule.jsx';
import type { ModuleNotificationOut, NotificationUserOut } from './apiTypes/index.js';

interface ModuleNotificationsCardProps {
  moduleId: string;
  title?: string;
  events?: NotificationEvent[];
}

/** The saved rules. Someone chosen earlier may since have been disabled or lost their access. They are not listed, so drop them. */
function savedRules(events: NotificationEvent[], users: NotificationUser[], routing: ModuleNotificationOut) {
  const active = new Set(users.map((u) => u.id));
  return Object.fromEntries(events.map(({ key }): [string, NotificationRule] => {
    const existing: Partial<NotificationRule> = routing.rules?.[key] || {};
    return [key, {
      user_ids: (existing.user_ids || []).filter((id) => active.has(id)),
      extra_emails: existing.extra_emails || '',
      email_enabled: existing.email_enabled !== false,
      gavel_enabled: existing.gavel_enabled !== false,
    }];
  }));
}

function RoutingForm({ moduleId, events, users, routing }: {
  moduleId: string; events: NotificationEvent[]; users: NotificationUser[]; routing: ModuleNotificationOut;
}) {
  const showToast = useToast();
  const [saved, setSaved] = useState(() => savedRules(events, users, routing));
  const form = useAppForm({
    values: { rules: saved },
    send: (values) => api<ModuleNotificationOut>(`/api/integrations/notifications/${moduleId}`, { method: 'PUT', body: JSON.stringify(values) }),
    done: (res, values) => {
      setSaved({ ...values.rules, ...res?.rules });
      showToast('Notification routing saved', 'ok');
    },
  });
  const rules = useWatch({ control: form.control, name: 'rules' });

  return (
    <Form of={form} className="stack-lg">
      {events.map((ev) => (
        <NotificationEventRule
          key={ev.key}
          moduleId={moduleId}
          event={ev}
          rule={rules[ev.key] || EMPTY_RULE}
          users={users}
          onChange={(rule) => form.set('rules', { ...form.getValues('rules'), [ev.key]: rule })}
        />
      ))}

      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>
          {form.busy ? 'Saving…' : 'Save Notification Routing'}
        </BusyButton>
      </div>
    </Form>
  );
}

const FALLBACK = 'Could not load notification settings.';

export default function ModuleNotificationsCard({ moduleId, title = 'Notifications & Routing', events = [] }: ModuleNotificationsCardProps) {
  const users = useApi<NotificationUserOut[]>(`/api/integrations/notification-users?module_id=${moduleId}`, { once: true, fallback: FALLBACK });
  const routing = useApi<ModuleNotificationOut>(`/api/integrations/notifications/${moduleId}`, { once: true, fallback: FALLBACK });
  const { error, reload } = together(users, routing);
  return (
    <div className="card gap-above">
      <div className="between gap-below-sm">
        <div>
          <h2 className="flush">{title}</h2>
          <p className="muted subtitle">
            Choose whether each event triggers an in-app Gavel notification, an Email, both, or neither,
            and select which DocketHall users and additional email addresses receive it. With no user ticked, the Gavel
            notification reaches all staff with module permission. Outgoing email is set up under Site &amp; Access → Email &amp; Integrations.
          </p>
        </div>
      </div>

      {error ? (
        <LoadError message={error} onRetry={reload} />
      ) : users.data && routing.data ? (
        <RoutingForm key={moduleId} moduleId={moduleId} events={events} users={users.data} routing={routing.data} />
      ) : (
        <LoadingSkeleton variant="table" label="Loading notification settings…" />
      )}
    </div>
  );
}
