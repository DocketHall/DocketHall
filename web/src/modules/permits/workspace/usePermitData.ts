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


import { useCallback, useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import type { ContractorCheck, CustomField, PermitDetail, PermitType, RegisteredContractor, StaffUser } from '../detailTypes.js';

export type CheckType = 'completeness' | 'code_check';

export interface AiReview {
  id: number;
  check_type: string;
  model: string;
  report: string;
  created_by: string;
  created_at: string;
  /** Whether the permit has not changed since. A report just written comes without it. */
  is_current?: boolean;
}

export interface AiState {
  enabled: boolean;
  configured: boolean;
  checks: Partial<Record<CheckType, boolean>>;
  reviews: AiReview[];
  up_to_date: Partial<Record<CheckType, boolean>>;
}

export type PermitData = ReturnType<typeof usePermitData>;
type Watch = (name: string, request: Promise<unknown>) => void;
type LinkCandidate = Pick<PermitDetail, 'id' | 'permit_number' | 'permit_type_name' | 'permit_use_name' | 'property_address' | 'status' | 'project_name'>;

const AI_OFF: AiState = { enabled: false, configured: false, checks: { completeness: true, code_check: true }, reviews: [], up_to_date: { completeness: false, code_check: false } };

/**
 * The lookups that last failed, by what they would have shown. A later success takes its name off.
 * Returns the names and `watch(name, request)`.
 */
function useLookupFailures(): [string[], Watch] {
  const [failures, setFailures] = useState<string[]>([]);
  const watch = useCallback<Watch>((name, request) => {
    const mark = (failed: boolean) => setFailures((prev) => {
      if (prev.includes(name) === failed) return prev;
      return failed ? [...prev, name] : prev.filter((n) => n !== name);
    });
    request.then(() => mark(false), () => mark(true));
  }, []);
  return [failures, watch];
}

interface PaymentConfig { enabled: boolean; currency: string; external_payment_url: string }

/** Staff list and AI reviews for managers; how to pay for applicants. */
function useRoleData(permit: PermitDetail, isManager: boolean | undefined, watch: Watch) {
  const [staffUsers, setStaffUsers] = useState<StaffUser[]>([]);
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);
  const [externalPayUrl, setExternalPayUrl] = useState('');
  const [payInstructions, setPayInstructions] = useState('');
  const [aiState, setAiState] = useState(AI_OFF);
  const [aiError, setAiError] = useState('');

  useEffect(() => {
    setAiError('');
    if (isManager) {
      watch('the staff list', api<StaffUser[]>('/api/permits/staff-users')
        .then((u) => setStaffUsers(Array.isArray(u) ? u : []))
        .catch((err) => { setStaffUsers([]); throw err; }));
      api<Partial<AiState>>(`/api/ai/permits/${permit.id}/reviews`)
        .then((d) => setAiState({
          enabled: !!d?.enabled,
          configured: !!d?.configured,
          checks: d?.checks || { completeness: true, code_check: true },
          reviews: Array.isArray(d?.reviews) ? d.reviews : [],
          up_to_date: d?.up_to_date || { completeness: false, code_check: false },
        }))
        .catch(() => setAiState(AI_OFF)); // AI review is an extra: without an answer it stays hidden
    }
    if (!isManager) {
      watch('the payment link', api<{ settings?: { payment_url?: string; payment_instructions?: string } }>('/api/permits/public/catalog')
        .then((cat) => {
          if (cat?.settings?.payment_url) setExternalPayUrl(cat.settings.payment_url);
          setPayInstructions((cat?.settings?.payment_instructions || '').trim());
        }));
      watch('payment options', api<PaymentConfig>('/api/payments/config')
        .then((cfg) => {
          setPaymentsEnabled(Boolean(cfg?.enabled));
          const url = cfg?.external_payment_url;
          if (url) {
            setExternalPayUrl((prev) => prev || url);
          }
        }));
    }
  }, [isManager, permit, watch]);

  return { staffUsers, paymentsEnabled, setPaymentsEnabled, externalPayUrl, payInstructions, aiState, setAiState, aiError, setAiError };
}

