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

const SERVICE_STYLES = {
  agendas: { color: 'var(--cd-blue-600)', bg: 'var(--cd-blue-50)', border: 'var(--cd-blue-200)' },
  permits: { color: 'var(--cd-emerald-600)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)' },
  licensing: { color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)' },
  codification: { color: 'var(--cd-violet-600)', bg: 'var(--cd-violet-50)', border: 'var(--cd-violet-200)' },
  records: { color: 'var(--cd-amber-700)', bg: 'var(--cd-amber-50)', border: 'var(--cd-amber-200)' },
  complaints: { color: 'var(--cd-red-600)', bg: 'var(--cd-red-50)', border: 'var(--cd-red-200)' },
  calendar: { color: 'var(--cd-sky-600)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)' },
  reserve: { color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)' },
  communications: { color: 'var(--cd-teal-600)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)' },
  notices: { color: 'var(--cd-teal-600)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)' },
  blog: { color: 'var(--cd-orange-700)', bg: 'var(--cd-orange-50)', border: 'var(--cd-orange-200)' },
  gallery: { color: 'var(--cd-purple-600)', bg: 'var(--cd-purple-50)', border: 'var(--cd-purple-200)' },
  directory: { color: 'var(--cd-cyan-600)', bg: 'var(--cd-cyan-50)', border: 'var(--cd-cyan-200)' },
  forms: { color: 'var(--cd-pink-600)', bg: 'var(--cd-pink-50)', border: 'var(--cd-pink-200)' },
  pages: { color: 'var(--cd-indigo-500)', bg: 'var(--cd-indigo-50)', border: 'var(--cd-indigo-200)' },
  pay: { color: 'var(--cd-emerald-700)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)' },
  utilities: { color: 'var(--cd-sky-600)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)' },
  citations: { color: 'var(--cd-amber-700)', bg: 'var(--cd-amber-50)', border: 'var(--cd-amber-200)' },
  alerts: { color: 'var(--cd-indigo-600)', bg: 'var(--cd-indigo-50)', border: 'var(--cd-indigo-200)' },
  ai_assistant: { color: 'var(--cd-violet-600)', bg: 'var(--cd-violet-50)', border: 'var(--cd-violet-200)' },
  assistant: { color: 'var(--cd-violet-600)', bg: 'var(--cd-violet-50)', border: 'var(--cd-violet-200)' },
  work_orders_plus: { color: 'var(--cd-sky-700)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)' },
  assets: { color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)' },
  settings: { color: 'var(--cd-slate-600)', bg: 'var(--cd-slate-100)', border: 'var(--cd-slate-300)' },
  contractors: { color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)' },
  compliance: { color: 'var(--cd-emerald-700)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)' },
  renewals: { color: 'var(--cd-sky-700)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)' },
  inspector: { color: 'var(--cd-emerald-600)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)' },
  properties: { color: 'var(--cd-teal-600)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)' },
  reports: { color: 'var(--cd-blue-600)', bg: 'var(--cd-blue-50)', border: 'var(--cd-blue-200)' },
  council: { color: 'var(--cd-blue-600)', bg: 'var(--cd-blue-50)', border: 'var(--cd-blue-200)' },
  users: { color: 'var(--cd-indigo-600)', bg: 'var(--cd-indigo-50)', border: 'var(--cd-indigo-200)' },
  account: { color: 'var(--cd-indigo-600)', bg: 'var(--cd-indigo-50)', border: 'var(--cd-indigo-200)' },
  workspace: { color: 'var(--cd-blue-700)', bg: 'var(--cd-blue-50)', border: 'var(--cd-blue-200)' },
  modules: { color: 'var(--cd-indigo-500)', bg: 'var(--cd-indigo-50)', border: 'var(--cd-indigo-200)' },
  integrations: { color: 'var(--cd-sky-600)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)' },
  audit: { color: 'var(--cd-slate-600)', bg: 'var(--cd-slate-100)', border: 'var(--cd-slate-300)' },
  sla: { color: 'var(--cd-amber-700)', bg: 'var(--cd-amber-50)', border: 'var(--cd-amber-200)' },
  pdf_a11y: { color: 'var(--cd-emerald-600)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)' },
  backup: { color: 'var(--cd-slate-700)', bg: 'var(--cd-slate-100)', border: 'var(--cd-slate-300)' },
};

