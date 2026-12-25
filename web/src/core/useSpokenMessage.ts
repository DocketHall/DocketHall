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

import { useEffect } from 'react';
import { announce } from './announce.js';

/**
 * Speaks a form's success message (WCAG 4.1.3). A role="status" element that appears already filled is often
 * skipped, so the visible message has no role. Each new message object is spoken, also with the same words.
 * Errors are left to their own alert.
 */
export function useSpokenMessage(message: string | { text: string; isError: boolean }) {
  useEffect(() => {
    const text = typeof message === 'string' ? message : !message.isError && message.text;
    if (text) announce(text);
  }, [message]);
}
