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
  agendas: { color: '#2563eb', bg: '#eff6ff', border: '#bfdbfe' },
  permits: { color: '#059669', bg: '#ecfdf5', border: '#a7f3d0' },
  licensing: { color: '#0f766e', bg: '#f0fdfa', border: '#99f6e4' },
  codification: { color: '#7c3aed', bg: '#f5f3ff', border: '#ddd6fe' },
  records: { color: '#d97706', bg: '#fffbeb', border: '#fde68a' },
  complaints: { color: '#dc2626', bg: '#fef2f2', border: '#fecaca' },
  calendar: { color: '#0284c7', bg: '#f0f9ff', border: '#bae6fd' },
  communications: { color: '#0d9488', bg: '#f0fdfa', border: '#99f6e4' },
  notices: { color: '#0d9488', bg: '#f0fdfa', border: '#99f6e4' },
  blog: { color: '#c2410c', bg: '#fff7ed', border: '#fed7aa' },
  gallery: { color: '#9333ea', bg: '#faf5ff', border: '#e9d5ff' },
  directory: { color: '#0891b2', bg: '#ecfeff', border: '#a5f3fc' },
  forms: { color: '#db2777', bg: '#fdf2f8', border: '#fbcfe8' },
  pages: { color: '#6366f1', bg: '#eef2ff', border: '#c7d2fe' },
  pay: { color: '#047857', bg: '#ecfdf5', border: '#a7f3d0' },
  utilities: { color: '#0284c7', bg: '#f0f9ff', border: '#bae6fd' },
  citations: { color: '#b45309', bg: '#fffbeb', border: '#fde68a' },
  alerts: { color: '#4f46e5', bg: '#eef2ff', border: '#c7d2fe' },
  ai_assistant: { color: '#7c3aed', bg: '#f5f3ff', border: '#ddd6fe' },
  assistant: { color: '#7c3aed', bg: '#f5f3ff', border: '#ddd6fe' },
  work_orders_plus: { color: '#0369a1', bg: '#f0f9ff', border: '#bae6fd' },
  assets: { color: '#0f766e', bg: '#f0fdfa', border: '#99f6e4' },
};

function renderGlyph(id, size) {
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
    default:
      return null;
  }
}

export default function ServiceIcon({ id, size = 20, badge = false }) {
  const theme = SERVICE_STYLES[id];
  if (!theme) return null;
  const glyph = renderGlyph(id, size);
  if (!badge) {
    return (
      <span style={{ display: 'inline-flex', alignItems: 'center', color: theme.color, flexShrink: 0 }}>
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