const SECTION_TO_ICON = {
  'preferences-agenda': 'settings',
  'preferences-calendar': 'settings',
  'preferences-permits': 'settings',
  'preferences-complaints': 'settings',
  'preferences-general': 'settings',
  'finalized-agendas': 'agendas',
  council: 'council',
  'complaints-manage': 'complaints',
  'complaints-file': 'complaints',
  'my-complaints': 'complaints',
  'complaints-log': 'complaints',
  'complaints-manage/work_orders': 'work_orders_plus',
  'complaints-manage/assets': 'assets',
  'calendar-manage': 'calendar',
  'blog-manage': 'blog',
  'notices-manage': 'notices',
  'directory-manage': 'directory',
  'directory-manage/boards': 'council',
  'directory-manage/faqs': 'audit',
  'pages-manage': 'pages',
  'forms-manage': 'forms',
  'permits-review': 'permits',
  'permits-apply': 'permits',
  'my-permits': 'permits',
  'field-inspector': 'inspector',
  properties: 'properties',
  'permits-reports': 'reports',
  'compliance-programs': 'compliance',
  renewals: 'renewals',
  contractors: 'contractors',
  'sla-rules': 'sla',
  'pdf-accessibility': 'pdf_a11y',
  'preferences-backup': 'backup',
  'license-fees': 'pay',
  'utilities-manage': 'utilities',
  'utilities-manage/accounts': 'users',
  'utilities-manage/batch': 'utilities',
  'utilities-manage/delinquency': 'sla',
  'utilities-manage/rates': 'settings',
  'utilities-manage/ledger': 'reports',
  'citations-manage': 'citations',
  'citations-manage/create': 'forms',
  'citations-manage/contests': 'council',
  'citations-manage/tools': 'sla',
  'citations-manage/reconciliation': 'reports',
  agendas: 'agendas',
  'agendas/queue': 'audit',
  'records-repo': 'records',
  'records-repo/foia': 'audit',
  'codification-admin': 'codification',
  'gallery-manage': 'gallery',
  'my-account': 'account',
  home: 'workspace',
};

