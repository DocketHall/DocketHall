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

import { api } from './api.js';
import { useApi } from './useApi.js';
import type { MailStatusOut } from './apiTypes/index.js';

const ADDRESS = '/api/notifications/mail-status';

/** Whether the site can send email, or null when it could not be asked. */
export async function mailIsSetUp(): Promise<boolean | null> {
  try {
    return (await api<MailStatusOut>(ADDRESS)).configured ?? null;
  } catch {
    return null;
  }
}

/** The message after a change that emails one person: what was done, and whether they were emailed, as the server says. */
export function withTold(done: string, answer: { told?: string } | null): string {
  return answer?.told ? `${done}. ${answer.told}` : done;
}

/** True once the server says that it has no address to start emailed links with. Asks only when `ask` is true. */
export function useSiteAddressMissing(ask: boolean): boolean {
  return useApi<MailStatusOut>(ask ? ADDRESS : null).data?.has_site_address === false;
}

/** True once the server says that no email can be sent. */
export function useMailOff(): boolean {
  return useApi<MailStatusOut>(ADDRESS).data?.configured === false;
}