/** Choices about one status change or one permit, cleared when that changes. */
function useDecisionState(permit: PermitDetail) {
  const [overrideChecks, setOverrideChecks] = useState(false);
  const [overrideUnpaidBalance, setOverrideUnpaidBalance] = useState(false);
  const [overrideReason, setOverrideReason] = useState('');
  const [editingDetails, setEditingDetails] = useState(false);

  // Overrides are a decision about one status change, so they never carry over to the next.
  useEffect(() => {
    setOverrideChecks(false);
    setOverrideUnpaidBalance(false);
    setOverrideReason('');
  }, [permit.id, permit.status]);

  useEffect(() => {
    setEditingDetails(false);
  }, [permit.id]);

  return {
    overrideChecks, setOverrideChecks, overrideUnpaidBalance, setOverrideUnpaidBalance,
    overrideReason, setOverrideReason, editingDetails, setEditingDetails,
  };
}

/** The linked contractor's standing, and the contractors a manager can choose from. */
function useContractorData(permit: PermitDetail, isManager: boolean | undefined, contractorsOn: boolean, watch: Watch) {
  const [contractorCheck, setContractorCheck] = useState<ContractorCheck | null>(null);
  const [registeredContractors, setRegisteredContractors] = useState<RegisteredContractor[]>([]);

  useEffect(() => {
    const license = (permit.contractor_license || '').trim();
    const qs = permit.contractor_id
      ? `contractor_id=${encodeURIComponent(permit.contractor_id)}`
      : (license ? `license=${encodeURIComponent(license)}` : '');
    let active = true;
    setContractorCheck(null);
    if (qs && contractorsOn) {
      api<ContractorCheck>(`/api/permits/contractors/check?${qs}`)
        .then((res) => { if (active) setContractorCheck(res); })
        .catch(() => {}); // only adds a standing badge; the license itself is still shown
    }
    return () => { active = false; };
  }, [permit.contractor_id, permit.contractor_license, contractorsOn]);

  useEffect(() => {
    if (!isManager || !contractorsOn) return;
    watch('registered contractors', fetchAllPages('/api/permits/contractors/registered', { firstPageBare: true })
      .then((rows) => setRegisteredContractors(Array.isArray(rows) ? rows : [])));
  }, [isManager, contractorsOn, watch]);

  return { contractorCheck, registeredContractors };
}

/** The permit type's extra fields and the permits that can be linked. */
function useCatalogData(permit: PermitDetail, setPaymentsEnabled: (enabled: boolean) => void, watch: Watch) {
  const [customFieldDefs, setCustomFieldDefs] = useState<CustomField[]>([]);
  const [linkCandidates, setLinkCandidates] = useState<LinkCandidate[]>([]);

  useEffect(() => {
    watch('the extra application fields', api<{ types?: PermitType[] }>('/api/permits/public/catalog')
      .then((cat) => {
        const t = (cat.types || []).find((x) => x.id === permit.permit_type_id);
        setCustomFieldDefs(Array.isArray(t?.custom_fields) ? t.custom_fields : []);
      }));
    watch('permits that can be linked', api<LinkCandidate[]>('/api/permits/link-candidates')
      .then((rows) => {
        setLinkCandidates((Array.isArray(rows) ? rows : []).filter((r) => r.id !== permit.id));
      }));
    watch('payment options', api<PaymentConfig>('/api/payments/config')
      .then((cfg) => setPaymentsEnabled(Boolean(cfg?.enabled))));
  }, [permit.id, permit.permit_type_id, setPaymentsEnabled, watch]);

  return { customFieldDefs, linkCandidates };
}

// The app shell confirms online payments; show the result here.
function usePaymentRefresh(permitId: number, onUpdated: ((permit: PermitDetail) => void) | undefined, watch: Watch) {
  useEffect(() => {
    const refresh = () => {
      watch('the latest payment status', api<PermitDetail>(`/api/permits/${permitId}`).then((u) => onUpdated?.(u)));
    };
    window.addEventListener('dockethall:payment-verified', refresh);
    return () => window.removeEventListener('dockethall:payment-verified', refresh);
  }, [permitId, onUpdated, watch]);
}

/** Everything the workspace loads beside the permit itself. Effects run in the order written. */
export function usePermitData({ permit, isManager, contractorsOn, onUpdated }: {
  permit: PermitDetail; isManager?: boolean; contractorsOn: boolean; onUpdated?: (permit: PermitDetail) => void;
}) {
  const [lookupFailures, watch] = useLookupFailures();
  const role = useRoleData(permit, isManager, watch);
  const decisions = useDecisionState(permit);
  const contractor = useContractorData(permit, isManager, contractorsOn, watch);
  const catalog = useCatalogData(permit, role.setPaymentsEnabled, watch);
  usePaymentRefresh(permit.id, onUpdated, watch);
  return { ...role, ...decisions, ...contractor, ...catalog, lookupFailures };
}
