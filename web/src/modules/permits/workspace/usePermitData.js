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
import { api } from '../../../core/api.js';

const AI_OFF = { enabled: false, configured: false, checks: { completeness: true, code_check: true }, reviews: [], up_to_date: { completeness: false, code_check: false } };

/** Staff list and AI reviews for managers; how to pay for applicants. */
function useRoleData(permit, isManager) {
  const [staffUsers, setStaffUsers] = useState([]);
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);
  const [externalPayUrl, setExternalPayUrl] = useState('');
  const [aiState, setAiState] = useState(AI_OFF);
  const [aiError, setAiError] = useState('');

  useEffect(() => {
    setAiError('');
    if (isManager) {
      api('/api/permits/staff-users')
        .then((u) => setStaffUsers(Array.isArray(u) ? u : []))
        .catch(() => setStaffUsers([]));
      api(`/api/ai/permits/${permit.id}/reviews`)
        .then((d) => setAiState({
          enabled: !!d?.enabled,
          configured: !!d?.configured,
          checks: d?.checks || { completeness: true, code_check: true },
          reviews: Array.isArray(d?.reviews) ? d.reviews : [],
          up_to_date: d?.up_to_date || { completeness: false, code_check: false },
        }))
        .catch(() => setAiState(AI_OFF));
    }
    if (!isManager) {
      api('/api/permits/public/catalog')
        .then((cat) => {
          if (cat?.settings?.payment_url) setExternalPayUrl(cat.settings.payment_url);
        })
        .catch(() => {});
      api('/api/payments/config')
        .then((cfg) => {
          setPaymentsEnabled(Boolean(cfg?.enabled));
          if (cfg?.external_payment_url) {
            setExternalPayUrl((prev) => prev || cfg.external_payment_url);
          }
        })
        .catch(() => {});
    }
  }, [isManager, permit]);

  return { staffUsers, paymentsEnabled, setPaymentsEnabled, externalPayUrl, aiState, setAiState, aiError, setAiError };
}

/** Choices about one status change or one permit, cleared when that changes. */
function useDecisionState(permit) {
  const [overrideChecks, setOverrideChecks] = useState(false);
  const [overrideUnpaidBalance, setOverrideUnpaidBalance] = useState(false);
  const [editingDetails, setEditingDetails] = useState(false);

  // Overrides are a decision about one status change, so they never carry over to the next.
  useEffect(() => {
    setOverrideChecks(false);
    setOverrideUnpaidBalance(false);
  }, [permit.id, permit.status]);

  useEffect(() => {
    setEditingDetails(false);
  }, [permit.id]);

  return { overrideChecks, setOverrideChecks, overrideUnpaidBalance, setOverrideUnpaidBalance, editingDetails, setEditingDetails };
}

/** The linked contractor's standing, and the contractors a manager can choose from. */
function useContractorData(permit, isManager, contractorsOn) {
  const [contractorCheck, setContractorCheck] = useState(null);
  const [registeredContractors, setRegisteredContractors] = useState([]);

  useEffect(() => {
    const license = (permit.contractor_license || '').trim();
    const qs = permit.contractor_id
      ? `contractor_id=${encodeURIComponent(permit.contractor_id)}`
      : (license ? `license=${encodeURIComponent(license)}` : '');
    let active = true;
    setContractorCheck(null);
    if (qs && contractorsOn) {
      api(`/api/permits/contractors/check?${qs}`)
        .then((res) => { if (active) setContractorCheck(res); })
        .catch(() => {});
    }
    return () => { active = false; };
  }, [permit.contractor_id, permit.contractor_license, contractorsOn]);

  useEffect(() => {
    if (!isManager || !contractorsOn) return;
    api('/api/permits/contractors/registered')
      .then((rows) => setRegisteredContractors(Array.isArray(rows) ? rows : []))
      .catch(() => {});
  }, [isManager, contractorsOn]);

  return { contractorCheck, registeredContractors };
}

/** The permit type's extra fields and the permits that can be linked. */
function useCatalogData(permit, setPaymentsEnabled) {
  const [customFieldDefs, setCustomFieldDefs] = useState([]);
  const [linkCandidates, setLinkCandidates] = useState([]);

  useEffect(() => {
    api('/api/permits/public/catalog')
      .then((cat) => {
        const t = (cat.types || []).find((x) => x.id === permit.permit_type_id);
        setCustomFieldDefs(Array.isArray(t?.custom_fields) ? t.custom_fields : []);
      })
      .catch(() => {});
    api('/api/permits/link-candidates')
      .then((rows) => {
        setLinkCandidates((Array.isArray(rows) ? rows : []).filter((r) => r.id !== permit.id));
      })
      .catch(() => {});
    api('/api/payments/config')
      .then((cfg) => setPaymentsEnabled(Boolean(cfg?.enabled)))
      .catch(() => {});
  }, [permit.id, permit.permit_type_id, setPaymentsEnabled]);

  return { customFieldDefs, linkCandidates };
}

// The app shell confirms online payments; show the result here.
function usePaymentRefresh(permitId, onUpdated) {
  useEffect(() => {
    const refresh = () => {
      api(`/api/permits/${permitId}`).then((u) => onUpdated?.(u)).catch(() => {});
    };
    window.addEventListener('dockethall:payment-verified', refresh);
    return () => window.removeEventListener('dockethall:payment-verified', refresh);
  }, [permitId, onUpdated]);
}

/** Everything the workspace loads beside the permit itself. Effects run in the order written. */
export function usePermitData({ permit, isManager, contractorsOn, onUpdated }) {
  const role = useRoleData(permit, isManager);
  const decisions = useDecisionState(permit);
  const contractor = useContractorData(permit, isManager, contractorsOn);
  const catalog = useCatalogData(permit, role.setPaymentsEnabled);
  usePaymentRefresh(permit.id, onUpdated);
  return { ...role, ...decisions, ...contractor, ...catalog };
}
