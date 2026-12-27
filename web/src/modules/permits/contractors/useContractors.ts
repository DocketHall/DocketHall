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
import { amountError } from '../../../core/amountFields.js';
import { validationError } from '../../../core/http.js';
import { useRegister } from '../useRegister.js';
import { EMPTY_FORM } from './constants.js';
import type { Contractor, PermitDetail } from '../detailTypes.js';

/** A permit filed with this contractor. */
export type ContractorPermit = Pick<PermitDetail, 'id' | 'permit_number' | 'property_address' | 'permit_type_name' | 'status' | 'created_at'>;
export type Contractors = ReturnType<typeof useContractors>;

/** "required" lets spaces through, so say what is wrong here. */
function check(form: typeof EMPTY_FORM) {
  const missing = [
    ...(form.license_number.trim() ? [] : [{ loc: ['body', 'license_number'], msg: 'Enter the license number' }]),
    ...(form.business_name.trim() ? [] : [{ loc: ['body', 'business_name'], msg: 'Enter the business name' }]),
  ];
  return missing.length ? validationError(missing) : amountError({ bond_amount: form.bond_amount });
}

export function useContractors(initialTab?: string) {
  const register = useRegister<Contractor, typeof EMPTY_FORM>({
    url: '/api/permits/contractors', page: 'contractors', entry: 'contractor', emptyForm: EMPTY_FORM, initialTab, check,
    added: 'Contractor license added', updated: 'Contractor license updated',
  });
  const { items, editId } = register;
  const [docCategory, setDocCategory] = useState('Certificate of Insurance');
  const [openPermitsId, setOpenPermitsId] = useState<number | null>(null);
  const [permitsByCid, setPermitsByCid] = useState<Record<number, ContractorPermit[]>>({});

  return {
    ...register, docCategory, setDocCategory, openPermitsId, setOpenPermitsId, permitsByCid, setPermitsByCid,
    editingContractor: items.find((i) => i.id === editId),
    compliantCount: items.filter((i) => i.compliant).length,
    nonCompliantCount: items.filter((i) => !i.compliant).length,
    expiringCount: items.filter((i) => i.expiring_soon).length,
  };
}
