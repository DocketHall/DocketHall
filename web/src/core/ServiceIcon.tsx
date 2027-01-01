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
import type { ComponentPropsWithoutRef } from 'react';
import { ICONS, SECTION_ICONS } from './siteParts.js';

interface IconStyle {
  color: string;
  bg: string;
  border: string;
}

const SERVICE_STYLES: Record<string, IconStyle> = {
  pay: { color: 'var(--cd-emerald-700)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)' },
  alerts: { color: 'var(--cd-indigo-600)', bg: 'var(--cd-indigo-50)', border: 'var(--cd-indigo-200)' },
  settings: { color: 'var(--cd-slate-600)', bg: 'var(--cd-slate-100)', border: 'var(--cd-slate-300)' },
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
  help: { color: 'var(--cd-slate-600)', bg: 'var(--cd-slate-100)', border: 'var(--cd-slate-300)' },
};

const SECTION_TO_ICON: Record<string, string> = {
  'preferences-general': 'settings',
  'pdf-accessibility': 'pdf_a11y',
  'sla-rules': 'sla',
  'resident-addresses': 'users',
  'preferences-backup': 'backup',
  'license-fees': 'pay',
  'automatic-late-fees': 'pay',
  'my-account': 'account',
  home: 'workspace',
  ...SECTION_ICONS,
};

function renderGlyph(id: string, size: number) {
  const props: ComponentPropsWithoutRef<'svg'> = {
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
    case 'settings':
      return (
        <svg {...props}>
          <path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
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
    case 'help':
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="10" />
          <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
          <path d="M12 17h.01" />
        </svg>
      );
    default:
      return ICONS[id] ? <svg {...props}>{ICONS[id].glyph}</svg> : null;
  }
}

export default function ServiceIcon({ id, size = 20, badge = false, inheritColor = false }: { id: string; size?: number; badge?: boolean; inheritColor?: boolean }) {
  const resolvedId = SECTION_TO_ICON[id] || id;
  const theme = SERVICE_STYLES[resolvedId] || ICONS[resolvedId];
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
