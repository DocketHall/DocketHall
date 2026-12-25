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

/** The saved settings of each integration, as the server sends them (api/app/integrations/). */

/** The line under a form that says how the last action went. */
export interface StatusLine {
  text: string;
  isError: boolean;
}

export interface EmailConfig {
  smtp_host?: string;
  smtp_port?: number;
  smtp_username?: string;
  sender_email?: string;
  enabled?: boolean;
  configured?: boolean;
  has_password?: boolean;
  password_masked?: string;
  validated_at?: string | null;
  last_status?: string;
}

export interface GoogleConfig {
  project_id?: string;
  enabled?: boolean;
  has_api_key?: boolean;
  api_key_masked?: string;
  validated_at?: string | null;
  last_status?: string;
}

export interface AiConfig {
  configured?: boolean;
  gemini_configured?: boolean;
  meta_configured?: boolean;
  model?: string;
  source?: string;
  daily_spend_limit_usd?: number | null;
  external_search_urls?: string[];
  available_models?: string[];
  today_spend_usd?: number;
  today_requests?: number;
}

export interface O365Config {
  enabled?: boolean;
  tenant_id?: string;
  client_id?: string;
  allowed_domains?: string;
  auto_provision?: boolean;
  default_role?: string;
  has_client_secret?: boolean;
  redirect_uri?: string;
}

export interface PrintMailConfig {
  enabled?: boolean;
  vendor?: MailVendor;
  api_url?: string;
  from_name?: string;
  from_address_line1?: string;
  from_city?: string;
  from_state?: string;
  from_zip?: string;
  address_placement?: string;
  color?: boolean;
  has_api_key?: boolean;
  api_key_masked?: string;
  has_webhook_secret?: boolean;
}

export type MailVendor = 'lob' | 'postgrid' | 'custom_webhook';

export interface StripeConfig {
  publishable_key?: string;
  currency?: string;
  external_payment_url?: string;
  enabled?: boolean;
  has_secret_key?: boolean;
  secret_key_masked?: string;
  has_webhook_secret?: boolean;
  last_status?: string;
}

export interface SubscriptionTopic {
  id: string;
  label: string;
}

export interface Subscriber {
  id: number;
  email: string;
  topic: string;
  topic_label: string;
  is_active: boolean;
  created_at: string | null;
}

/** `/api/subscriptions`. */
export interface SubscriberData {
  topics: SubscriptionTopic[];
  counts: Record<string, number>;
  subscribers: Subscriber[];
  total: number;
}

export interface Webhook {
  id: number;
  name: string;
  target_url: string;
  url?: string; // the server does not send it, but the Delete button's name falls back to it
  secret_preview: string;
  events: string[];
  enabled: boolean;
}

export interface WebhookDelivery {
  id: number;
  webhook_name: string;
  event_type: string;
  status_code: number | null;
  success: boolean;
  error_message: string | null;
  delivered_at: string;
}

export interface WebhookEvent {
  key: string;
  label: string;
}

export interface OutboxMessage {
  id: number;
  kind: 'email' | 'sms' | 'webhook';
  subject: string;
  recipient: string;
  status: string;
  attempts: number;
  last_error: string;
  created_at: string;
  can_retry: boolean;
}
