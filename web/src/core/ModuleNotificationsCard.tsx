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

import React, { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { NotificationEvent, NotificationRule, NotificationUser } from './componentTypes.js';
import { api } from './api.js';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';
import LoadError from './LoadError.jsx';
import NotificationEventRule, { EMPTY_RULE } from './NotificationEventRule.jsx';
import type { ModuleNotificationOut, NotificationUserOut } from './apiTypes/index.js';

interface ModuleNotificationsCardProps {
  moduleId: string;
  title?: string;
  events?: NotificationEvent[];
}

export default function ModuleNotificationsCard({ moduleId, title = 'Notifications & Routing', events = [] }: ModuleNotificationsCardProps) {
  const showToast = useToast();
  const [users, setUsers] = useState<NotificationUser[]>([]);
  const [rules, setRules] = useState<Record<string, NotificationRule>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [loadError, setLoadError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [userList, routing] = await Promise.all([
        api<NotificationUserOut[]>(`/api/integrations/notification-users?module_id=${moduleId}`),
        api<ModuleNotificationOut>(`/api/integrations/notifications/${moduleId}`),
      ]);
      setUsers(Array.isArray(userList) ? userList : []);
      // Someone chosen earlier may since have been disabled or lost their access. They are not listed, so drop them.
      const activeIds = new Set((Array.isArray(userList) ? userList : []).map((u: NotificationUser) => u.id));
      const initial: Record<string, NotificationRule> = {};
      const loadedRules = routing?.rules || {};
      for (const ev of events) {
        const existing = loadedRules[ev.key] || {};
        initial[ev.key] = {
          user_ids: (Array.isArray(existing.user_ids) ? existing.user_ids : []).filter((id: number) => activeIds.has(id)),
          extra_emails: existing.extra_emails || '',
          email_enabled: existing.email_enabled !== false,
          gavel_enabled: existing.gavel_enabled !== false,
        };
      }
      setRules(initial);
    } catch (err) {
      setLoadError((err as Error).message || 'Could not load notification settings.'); // api() throws errors
    } finally {
      setLoading(false);
    }
  }, [moduleId, events]);

  useEffect(() => { void load(); }, [load]);

  function toggleUser(eventKey: string, userId: number) {
    setRules((prev) => {
      const cur = prev[eventKey] || EMPTY_RULE;
      const exists = cur.user_ids.includes(userId);
      const nextIds = exists
        ? cur.user_ids.filter((id) => id !== userId)
        : [...cur.user_ids, userId];
      return {
        ...prev,
        [eventKey]: { ...cur, user_ids: nextIds },
      };
    });
  }

  function toggleChannel(eventKey: string, field: 'gavel_enabled' | 'email_enabled') {
    setRules((prev) => {
      const cur = prev[eventKey] || EMPTY_RULE;
      return {
        ...prev,
        [eventKey]: { ...cur, [field]: cur[field] === false },
      };
    });
  }

  function setExtraEmails(eventKey: string, value: string) {
    setRules((prev) => {
      const cur = prev[eventKey] || EMPTY_RULE;
      return {
        ...prev,
        [eventKey]: { ...cur, extra_emails: value },
      };
    });
  }

  const [saveError, setSaveError] = useState<unknown>(null);
  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setSaveError(null);
    setSaving(true);
    try {
      const res = await api<ModuleNotificationOut>(`/api/integrations/notifications/${moduleId}`, {
        method: 'PUT',
        body: JSON.stringify({ rules }),
      });
      if (res?.rules) {
        setRules((prev) => ({ ...prev, ...res.rules }));
      }
      showToast('Notification routing saved', 'ok');
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  }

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

      {loading ? (
        <LoadingSkeleton variant="table" label="Loading notification settings…" />
      ) : loadError ? (
        <LoadError message={loadError} onRetry={load} />
      ) : (
        <form onSubmit={handleSave} className="stack-lg">
          <FormError error={saveError} />
          {events.map((ev) => (
            <NotificationEventRule
              key={ev.key}
              moduleId={moduleId}
              event={ev}
              rule={rules[ev.key] || EMPTY_RULE}
              users={users}
              onToggleChannel={toggleChannel}
              onToggleUser={toggleUser}
              onExtraEmails={setExtraEmails}
            />
          ))}

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={saving}>
              {saving ? 'Saving…' : 'Save Notification Routing'}
            </BusyButton>
          </div>
        </form>
      )}
    </div>
  );
}
