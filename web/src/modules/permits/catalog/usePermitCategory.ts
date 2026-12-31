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

import { useEffect, useState } from 'react';
import { useEditAddress } from '../../../core/useEditAddress.js';
import { useSubmit } from '../../../core/useSubmit.js';
import { amountError } from '../../../core/amountFields.js';
import { api } from '../../../core/api.js';
import { changedFields } from '../../../core/formFields.js';
import { centsToAmount, readCents } from '../../../core/money.js';
import type { ChecklistDocument, PermitType, PermitUse, ShowToast } from '../detailTypes.js';

/** A permit item as its row is being edited, with money as typed. */
export interface ItemDraft {
  name: string;
  fee_amount: string;
  fee_note: string;
  fee_formula: string;
  upfront_fee: string;
  escrow: string;
  gl_account_code: string;
  requires_coi: boolean;
  requires_plans: boolean;
  requires_survey: boolean;
  gives_occupancy?: boolean;
  extra_documents: ChecklistDocument[];
}

export interface PermitCategoryProps {
  permitType: PermitType;
  uses: PermitUse[];
  onReload: () => Promise<unknown>;
  showToast: ShowToast;
  expandSignal?: { open: boolean; v: number } | null;
}

export type PermitCategory = ReturnType<typeof usePermitCategory>;

/** What a save of the category sends, as it is stored now. */
const categoryPayload = (type: PermitType) => ({
  name: type.name || '',
  description: type.description || '',
  kind: type.kind || 'construction',
  expiration_rule: type.expiration_rule || 'none',
  required_fields: Array.isArray(type.required_fields) ? type.required_fields : [],
  pricing_mode: type.pricing_mode || 'quote_required',
  base_fee_cents: type.base_fee_cents ?? null,
  state_surcharge_cents: type.state_surcharge_cents || 0,
  auto_issue_on_payment: Boolean(type.auto_issue_on_payment),
  requires_as_built: Boolean(type.requires_as_built),
  as_built_requirements_text: type.as_built_requirements_text || '',
  as_built_approver_role: type.as_built_approver_role || 'city_engineer',
  decision_days: type.decision_days ?? null,
  decision_days_extended: type.decision_days_extended ?? null,
});

/** A number of days as typed. The server explains what is not a whole number. */
const readDays = (typed: string) => {
  const text = typed.trim();
  if (!text) return null;
  return /^\d+$/.test(text) ? Number(text) : text;
};

