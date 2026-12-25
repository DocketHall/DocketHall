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

/**
 * Shapes that several of core's components share. The data the API sends that more than one feature reads is in
 * types.ts.
 */

import type { ComponentType, Dispatch, FormEvent, Ref, SetStateAction } from 'react';
import type { SavedAddress } from './savedAddresses.js';
import type { BillPayload, UserPayload } from './types.js';

export type Setter<T> = Dispatch<SetStateAction<T>>;

/** Moves to a workspace section, such as `#permits-review`. */
export type Navigate = (hash: string) => void;

/** A row of `/api/payments/bills`. The type can be one this file does not name, so it is read as text. */
export interface BillRecord extends Omit<BillPayload, 'bill_type' | 'due_date' | 'amount_paid'> {
  bill_type: string;
  amount_paid?: string | null;
  due_date?: string | null;
  account_number?: string | null;
  gl_account_code?: string | null;
  payer_email?: string | null;
  service_address?: string | null;
  description?: string | null;
  late_fee_applied?: boolean;
  dispute_status?: string | null;
}

/** One entry of LEDGERS in billing/constants. */
export interface Ledger {
  types: string[];
  noun: string;
  create: string;
  description: string;
  lines: string;
}

/** What the server says about verifying addresses (`address_checks`). */
export interface AddressChecks {
  enabled?: boolean;
  must_live_there?: boolean;
}

/** The person on My Account: the summary's `user`. */
export interface AccountUser extends Omit<UserPayload, 'id' | 'email'> {
  id?: number;
  first_name?: string | null;
  last_name?: string | null;
  email?: string | null;
  email_verified?: boolean;
  addresses?: SavedAddress[];
}

/** A list a module supplies itself (`module_lists`). */
export interface ModuleList {
  id: string;
  label: string;
  items: { title: string; detail?: string | null; status?: string | null; href?: string | null }[];
}

/** `/api/my-account/summary`. Each module adds lists of its own, under names core does not know. */
export interface AccountData {
  [list: string]: unknown;
  user?: AccountUser;
  counts?: Record<string, number | undefined>;
  bills?: BillRecord[];
  subscriptions?: { topic: string; label?: string }[];
  form_submissions?: unknown[];
  module_lists?: ModuleList[];
  enabled_modules?: string[];
  unavailable?: string[];
  address_checks?: AddressChecks;
  stripe_enabled?: boolean;
  external_payment_url?: string | null;
}

/** Something a person still has to pay, with where to look at it. */
export interface UnpaidItem {
  key: string;
  label: string;
  detail?: string;
  fee_amount: string;
  reference_number?: string;
  service_address?: string;
  view: { label: string; href?: string; to?: string; tab?: string };
}

export interface AccountCardProps {
  user: AccountUser;
  // Each module's card reads its own kind of row.
  items: never[];
}

/** What a module adds to My Account, from its account file. */
export interface AccountPart {
  moduleId: string;
  tab?: { id: string; label: string; list: string; Card: ComponentType<AccountCardProps> };
  page?: { id: string; label: string; title: string; text: string; Page: ComponentType<{ userEmail: string }> };
  forms?: { list: string; Card: ComponentType<AccountCardProps> };
  links?: (data: AccountData) => { to: string; label: string }[];
  manages?: string;
  tiles?: (data: AccountData) => { label: string; value?: number; detail: string; to?: string; tab?: string }[];
  shortcut?: { href: string; label: string };
  matches?: string | string[];
}

/** A module that has pages of its own to follow things on. */
export type LinkedPart = AccountPart & Required<Pick<AccountPart, 'links' | 'manages'>>;

/** The signed-in person as the workspace shell reads them, from `/api/me`. */
export interface SessionUser extends UserPayload {
  is_default_password?: boolean;
  must_change_password?: boolean;
  can_manage_infra?: boolean;
}

export interface NavItem {
  section: string;
  label: string;
  icon?: string;
  badge?: string;
}

/** A module's entries in the workspace menu. */
export interface ModuleMenuData {
  id: string;
  name: string;
  items: NavItem[];
}

export type OpenSubmenus = Record<string, boolean | undefined>;

