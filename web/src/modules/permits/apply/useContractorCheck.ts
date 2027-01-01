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

import { useState } from 'react';
import { useApi } from '../../../core/useApi.js';
import type { Application } from './application.js';
import type { ContractorCheckOut } from '../../../core/apiTypes/index.js';

/** The standing of the contractor on the form. A failure is not told: the city checks it again before the permit is issued. */
export function useContractorCheck({ performed_by, contractor_id, contractor_license }: Application, contractorsOn: boolean) {
  // A typed license is looked up once its box is left.
  const [left, setLeft] = useState('');
  const license = contractor_license.trim();
  let query = contractor_id ? `contractor_id=${encodeURIComponent(contractor_id)}` : '';
  if (license && license === left) query = `license=${encodeURIComponent(license)}`;
  const wanted = contractorsOn && performed_by === 'contractor' && query;
  const { data } = useApi<ContractorCheckOut>(wanted ? `/api/permits/contractors/check?${query}` : null);
  return { contractorCheck: data ?? null, checkLicense: (typed: string) => setLeft(typed.trim()) };
}
