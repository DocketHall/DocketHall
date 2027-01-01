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

import React, { lazy } from 'react';
import type { SitePart } from '../../core/siteParts.js';
import type { Features } from '../../core/features.js';

const PublicAiAssistant = lazy(() => import('./PublicAiAssistant.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    ai_assistant: {
      color: 'var(--cd-violet-600)', bg: 'var(--cd-violet-50)', border: 'var(--cd-violet-200)',
      glyph: (
        <>
          <path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3L12 3Z" />
          <path d="M5 3v4M3 5h4M19 17v4M17 19h4" />
        </>
      ),
    },
    assistant: {
      color: 'var(--cd-violet-600)', bg: 'var(--cd-violet-50)', border: 'var(--cd-violet-200)',
      glyph: (
        <>
          <path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3L12 3Z" />
          <path d="M5 3v4M3 5h4M19 17v4M17 19h4" />
        </>
      ),
    },
  },
  tabs: [
    {
      id: 'assistant',
      order: 220,
      label: 'Ask City Hall',
      description: 'Ask questions about city rules, permits, upcoming meetings, notices, and services.',
      actionLabel: 'Ask City Hall →',
      category: 'pay_report',
      opensAlways: true,
      on: (enabled: string[], features: Features) => enabled.includes('ai_assistant') && Boolean(features?.ai_assistant?.public_front_page),
      Page: PublicAiAssistant,
      props: () => ({ activeTab: 'assistant', embedded: true }),
    },
  ],
  footer: [
    { column: 'City Hall', order: 45, label: 'Ask City Hall', tab: 'assistant' },
  ],
  floating: [{ order: 10, tab: 'assistant', Tool: PublicAiAssistant }],
} satisfies SitePart;