export type NavView = 'staff' | 'member';

/** A pending item from `/api/notifications/pending`. */
export interface ActionItem {
  key: string;
  title: string;
  detail?: string;
  badge?: string;
  category: string;
  severity?: string;
  route: string;
  created_at?: string;
}

/** A guide from `/api/docs`. */
export interface HelpGuide {
  slug: string;
  title: string;
  category?: string;
  audience: string;
  sort_order?: number;
  body: string;
  is_published?: boolean;
  source?: string;
  builtin_changed?: boolean;
}

/** Words the caught value of a failed request may carry. */
export type Failure = { message?: string; status?: number } | null | undefined;

export type Features = Record<string, Record<string, boolean>>;

// The billing screens. Each shape is what one of the billing hooks returns.

export interface BillForm {
  bill_type: string;
  reference_number: string;
  account_number: string;
  payer_name: string;
  payer_email: string;
  service_address: string;
  description: string;
  amount_due: string;
  due_date: string;
  notes: string;
  gl_account_code: string;
}

export interface ImportError {
  row: number;
  error: string;
  reference_number?: string | null;
  account_number?: string | null;
}

export interface BillTools {
  csvRef: Ref<HTMLInputElement>;
  sendImportEmails: boolean;
  setSendImportEmails: (send: boolean) => void;
  importing: boolean;
  importError?: unknown;
  handleImportCsv: (event: FormEvent<HTMLFormElement>) => void;
  importErrors?: ImportError[] | null;
  lateFeeType: string;
  setLateFeeType: (type: string) => void;
  lateFeeFlat: string;
  setLateFeeFlat: (fee: string) => void;
  lateFeeEmails: boolean;
  setLateFeeEmails: (send: boolean) => void;
  applyingLateFees: boolean;
  lateFeeError?: unknown;
  handleApplyLateFees: (event: FormEvent<HTMLFormElement>) => void;
}

export interface RefundState {
  refundReason: string;
  setRefundReason: (reason: string) => void;
  cancelDebt: boolean;
  setCancelDebt: (cancel: boolean) => void;
  isFullRefund: boolean;
}

export interface PaymentState extends RefundState {
  paymentBill: BillRecord | null;
  setPaymentBill: (bill: null) => void;
  paymentMode: string;
  payAmount: string;
  setPayAmount: (amount: string) => void;
  payMethod: string;
  setPayMethod: (method: string) => void;
  payRef: string;
  setPayRef: (reference: string) => void;
  recordingPayment: boolean;
  paymentError?: unknown;
  submitRecordPayment: (event: FormEvent<HTMLFormElement>) => void;
}

export interface LedgerState {
  bills: BillRecord[];
  loading: boolean;
  loadError: string;
  hasMore: boolean;
  loadingMore: boolean;
  statusFilter: string;
  q: string;
  loadBills: () => unknown;
  loadOlderBills: () => unknown;
}

export interface LedgerFilters {
  setQ: (q: string) => void;
  typeFilter: string;
  setTypeFilter: (type: string) => void;
  setStatusFilter: (status: string) => void;
}

export interface BillPages {
  pageItems: BillRecord[];
  page: number;
  totalPages: number;
  totalItems: number;
  pageSize: number;
  setPage: (page: number) => void;
  setPageSize: (size: number) => void;
}

export interface BillDraft {
  form: BillForm;
  setForm: Setter<BillForm>;
  lineItemsText: string;
  setLineItemsText: (text: string) => void;
  saving: boolean;
  createError?: unknown;
  handleCreate: (event: FormEvent<HTMLFormElement>) => void;
  payerFrom?: string;
  takeFocus: () => boolean;
}

export interface Reconciliation {
  recFrom: string;
  setRecFrom: (date: string) => void;
  recTo: string;
  setRecTo: (date: string) => void;
  recType: string;
  setRecType: (type: string) => void;
  recStatus: string;
  setRecStatus: (status: string) => void;
  recTotalRows: number;
  recParams: string | URLSearchParams;
  recLoading: boolean;
  recError: string;
  recSummary: { gl_account_code: string; count: number; billed: string; collected: string; outstanding: string }[];
  loadReconciliation: () => void;
}