export function usePermitCategory({ permitType, uses, onReload, showToast, expandSignal }: PermitCategoryProps) {
  const [itemError, setItemError] = useState<unknown>(null);
  const [categoryError, setCategoryError] = useState<unknown>(null);
  const [expanded, setExpanded] = useState(false);
  const [editingCat, setEditingCat] = useState(false);
  const [opened, setOpened] = useState(permitType);
  const [catName, setCatName] = useState(permitType.name || '');
  const [catDesc, setCatDesc] = useState(permitType.description || '');
  const [catKind, setCatKind] = useState<string>(permitType.kind || 'construction');
  const [catExp, setCatExp] = useState<string>(permitType.expiration_rule || 'none');
  const [catReqFields, setCatReqFields] = useState(Array.isArray(permitType.required_fields) ? permitType.required_fields : []);
  const [catPricingMode, setCatPricingMode] = useState<string>(permitType.pricing_mode || 'quote_required');
  const [catBaseFee, setCatBaseFee] = useState(
    permitType.base_fee_cents != null ? centsToAmount(Number(permitType.base_fee_cents)) : '',
  );
  const [catSurcharge, setCatSurcharge] = useState(
    permitType.state_surcharge_cents ? centsToAmount(Number(permitType.state_surcharge_cents)) : '0.00',
  );
  const [catAutoIssue, setCatAutoIssue] = useState(Boolean(permitType.auto_issue_on_payment));
  const [catRequiresAsBuilt, setCatRequiresAsBuilt] = useState(Boolean(permitType.requires_as_built));
  const [catAsBuiltReqText, setCatAsBuiltReqText] = useState(permitType.as_built_requirements_text || '');
  const [catAsBuiltRole, setCatAsBuiltRole] = useState<string>(permitType.as_built_approver_role || 'city_engineer');
  const [catDays, setCatDays] = useState(String(permitType.decision_days ?? ''));
  const [catDaysExtended, setCatDaysExtended] = useState(String(permitType.decision_days_extended ?? ''));

  const [editingUseId, setEditingUseId] = useState<number | null>(null);
  const [useDraft, setUseDraft] = useState<ItemDraft | null>(null);

  const [newItemName, setNewItemName] = useState('');
  const [newItemFee, setNewItemFee] = useState('');
  const [newItemNote, setNewItemNote] = useState('');
  const [newItemGl, setNewItemGl] = useState('');
  const [newItemCoi, setNewItemCoi] = useState(true);
  const [newItemPlans, setNewItemPlans] = useState(false);
  const [newItemSurvey, setNewItemSurvey] = useState(false);

  useEffect(() => {
    if (expandSignal?.v !== undefined) {
      setExpanded(Boolean(expandSignal.open));
    }
  }, [expandSignal]);

  const startEditCat = () => {
    setOpened(permitType);
    setCatName(permitType.name || '');
    setCatDesc(permitType.description || '');
    setCatKind(permitType.kind || 'construction');
    setCatExp(permitType.expiration_rule || 'none');
    setCatReqFields(Array.isArray(permitType.required_fields) ? permitType.required_fields : []);
    setCatPricingMode(permitType.pricing_mode || 'quote_required');
    setCatBaseFee(
      permitType.base_fee_cents != null ? centsToAmount(Number(permitType.base_fee_cents)) : '',
    );
    setCatSurcharge(
      permitType.state_surcharge_cents ? centsToAmount(Number(permitType.state_surcharge_cents)) : '0.00',
    );
    setCatAutoIssue(Boolean(permitType.auto_issue_on_payment));
    setCatRequiresAsBuilt(Boolean(permitType.requires_as_built));
    setCatAsBuiltReqText(permitType.as_built_requirements_text || '');
    setCatAsBuiltRole(permitType.as_built_approver_role || 'city_engineer');
    setCatDays(String(permitType.decision_days ?? ''));
    setCatDaysExtended(String(permitType.decision_days_extended ?? ''));
    setExpanded(true);
    setEditingCat(true);
  };

  const startEditUse = (u: PermitUse) => {
    setEditingUseId(u.id);
    setUseDraft({
      name: u.name || '',
      fee_amount: u.fee_amount || '',
      fee_note: u.fee_note || '',
      fee_formula: u.fee_formula || '',
      upfront_fee: u.upfront_fee_cents != null ? centsToAmount(u.upfront_fee_cents) : '',
      escrow: u.escrow_cents ? centsToAmount(u.escrow_cents) : '',
      gl_account_code: u.gl_account_code || '',
      requires_coi: Boolean(u.requires_coi),
      requires_plans: Boolean(u.requires_plans),
      requires_survey: Boolean(u.requires_survey),
      gives_occupancy: Boolean(u.gives_occupancy),
      extra_documents: u.extra_documents || [],
    });
    setExpanded(true);
  };
  const closeUse = () => {
    setEditingUseId(null);
    setUseDraft(null);
  };

  useEditAddress('category', {
    rows: [permitType], editingId: editingCat ? permitType.id : null, open: startEditCat, close: () => setEditingCat(false),
  });
  useEditAddress('item', { rows: uses, editingId: editingUseId, open: startEditUse, close: closeUse });

  const [savingCat, saveCat] = useSubmit(async () => {
    setCategoryError(null);
    const fees = { base_fee_cents: readCents(catBaseFee), state_surcharge_cents: readCents(catSurcharge) || 0 };
    const wrong = amountError({ base_fee_cents: catBaseFee, state_surcharge_cents: catSurcharge });
    if (wrong) {
      setCategoryError(wrong);
      return;
    }
    try {
      const payload = {
        name: catName.trim(),
        description: catDesc.trim(),
        kind: catKind,
        expiration_rule: catExp,
        required_fields: catReqFields,
        pricing_mode: catPricingMode,
        ...fees,
        auto_issue_on_payment: catAutoIssue,
        requires_as_built: catRequiresAsBuilt,
        as_built_requirements_text: catAsBuiltReqText.trim(),
        as_built_approver_role: catAsBuiltRole,
        decision_days: readDays(catDays),
        decision_days_extended: readDays(catDaysExtended),
      };
      await api(`/api/permits/admin/types/${permitType.id}`, {
        method: 'PATCH',
        body: JSON.stringify(changedFields(payload, categoryPayload(opened))),
        opened,
      });
      setEditingCat(false);
      await onReload();
      showToast(`Saved "${catName.trim()}"`, 'ok');
    } catch (err) {
      setCategoryError(err);
    }
  });

  return { permitType, uses, onReload, showToast, startEditCat, startEditUse, closeUse, savingCat, saveCat, itemError, setItemError, categoryError, setCategoryError, expanded, setExpanded, editingCat, setEditingCat, catName, setCatName, catDesc, setCatDesc, catKind, setCatKind, catExp, setCatExp, catReqFields, setCatReqFields, catPricingMode, setCatPricingMode, catBaseFee, setCatBaseFee, catSurcharge, setCatSurcharge, catAutoIssue, setCatAutoIssue, catRequiresAsBuilt, setCatRequiresAsBuilt, catAsBuiltReqText, setCatAsBuiltReqText, catAsBuiltRole, setCatAsBuiltRole, catDays, setCatDays, catDaysExtended, setCatDaysExtended, editingUseId, useDraft, setUseDraft, newItemName, setNewItemName, newItemFee, setNewItemFee, newItemNote, setNewItemNote, newItemGl, setNewItemGl, newItemCoi, setNewItemCoi, newItemPlans, setNewItemPlans, newItemSurvey, setNewItemSurvey };
}
