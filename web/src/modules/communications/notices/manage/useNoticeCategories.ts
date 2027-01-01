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

import { useFeature } from '../../../../core/features.js';
import { NOTICE_CATEGORIES } from './constants.js';

/** The kinds of post that this city uses. */
export function useNoticeCategories() {
  const bidsOn = useFeature('communications', 'bids');
  const jobsOn = useFeature('communications', 'jobs');
  return NOTICE_CATEGORIES.filter((c) => (c.value !== 'bid' || bidsOn) && (c.value !== 'job' || jobsOn));
}
