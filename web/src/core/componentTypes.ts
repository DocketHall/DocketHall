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
import type { Page } from './shell/resolveRoute.js';
import type { SavedAddress } from './savedAddresses.js';
import type { AccountData, UnpaidItem } from './myAccount/types.js';
import type { MePayload, StaffBill, UserPayload } from './types.js';

export type Setter<T> = Dispatch<SetStateAction<T>>;

/** Moves to a workspace section, such as `#permits-review`. */
export type Navigate = (hash: string) => void;

/** A row of `/api/payments/bills`, as the ledger screens pass it around. */
export type BillRecord = StaffBill;

export type { Ledger } from './billing/constants.js';
export type { AccountBill, AccountData, AddressChecks, UnpaidItem } from './myAccount/types.js';

/** The person on My Account: the summary's `user`. */
export interface AccountUser extends Omit<UserPayload, 'id' | 'email' | 'first_name' | 'last_name'> {
  id?: number;
  first_name?: string | null;
  last_name?: string | null;
  email?: string | null;
  email_verified?: boolean;
  /** A verification link that still works was emailed to this address. */
  verification_sent?: boolean;
  addresses?: SavedAddress[];
}

/** A list a module supplies itself (`module_lists`; AccountItem in api/app/module_parts.py). "" where it has nothing to say. */
export interface ModuleList {
  id: string;
  label: string;
  items: { title: string; detail: string; status: string; href: string }[];
}

export interface AccountCardProps {
  user: AccountUser;
  // Each module's card reads its own kind of row.
  items: never[];
}

/** What a module adds to My Account, from its account file, as listed in myAccount/accountParts. */
export interface AccountPart {
  moduleId: string;
  order: number;
  feature?: string;
  needs?: string;
  unpaid?: (data: AccountData) => UnpaidItem[];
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
export type SessionUser = MePayload;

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

export type OpenSubmenus = Record<string, boolean>;

export type NavView = 'staff' | 'member';

/** A pending item from `/api/notifications/pending`. */
export interface ActionItem {
  key: string;
  title: string;
  detail: string;
  badge: string;
  category: string;
  severity: string;
  route: string;
  /** ISO time, or "" */
  created_at: string;
}

/** A guide from `/api/docs` or `/api/docs/public` (api/app/docs.py). The public one leaves out the editor's fields. */
export interface HelpGuide {
  slug: string;
  title: string;
  category: string;
  audience: string;
  sort_order: number;
  body: string;
  is_published: boolean;
  routes: string[];
  updated_at: string | null;
  source?: 'builtin' | 'customized' | 'city';
  builtin_changed?: boolean;
  updated_by?: string;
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

/** The refusal of an import that changes existing bills, with the code that agrees to exactly these changes. */
export interface ImportChangesWaiting {
  confirm: string;
  changes: { row: number; reference_number: string; changes: { field: string; before: string; after: string }[] }[];
}

export interface BillTools {
  importChanges: ImportChangesWaiting | null;
  confirmImport: () => void;
  cancelImport: () => void;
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
  album_id: number;
  title: string;
  alt_text: string;
  /** "" when the list does not name albums */
  album_title: string;
  caption: string;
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
  component?: Page['component'] | null;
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

/** `/api/backup/status`. Partial because the banner can be told of a failure before it has any answer. */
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

/** first_name, last_name, email and phone. */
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
  /** Emailed to everyone with the module's permission while nobody is chosen. */
  everyone?: boolean;
}

export interface NotificationUser {
  id: number;
  username: string;
  role: string;
  /** "" when the account has none */
  email: string;
  title: string;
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

/** A hit of `/api/public/search` (SearchOut in api/app/search_models.py). `id`, `href` and `slug` are only on some kinds. */
export interface SearchResult {
  id?: number | null;
  module_id: string;
  module_label: string;
  title: string | null;
  subtitle: string | null;
  href?: string | null;
  slug?: string | null;
  tab: string;
}
