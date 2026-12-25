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
import { publicRequest } from './publicRequest.js';

/** Send one anonymous count. Feedback that cannot be sent is not the reader's problem. */
export function sendHelpFeedback(kind: string, subject: string) {
  return publicRequest('/api/docs/feedback', {
    method: 'POST', credentials: 'same-origin', json: { kind, subject: subject.slice(0, 80) },
  }).catch(() => {});
}

/** Count a search that found nothing, once the reader has stopped typing. */
export function useRecordMiss(query: string, found: number) {
  useEffect(() => {
    const words = query.trim();
    if (words.length < 3 || found > 0) return undefined;
    const timer = setTimeout(() => sendHelpFeedback('no_results', words), 1500);
    return () => clearTimeout(timer);
  }, [query, found]);
}
