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
import { useEditAddress } from '../../../core/useEditAddress.js';
import type { PermitType, PermitUse, ShowToast } from '../detailTypes.js';

/** Opens or closes every category at once. `v` changes with each press. */
export interface ExpandSignal {
  open: boolean;
  v: number;
}

export interface PermitCategoryProps {
  permitType: PermitType;
  uses: PermitUse[];
  showToast: ShowToast;
  expandSignal?: ExpandSignal | null;
}

/** What is open in one category: the category itself, its settings, and one of its items. Each form keeps its own values. */
export function usePermitCategory({ permitType, uses, expandSignal }: PermitCategoryProps) {
  const [expanded, setExpanded] = useState(false);
  const [editingCategory, setEditingCategory] = useState(false);
  const [editingUseId, setEditingUseId] = useState<number | null>(null);
  const [signal, setSignal] = useState(expandSignal?.v);
  if (expandSignal && expandSignal.v !== signal) {
    setSignal(expandSignal.v);
    setExpanded(expandSignal.open);
  }
  const editCategory = () => { setExpanded(true); setEditingCategory(true); };
  const closeCategory = () => setEditingCategory(false);
  const editUse = (use: PermitUse) => { setExpanded(true); setEditingUseId(use.id); };
  const closeUse = () => setEditingUseId(null);
  useEditAddress('category', { rows: [permitType], editingId: editingCategory ? permitType.id : null, open: editCategory, close: closeCategory });
  useEditAddress('item', { rows: uses, editingId: editingUseId, open: editUse, close: closeUse });
  return { expanded, toggle: () => setExpanded((open) => !open), editingCategory, editCategory, closeCategory, editingUseId, editUse, closeUse };
}