// The rich text editor.

export interface GalleryPhoto {
  id: number;
  title?: string | null;
  alt_text?: string;
  album_title?: string | null;
  caption?: string;
  image_url: string;
}

export interface GalleryPicker {
  setPickerOpen: (open: boolean) => void;
  pickerLoading: boolean;
  galleryPhotos: GalleryPhoto[];
  galleryAlbums: { id: number; title: string }[];
  galleryQuery: string;
  setGalleryQuery: (query: string) => void;
  galleryUnavailable: boolean;
  quickAlbumId: string;
  setQuickAlbumId: (id: string) => void;
  setQuickUploadFile: (file: File | null) => void;
  quickAlt: string;
  setQuickAlt: (alt: string) => void;
  quickBusy: boolean;
  quickErr: string;
  handleQuickUpload: (event: FormEvent<HTMLFormElement>) => void;
}

/** Changes the text around the selection. */
export type ApplyEdit = (edit: (src: string, start: number, end: number) => { text: string; selStart: number; selEnd: number }) => void;

export interface TextEditing {
  wrapSelection: (before: string, after: string, placeholder: string) => void;
  prefixLine: (prefix: string, placeholder: string) => void;
  insertDivider: () => void;
}

/** What puts a button in the toolbar's one tab stop. */
export interface ToolProps {
  'data-tool': number;
  tabIndex: number;
  onFocus: () => void;
}

// The workspace shell.

export interface ActiveNavMeta {
  section?: string;
  groupLabel?: string;
  itemLabel?: string;
  recordId?: string | number | null;
}

export interface ResolvedPage {
  // The props are the page's own, handed to it as they came.
  component?: ComponentType<object> | null;
  props?: object;
}

export interface HeaderTool {
  id: string;
  Tool: ComponentType<{ onNavigate: Navigate; currentRoute: string }>;
}

export interface ShellBranding {
  hasLogo?: boolean;
  logoVer?: string | number;
  cityTitle?: string;
}

export interface BackupStatus {
  overdue?: boolean;
  last_backup_at?: string | null;
  days_since_backup?: number | null;
  reminder_days?: number;
}

// Other screens.

/** What the shell reads from a module's frontend entry. */
export interface FrontendModule {
  id: string;
  featurePages?: [RegExp, string][];
  HeaderTool?: HeaderTool['Tool'];
  ResidentTool?: { feature: string; Tool: ComponentType<{ activeTab: string }> };
}

/** first_name, last_name, email, phone and preferred_contact. */
export type Profile = Record<string, string>;

/** The help guide editor's fields. */
export interface GuideForm {
  slug: string;
  title: string;
  category: string;
  audience: string;
  sort_order: number | string;
  body: string;
  is_published: boolean;
}

export interface NotificationRule {
  user_ids: number[];
  extra_emails: string;
  email_enabled: boolean;
  gavel_enabled: boolean;
}

export interface NotificationEvent {
  key: string;
  label: string;
  description?: string;
}

export interface NotificationUser {
  id: number;
  username: string;
  email?: string | null;
}

/** A question of a custom form, as the form's builder saved it. */
export interface CustomQuestion {
  key: string;
  label: string;
  type?: string;
  section?: string | null;
  help_text?: string | null;
  required?: boolean;
  options?: string[];
  rows?: string[];
  not_before?: string;
}

/** The branding as the public header and footer read it. */
export interface ChromeBranding {
  city_title?: string | null;
  has_city_logo?: boolean;
  alert_enabled?: boolean;
  alert_message?: string | null;
  alert_level?: string | null;
  alert_title?: string | null;
  alert_link_url?: string | null;
  alert_link_label?: string | null;
  footer_text?: string | null;
  footer_important_numbers?: string | null;
  city_website_url?: string | null;
  city_website_label?: string | null;
  directory_url?: string | null;
  directory_label?: string | null;
}

export interface SearchResult {
  id?: number | string;
  module_id?: string;
  module_label?: string;
  title?: string;
  href?: string | null;
  slug?: string | null;
  tab?: string | null;
}
