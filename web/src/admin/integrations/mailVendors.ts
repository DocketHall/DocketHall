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

import type { MailVendor } from './types.js';

export const MAIL_API_URLS: Record<MailVendor, string> = {
  lob: 'https://api.lob.com/v1/letters',
  postgrid: 'https://api.postgrid.com/print-mail/v1/letters',
  custom_webhook: '',
};

/** The server compares the same parts of the address before it reuses a saved key. */
export function mailDestination(vendor: MailVendor, url: string) {
  try {
    const u = new URL(url.trim() || MAIL_API_URLS[vendor]);
    return `${vendor} ${u.origin}`;
  } catch {
    return `${vendor} ${url.trim()}`;
  }
}
