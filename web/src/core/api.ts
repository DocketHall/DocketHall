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

// The common way in for screens and their test stand-ins. Each part lives in its own file.
export { ROLE_LABELS, hasPermission, isAdministrator } from './roles.js';
export {
  INSPECTOR_DRAFTS_KEY_PREFIX, PERMIT_PREFILL_STORAGE_KEY, clearClientSessionCaches,
} from './session.js';
export { signOut } from './signedIn.js';
export {
  ApiError, NotConfirmed, api, apiFetch, formatApiError, holdSignInRedirect, missingError, setAfterWrite, setQuestionHandler, setReauthHandler,
} from './http.js';
export {
  meansFinalized, formatDate, formatDateOnly, formatLocalDate, formatSize, formatTime, readableDates,
  toTimeInputValue,
} from './format.js';
export { formatMoney } from './money.js';
export { downloadBackupArchive, downloadOffsiteSnapshot } from './downloads.js';
export { todayIso } from './cityTime.js';
