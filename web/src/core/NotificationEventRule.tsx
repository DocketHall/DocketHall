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

/* One event's routing in the notifications card: its channels, staff users and extra addresses. */

import React from 'react';
import type { NotificationEvent, NotificationRule, NotificationUser } from './componentTypes.js';

export const EMPTY_RULE: NotificationRule = { user_ids: [], extra_emails: '', email_enabled: true, gavel_enabled: true };

interface NotificationEventRuleProps {
  moduleId: string;
  event: NotificationEvent;
  rule: NotificationRule;
  users: NotificationUser[];
  onToggleChannel: (eventKey: string, channel: 'gavel_enabled' | 'email_enabled') => void;
  onToggleUser: (eventKey: string, userId: number) => void;
  onExtraEmails: (eventKey: string, value: string) => void;
}

export default function NotificationEventRule({ moduleId, event: ev, rule, users, onToggleChannel, onToggleUser, onExtraEmails }: NotificationEventRuleProps) {
  const gavelOn = rule.gavel_enabled !== false;
  const emailOn = rule.email_enabled !== false;
  // Whether an email would really go to somebody.
  const emailed = emailOn && Boolean(ev.everyone || rule.user_ids.length || rule.extra_emails.trim());
  const unsent = emailOn && !emailed ? ' (no one chosen for email)' : '';
  const channelSummary = gavelOn && emailed
    ? 'Gavel + Email'
    : gavelOn
      ? `Gavel only${unsent}`
      : emailed
        ? 'Email only'
        : emailOn ? 'No one chosen for email' : 'Disabled (neither)';
  return (
    <div
      role="group"
      aria-labelledby={`notif-ev-${moduleId}-${ev.key}`}
      className="surface stack box-pad"
    >
      <div className="between wraps">
        <div>
          <strong id={`notif-ev-${moduleId}-${ev.key}`} className="small-text">{ev.label}</strong>
          {ev.description && (
            <div className="muted help-text">
              {ev.description}
            </div>
          )}
        </div>
        <span className="badge" style={{ background: gavelOn || emailOn ? 'var(--cd-blue-50)' : 'var(--cd-slate-100)', color: gavelOn || emailOn ? 'var(--cd-blue-700)' : 'var(--cd-slate-500)' }}>
          {channelSummary}
        </span>
      </div>

      <div className="cluster">
        <label className="icon-row small-strong">
          <input
            type="checkbox"

            checked={gavelOn}
            onChange={() => onToggleChannel(ev.key, 'gavel_enabled')}
          />
          <span>In-app Gavel notification</span>
        </label>
        <label className="icon-row small-strong">
          <input
            type="checkbox"

            checked={emailOn}
            onChange={() => onToggleChannel(ev.key, 'email_enabled')}
          />
          <span>Email notification</span>
        </label>
      </div>

      <div role="group" aria-label={`Notify DocketHall Users: ${ev.label}`}>
        <div className="card-subject">
          Notify DocketHall Users
        </div>
        <div className="muted help-text gap-below-sm">
          {ev.everyone
            ? 'With no one ticked and no address entered, everyone with permission for this module is emailed.'
            : 'Email goes only to the people ticked and the addresses entered.'}
        </div>
        {users.length === 0 ? (
          <div className="muted small-text">
            No active staff users found in User Management.
          </div>
        ) : (
          <div className="cluster">
            {users.map((u) => (
              <label
                key={u.id}
                className="icon-row small-text"
              >
                <input
                  type="checkbox"

                  checked={rule.user_ids.includes(u.id)}
                  onChange={() => onToggleUser(ev.key, u.id)}
                />
                <span>
                  {u.username} <span className="muted">{u.email ? `(${u.email})` : '(no email — gavel only)'}</span>
                </span>
              </label>
            ))}
          </div>
        )}
      </div>

      <div className="field">
        <label htmlFor={`extra-${moduleId}-${ev.key}`} className="small-text">
          Additional Email Addresses (comma-separated, optional)
        </label>
        <input
          id={`extra-${moduleId}-${ev.key}`}
          placeholder="e.g. clerk@city.gov, inspector@city.gov"
          value={rule.extra_emails}
          disabled={!emailOn}
          onChange={(e) => onExtraEmails(ev.key, e.target.value)}
        />
      </div>
    </div>
  );
}
