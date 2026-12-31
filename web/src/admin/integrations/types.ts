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

import type {
  AiDisabledOut,
  AiSettingsOut,
  AiStatusOut,
  AvailableScopeOut,
  EmailConfigOut,
  GoogleConfigOut,
  MailchimpImportResultOut,
  O365ConfigOut,
  OutboxMessageOut,
  OutboxOut,
  PrintMailConfigOut,
  RecentDeliveryOut,
  StaffTopicOut,
  StaffWebhookOut,
  StripeSettingsOut,
  SubscriberDataOut,
  SubscriberOut,
} from '../../core/apiTypes/index.js';

/** The saved settings of each integration, as the server sends them (api/app/integrations/). */

/** The line under a form that says how the last action went. */
export interface StatusLine {
  text: string;
  isError: boolean;
}

/**
 * `/api/integrations/email`. Under managed hosting, a city's own administrator is sent only the first
 * group of fields, with `managed`.
 */
export type EmailConfig = EmailConfigOut;

/** `/api/integrations/google-cloud`, with the same shorter answer under managed hosting. */
export type GoogleConfig = GoogleConfigOut;

/** What every answer about the assistant's settings holds (`DELETE /api/ai/config` sends no more). */
export type AiKeys = AiDisabledOut;

/** `PUT /api/ai/config`. */
export type AiSaved = AiSettingsOut;

/** `/api/ai/status`. */
export type AiStatus = AiStatusOut;

/** The settings as the screen holds them: the status, brought up to date by later answers. */
export type AiConfig = AiKeys & Partial<Omit<AiStatus, keyof AiKeys>>;

export type O365Config = O365ConfigOut;

/** `/api/integrations/print-mail`, with the same shorter answer under managed hosting. */
export type PrintMailConfig = PrintMailConfigOut;

export type MailVendor = 'lob' | 'postgrid' | 'custom_webhook';

/** `/api/payments/admin/stripe`. */
export type StripeConfig = StripeSettingsOut;

export type SubscriptionTopic = StaffTopicOut;

export type Subscriber = SubscriberOut;

/** `/api/subscriptions`. */
export type SubscriberData = SubscriberDataOut;

/** `POST /api/communications/newsletters/import-csv`. */
export type MailchimpImportResult = MailchimpImportResultOut;

export type Webhook = StaffWebhookOut;

export type WebhookDelivery = RecentDeliveryOut;

export type WebhookEvent = AvailableScopeOut;

export type OutboxMessage = OutboxMessageOut;

/** `/api/integrations/outbox`. */
export type Outbox = OutboxOut;