function renderGlyph(id, size) {
  /** @type {import('react').ComponentPropsWithoutRef<'svg'>} */
  const props = {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 2,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': 'true',
  };

  switch (id) {
    case 'agendas':
      // Calendar with date lines
      return (
        <svg {...props}>
          <rect x="3" y="4" width="18" height="18" rx="2" />
          <path d="M16 2v4M8 2v4M3 10h18M8 14h8M8 18h5" />
        </svg>
      );
    case 'permits':
      // Clipboard with checkmark
      return (
        <svg {...props}>
          <rect x="8" y="2" width="8" height="4" rx="1" />
          <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
          <path d="m9 14 2 2 4-4" />
        </svg>
      );
    case 'codification':
      // Open municipal code book
      return (
        <svg {...props}>
          <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" />
          <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" />
        </svg>
      );
    case 'records':
      // File cabinet / archive box
      return (
        <svg {...props}>
          <rect x="2" y="4" width="20" height="5" rx="1" />
          <path d="M4 9v9a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9" />
          <path d="M10 13h4" />
        </svg>
      );
    case 'complaints':
      // Shield with alert exclamation
      return (
        <svg {...props}>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          <path d="M12 8v4M12 16h.01" />
        </svg>
      );
    case 'calendar':
      // Calendar with clock/booking dot
      return (
        <svg {...props}>
          <rect x="3" y="4" width="18" height="18" rx="2" />
          <path d="M16 2v4M8 2v4M3 10h18" />
          <circle cx="12" cy="15" r="2" />
        </svg>
      );
    case 'reserve':
      // Ticket
      return (
        <svg {...props}>
          <path d="M3 7h18v3a2 2 0 0 0 0 4v3H3v-3a2 2 0 0 0 0-4z" />
          <path d="M15 7v10" strokeDasharray="2 2" />
        </svg>
      );
    case 'alerts':
      // Notification bell
      return (
        <svg {...props}>
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
          <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
      );
    case 'pay':
      // Credit card / utility payment
      return (
        <svg {...props}>
          <rect x="2" y="5" width="20" height="14" rx="2" />
          <path d="M2 10h20M6 15h4" />
        </svg>
      );
    case 'notices':
      // Megaphone / public announcement
      return (
        <svg {...props}>
          <path d="m3 11 18-5v12L3 14v-3z" />
          <path d="M11.6 16.8a3 3 0 1 1-5.8-1.6" />
        </svg>
      );
    case 'blog':
      // Article & pen nib
      return (
        <svg {...props}>
          <path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2Zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2" />
          <path d="M10 6h8M10 10h8M10 14h4" />
        </svg>
      );
    case 'gallery':
      // Framed landscape photo
      return (
        <svg {...props}>
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <circle cx="9" cy="9" r="2" />
          <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
        </svg>
      );
    case 'directory':
      // Users / directory & FAQ
      return (
        <svg {...props}>
          <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
          <path d="M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
      );
    case 'forms':
      // Clipboard with list / poll
      return (
        <svg {...props}>
          <rect x="8" y="2" width="8" height="4" rx="1" />
          <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
          <path d="M9 12h6M9 16h4" />
        </svg>
      );
    case 'pages':
      // Layout / city info pages
      return (
        <svg {...props}>
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <path d="M3 9h18M9 21V9" />
        </svg>
      );
    case 'utilities':
      return (
        <svg {...props}>
          <path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z" />
        </svg>
      );
    case 'citations':
      return (
        <svg {...props}>
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <path d="M14 2v6h6M9 15l2 2 4-4" />
        </svg>
      );
    case 'licensing':
      return (
        <svg {...props}>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      );
    case 'communications':
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="10" />
          <path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
        </svg>
      );
    case 'ai_assistant':
    case 'assistant':
      // AI sparkles
      return (
        <svg {...props}>
          <path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3L12 3Z" />
          <path d="M5 3v4M3 5h4M19 17v4M17 19h4" />
        </svg>
      );
    case 'work_orders_plus':
      // Plus-square for direct Work Orders & Assets action
      return (
        <svg {...props}>
          <rect x="3" y="3" width="18" height="18" rx="3" />
          <path d="M12 8v8M8 12h8" />
        </svg>
      );
    case 'assets':
      // Wrench / infrastructure asset icon
      return (
        <svg {...props}>
          <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
        </svg>
      );
    case 'settings':
      return (
        <svg {...props}>
          <path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
        </svg>
      );
    case 'contractors':
      return (
        <svg {...props}>
          <rect x="2" y="7" width="20" height="14" rx="2" />
          <path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2" />
        </svg>
      );
    case 'compliance':
      return (
        <svg {...props}>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      );
    case 'renewals':
      return (
        <svg {...props}>
          <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
          <path d="M21 3v5h-5" />
        </svg>
      );
    case 'inspector':
      return (
        <svg {...props}>
          <path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z" />
          <circle cx="12" cy="10" r="3" />
        </svg>
      );
    case 'properties':
      return (
        <svg {...props}>
          <path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />
          <polyline points="9 22 9 12 15 12 15 22" />
        </svg>
      );
    case 'reports':
      return (
        <svg {...props}>
          <path d="M3 3v18h18" />
          <path d="M18 17V9M13 17V5M8 17v-3" />
        </svg>
      );
    case 'council':
      return (
        <svg {...props}>
          <path d="M12 20h9M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" />
        </svg>
      );
    case 'users':
      return (
        <svg {...props}>
          <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
      );
    case 'modules':
      return (
        <svg {...props}>
          <rect x="3" y="3" width="7" height="7" rx="1" />
          <rect x="14" y="3" width="7" height="7" rx="1" />
          <rect x="14" y="14" width="7" height="7" rx="1" />
          <rect x="3" y="14" width="7" height="7" rx="1" />
        </svg>
      );
    case 'integrations':
      return (
        <svg {...props}>
          <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
          <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
        </svg>
      );
    case 'audit':
      return (
        <svg {...props}>
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" />
          <path d="M14 2v6h6M8 13h8M8 17h5" />
        </svg>
      );
    case 'sla':
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="10" />
          <polyline points="12 6 12 12 16 14" />
        </svg>
      );
    case 'pdf_a11y':
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="10" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      );
    case 'backup':
      return (
        <svg {...props}>
          <ellipse cx="12" cy="5" rx="9" ry="3" />
          <path d="M3 5v14a9 3 0 0 0 18 0V5" />
          <path d="M3 12a9 3 0 0 0 18 0" />
        </svg>
      );
    case 'account':
      // User circle profile icon
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="10" />
          <circle cx="12" cy="10" r="3" />
          <path d="M7 20.662V19a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v1.662" />
        </svg>
      );
    case 'workspace':
      // Layout dashboard grid for Staff App / Workspace
      return (
        <svg {...props}>
          <rect x="3" y="3" width="7" height="9" rx="1" />
          <rect x="14" y="3" width="7" height="5" rx="1" />
          <rect x="14" y="12" width="7" height="9" rx="1" />
          <rect x="3" y="16" width="7" height="5" rx="1" />
        </svg>
      );
    default:
      return null;
  }
}

export default function ServiceIcon({ id, size = 20, badge = false, inheritColor = false }) {
  const resolvedId = SECTION_TO_ICON[id] || id;
  const theme = SERVICE_STYLES[resolvedId];
  if (!theme) return null;
  const glyph = renderGlyph(resolvedId, size);
  if (!badge) {
    return (
      <span style={{ display: 'inline-flex', alignItems: 'center', color: inheritColor ? 'currentColor' : theme.color, flexShrink: 0 }}>
        {glyph}
      </span>
    );
  }
  const box = size + 16;
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        width: box,
        height: box,
        borderRadius: 10,
        background: theme.bg,
        border: `1px solid ${theme.border}`,
        color: theme.color,
        flexShrink: 0,
      }}
    >
      {glyph}
    </span>
  );
}
