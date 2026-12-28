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

/**
 * `/api/integrations/email`. Under managed hosting, a city's own administrator is sent only the first
 * group of fields, with `managed`.
 */
export interface EmailConfig {
  provider: string;
  managed?: true;
  enabled: boolean;
  configured: boolean;
  has_password: boolean;
  smtp_host?: string;
  smtp_port?: number;
  smtp_username?: string;
  sender_email?: string;
  password_masked?: string;
  validated_at?: string | null;
  last_status?: string;
  updated_by?: string;
  updated_at?: string | null;
}

/** `/api/integrations/google-cloud`, with the same shorter answer under managed hosting. */
export interface GoogleConfig {
  provider: string;
  managed?: true;
  enabled: boolean;
  has_api_key: boolean;
  project_id?: string;
  api_key_masked?: string;
  validated_at?: string | null;
  last_status?: string;
  updated_by?: string;
  updated_at?: string | null;
}

/** What every answer about the assistant's settings holds (`DELETE /api/ai/config` sends no more). */
export interface AiKeys {
  configured: boolean;
  gemini_configured: boolean;
  meta_configured: boolean;
  model: string;
  /** The origin of the key of the chosen model. */
  source: AiKeySource;
}

export type AiKeySource = 'integrations' | 'env' | 'none';

/** `PUT /api/ai/config`. */
export interface AiSaved extends AiKeys {
  gemini_source: AiKeySource;
  meta_source: AiKeySource;
  daily_spend_limit_usd: number;
  external_search_urls: string[];
}

/** `/api/ai/status`. */
export interface AiStatus extends AiSaved {
  enabled: boolean;
  can_configure: boolean;
  allowed_tools_count: number;
  available_models: string[];
  today_spend_usd: number;
  today_requests: number;
  /** Null when there is no daily limit. */
  budget_remaining_usd: number | null;
}

/** The settings as the screen holds them: the status, brought up to date by later answers. */
export type AiConfig = AiKeys & Partial<Omit<AiStatus, keyof AiKeys>>;

export interface O365Config {
  enabled: boolean;
  tenant_id: string;
  client_id: string;
  allowed_domains: string;
  auto_provision: boolean;
  default_role: string;
  has_client_secret: boolean;
  redirect_uri: string;
}

/** `/api/integrations/print-mail`, with the same shorter answer under managed hosting. */
export interface PrintMailConfig {
  provider: string;
  managed?: true;
  enabled: boolean;
  has_api_key: boolean;
  vendor?: MailVendor;
  api_url?: string;
  from_name?: string;
  from_address_line1?: string;
  from_city?: string;
  from_state?: string;
  from_zip?: string;
  address_placement?: string;
  color?: boolean;
  api_key_masked?: string;
  has_webhook_secret?: boolean;
  webhook_secret_masked?: string;
  last_status?: string;
  updated_by?: string;
  updated_at?: string | null;
}

export type MailVendor = 'lob' | 'postgrid' | 'custom_webhook';

/** `/api/payments/admin/stripe`. */
export interface StripeConfig {
  provider: string;
  enabled: boolean;
  has_secret_key: boolean;
  secret_key_masked: string;
  publishable_key: string;
  has_webhook_secret: boolean;
  webhook_secret_masked: string;
  currency: string;
  external_payment_url: string;
  validated_at: string | null;
  last_status: string;
  updated_by: string;
  updated_at: string | null;
}

export interface SubscriptionTopic {
  id: string;
  module_id: string;
  label: string;
  description: string;
}

export interface Subscriber {
  id: number;
  email: string;
  topic: string;
  topic_label: string;
  is_active: boolean;
  /** They asked to stop. Neither active nor unsubscribed: the emailed link was never opened. */
  unsubscribed: boolean;
  created_at: string;
}

/** `/api/subscriptions`. */
export interface SubscriberData {
  topics: SubscriptionTopic[];
  counts: Record<string, number>;
  subscribers: Subscriber[];
  total: number;
  user_count?: number;
}

/** `POST /api/subscriptions/import-csv`. */
export interface MailchimpImportResult {
  dry_run: boolean;
  topic: string;
  valid: number;
  new: number;
  already_subscribed: number;
  skipped_status: number;
  invalid: number;
}

export interface DigestItem {
  title?: string;
  when?: string;
  location?: string;
  status?: string;
  body?: string;
  url?: string;
}

export interface DigestSection {
  kind: 'announcements' | 'events' | 'meetings' | 'note';
  heading: string;
  items: DigestItem[];
}

/** `/api/subscriptions/digests`. */
export interface DigestIssue {
  id: number;
  slug: string;
  topic: string;
  subject: string;
  subtitle: string;
  window_start: string;
  window_end: string;
  sections: DigestSection[];
  status: 'draft' | 'scheduled' | 'sent';
  sent_at: string | null;
  recipient_count: number;
  created_by: string;
  sent_by: string;
  created_at: string;
}

export interface Webhook {
  id: number;
  name: string;
  target_url: string;
  has_secret: boolean;
  secret_preview: string;
  events: string[];
  enabled: boolean;
  created_by: string;
  created_at: string;
  updated_at: string;
}

/** A new webhook: the only answer that holds the signing secret. */
export interface CreatedWebhook extends Webhook {
  signing_secret: string;
}

export interface WebhookDelivery {
  id: number;
  webhook_id: number;
  /** Empty in the answer to a test delivery. */
  webhook_name: string;
  event_type: string;
  payload: Record<string, unknown>;
  status_code: number | null;
  response_body: string;
  success: boolean;
  /** Empty when nothing went wrong. */
  error_message: string;
  delivered_at: string;
}

export interface WebhookEvent {
  key: string;
  label: string;
}

/** `/api/integrations/webhooks`. Under managed hosting the lists are empty and only counted. */
export interface WebhookOverview {
  managed?: true;
  webhook_count?: number;
  events: WebhookEvent[];
  webhooks: Webhook[];
  recent_deliveries: WebhookDelivery[];
}

export interface OutboxMessage {
  id: number;
  kind: 'email' | 'sms' | 'webhook';
  subject: string;
  recipient: string;
  status: 'pending' | 'failed';
  attempts: number;
  last_error: string;
  created_at: string;
  /** Null once no further attempt will be made. */
  next_attempt_at: string | null;
  can_retry: boolean;
}

/** `/api/integrations/outbox`. */
export interface Outbox {
  waiting: number;
  failed: number;
  messages: OutboxMessage[];
}
