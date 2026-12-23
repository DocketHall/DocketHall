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

import React, { Suspense, useEffect, useState } from 'react';
import { useFeature } from '../../core/features.js';
import ActionMenu from '../../core/ActionMenu.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import StatusBadge, { formatStatusLabel } from '../../core/StatusBadge.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api, formatDate, PERMIT_PREFILL_STORAGE_KEY, formatMoney } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import { pushAppUrl } from '../../core/useUrlTab.js';
import { permitExpiryInfo } from './MyPermitsPage.jsx';
import { buildPermitPaymentUrl, payableAmount } from './paymentUrl.js';
import { hasPayableFee } from '../../core/money.js';
import ApplicantChangesPanel from './ApplicantChangesPanel.jsx';
import PermitNextStep from './PermitNextStep.jsx';
import { useRecordForm } from './useRecordForm.js';
import CustomFieldsRenderer from './CustomFieldsRenderer.jsx';
const MarkdownMessage = React.lazy(() => import('../../core/MarkdownMessage.jsx'));
import PermitFeesTab from './tabs/PermitFeesTab.jsx';
import PermitWorkflowTab, { outstandingReviewTags } from './tabs/PermitWorkflowTab.jsx';
import PermitDocumentsTab from './tabs/PermitDocumentsTab.jsx';
import PermitPlanningTab from './tabs/PermitPlanningTab.jsx';
import PermitInspectionsTab from './tabs/PermitInspectionsTab.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';

/** Whether the latest inspection of every kind passed. Cancelled ones do not count. */
function allInspectionsPassed(inspections) {
  const latest = {};
  for (const i of inspections) {
    if (i.result !== 'cancelled') latest[(i.inspection_type || '').trim().toLowerCase()] = i.result;
  }
  const results = Object.values(latest);
  return results.length > 0 && results.every((x) => x === 'passed');
}

export default function PermitDetailWorkspace({ permit, me = null, isManager = false, inspectionsEnabled = true, onUpdated, onDeleted, onBack }) {
  const [linkError, setLinkError] = useState(null);
  const [reviewError, setReviewError] = useState(null);
  const [detailsError, setDetailsError] = useState(null);
  const [sendError, setSendError] = useState(null);
  const [tab, setTab] = useState('overview');
  const headingRef = useViewFocus(permit.id, { focusOnMount: true });
  const keepRef = useKeepFocus();
  usePageTitle(`${permit.permit_number}: ${tab.charAt(0).toUpperCase()}${tab.slice(1)}`);
  const review = useRecordForm(permit.id, {
    status: permit.status,
    fee_amount: permit.fee_amount || '',
    payment_status: permit.payment_status || 'unpaid',
    expires_at: permit.expires_at || '',
    assessment_final_date: permit.assessment_final_date || '',
    review_notes: permit.review_notes || '',
  });
  const { status, fee_amount: fee, payment_status: payStatus, expires_at: expiresAt, assessment_final_date: finalDate, review_notes: notes } = review.form;
  const setReview = (key) => (e) => {
    const { value } = e.target;
    review.setForm((f) => ({ ...f, [key]: value }));
  };
  const [staffUsers, setStaffUsers] = useState([]);
  const watchers = useRecordForm(permit.id, { ids: (permit.watchers || []).map((w) => w.user_id) });
  const watcherIds = watchers.form.ids;
  const [watchersBusy, setWatchersBusy] = useState(false);
  const [contractorCheck, setContractorCheck] = useState(null);
  const [registeredContractors, setRegisteredContractors] = useState([]);
  const contractorsOn = useFeature('licensing', 'contractors');
  const [editingDetails, setEditingDetails] = useState(false);
  const detailsForm = useRecordForm(permit.id, {
    applicant_name: permit.applicant_name || '',
    applicant_email: permit.applicant_email || '',
    applicant_phone: permit.applicant_phone || '',
    property_address: permit.property_address || '',
    building_name: permit.building_name || '',
    suite_name: permit.suite_name || '',
    parcel_id: permit.parcel_id || '',
    owner_name: permit.owner_name || '',
    contractor_id: permit.contractor_id ? String(permit.contractor_id) : '',
    contractor_name: permit.contractor_name || '',
    contractor_license: permit.contractor_license || '',
    estimated_value: permit.estimated_value || '',
    project_description: permit.project_description || '',
    project_name: permit.project_name || '',
  });
  const { form: details, setForm: setDetails } = detailsForm;
  const customForm = useRecordForm(permit.id, permit.custom_data || {});
  const { form: customData, setForm: setCustomData } = customForm;
  const [customFieldDefs, setCustomFieldDefs] = useState([]);
  const [linkCandidates, setLinkCandidates] = useState([]);
  const [linkTargetId, setLinkTargetId] = useState('');
  const [linkRel, setLinkRel] = useState('enabled_by');
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);
  const [externalPayUrl, setExternalPayUrl] = useState('');

  // Send for review popover state
  const [sendReviewOpen, setSendReviewOpen] = useState(false);
  const [sendUserIds, setSendUserIds] = useState([]);
  const [sendMsg, setSendMsg] = useState('');
  const [sendBusy, setSendBusy] = useState(false);
  const [overrideChecks, setOverrideChecks] = useState(false);
  const [overrideUnpaidBalance, setOverrideUnpaidBalance] = useState(false);
  const [asBuiltNote, setAsBuiltNote] = useState('');

  const [busy, setBusy] = useState(false);
  const [aiState, setAiState] = useState({ enabled: false, configured: false, checks: { completeness: true, code_check: true }, reviews: [], up_to_date: { completeness: false, code_check: false } });
  const [aiBusy, setAiBusy] = useState('');
  const [aiError, setAiError] = useState('');
  const showToast = useToast();

  async function startPermitCheckout() {
    setBusy(true);
    try {
      const res = await api('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: 'permit', item_id: permit.id }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) window.location.href = safeUrl;
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function runAiEvaluation(checkType) {
    const label = checkType === 'completeness' ? 'completeness check' : 'City Code check';
    setAiBusy(checkType);
    setAiError('');
    try {
      const res = await api(`/api/ai/permits/${permit.id}/evaluate`, {
        method: 'POST',
        body: JSON.stringify({ check_type: checkType }),
      });
      if (res?.review) {
        setAiState((s) => ({
          ...s,
          reviews: s.reviews.some((r) => r.id === res.review.id) ? s.reviews : [res.review, ...s.reviews],
          up_to_date: { ...s.up_to_date, [checkType]: true },
        }));
        showToast(
          res.cached ? (res.message || `Permit has not changed since the last ${label}`) : `Saved AI ${label} to permit`,
          'ok',
        );
      } else if (res?.cached) {
        setAiState((s) => ({ ...s, up_to_date: { ...s.up_to_date, [checkType]: true } }));
        showToast(res.message || `Permit has not changed since the last ${label}`, 'ok');
      } else {
        const msg = `AI ${label} returned no output.`;
        setAiError(msg);
        showToast(msg, 'error');
      }
    } catch (err) {
      const msg = err.message || `AI ${label} failed`;
      setAiError(msg);
      showToast(msg, 'error');
    } finally {
      setAiBusy('');
    }
  }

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
        .catch(() => setAiState({ enabled: false, configured: false, checks: { completeness: true, code_check: true }, reviews: [], up_to_date: { completeness: false, code_check: false } }));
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

  // Overrides are a decision about one status change, so they never carry over to the next.
  useEffect(() => {
    setOverrideChecks(false);
    setOverrideUnpaidBalance(false);
  }, [permit.id, permit.status]);

  useEffect(() => {
    setEditingDetails(false);
  }, [permit.id]);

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
  }, [permit.id, permit.permit_type_id]);

  const [confirmingParcel, setConfirmingParcel] = useState(false);
  const confirmParcel = async () => {
    setConfirmingParcel(true);
    try {
      onUpdated?.(await api(`/api/permits/${permit.id}`, { method: 'PATCH', body: JSON.stringify({ parcel_verified: true }) }));
      showToast('Property confirmed', 'ok');
    } catch (err) {
      showToast(err.message || 'The property could not be confirmed', 'error');
    } finally {
      setConfirmingParcel(false);
    }
  };

  // The app shell confirms online payments; show the result here.
  useEffect(() => {
    const refresh = () => {
      api(`/api/permits/${permit.id}`).then((u) => onUpdated?.(u)).catch(() => {});
    };
    window.addEventListener('dockethall:payment-verified', refresh);
    return () => window.removeEventListener('dockethall:payment-verified', refresh);
  }, [permit.id, onUpdated]);

  // A draft's fee is payable once the application is submitted.
  const amountDue = permit.status === 'draft' ? '' : payableAmount(permit);

  const workflow = permit.workflow_steps || [];
  const inspections = permit.inspections || [];
  const messages = permit.messages || [];
  const docs = permit.documents || [];
  const outstandingTags = outstandingReviewTags(permit);

  const readyForCloseout = (
    isManager
    && permit.status === 'issued'
    && allInspectionsPassed(inspections)
  );

  const escrowBalance = Number(permit.fee_summary?.escrow_held_cents || 0) / 100;

  const issuanceIssues = [];
  if (status === 'issued' && permit.status !== 'issued') {
    if ((permit.unmet_prerequisites || []).length > 0) {
      issuanceIssues.push(`Unmet prerequisite permit(s): ${permit.unmet_prerequisites.map((p) => p.permit_number).join(', ')}`);
    }
    if (contractorCheck?.matched && !contractorCheck.compliant) {
      issuanceIssues.push(`Contractor compliance blocked: ${(contractorCheck.issues || []).join('; ')}`);
    }
    const unpaidFee = 'fee_amount' in review.changes() ? (hasPayableFee(fee) ? fee : '') : amountDue;
    if (payStatus === 'unpaid' && unpaidFee) {
      issuanceIssues.push(`Assessed fee (${unpaidFee}) is still unpaid`);
    }
    const escrowDue = Number(permit.fee_summary?.escrow_due_cents || 0);
    if (escrowDue > 0) {
      issuanceIssues.push(`Escrow deposit of ${formatMoney(escrowDue / 100)} has not been received`);
    }
    const openSteps = workflow.filter((w) => ['pending', 'in_progress', 'revisions_required'].includes(w.status));
    if (openSteps.length > 0) {
      issuanceIssues.push(`${openSteps.length} workflow step(s) not yet approved`);
    }
  }

  return (
    <div ref={keepRef}>
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', flexWrap: 'wrap' }}>
          <button type="button" className="btn sm" onClick={onBack}><span aria-hidden="true">←</span> Back to Permits</button>
          <h1 ref={headingRef} tabIndex={-1} style={{ margin: 0, fontSize: '1.5em' }}>{permit.permit_number} — {permit.permit_type_name}: {permit.permit_use_name}{permit.property_address ? ` at ${permit.property_address}` : ''}</h1>
          <StatusBadge status={permit.status} />
          {outstandingTags.map((t) => (
            <span
              key={t.id}
              className="badge"
              style={{ background: '#dbeafe', color: '#1e40af', fontWeight: 600 }}
              title={t.stepName}
            >
              {t.label}
            </span>
          ))}
        </div>
        <div className="actions">
          {isManager && (
            <button
              type="button"
              className="btn sm primary"
              aria-expanded={sendReviewOpen}
              onClick={() => setSendReviewOpen((v) => !v)}
            >
              {sendReviewOpen ? 'Close' : 'Request Review'}
            </button>
          )}
          <a className="btn sm primary" href={`/api/permits/${permit.id}/pdf`} target="_blank" rel="noreferrer">Permit PDF<span className="sr-only"> (opens in new tab)</span></a>
          <ActionMenu
            label="More permit actions"
            items={[
              {
                key: 'followup',
                label: '+ Create Follow-Up Permit',
                onClick: () => {
                  try {
                    sessionStorage.setItem(PERMIT_PREFILL_STORAGE_KEY, JSON.stringify({
                      project_name: permit.project_name || `${permit.property_address || permit.permit_number} Project`,
                      property_address: permit.property_address || '',
                      parcel_id: permit.parcel_id || '',
                      owner_name: permit.owner_name || '',
                      applicant_name: permit.applicant_name || '',
                      applicant_email: permit.applicant_email || '',
                      applicant_phone: permit.applicant_phone || '',
                      prerequisite_permit_id: permit.id,
                    }));
                  } catch {}
                  pushAppUrl('/app/permits-apply');
                },
              },
              {
                key: 'receipt',
                label: 'Open Receipt PDF',
                onClick: () => window.open(`/api/permits/${permit.id}/receipt`, '_blank', 'noopener,noreferrer'),
              },
              {
                key: 'co',
                label: 'Certificate of Occupancy PDF',
                hidden: !(permit.status === 'issued' || permit.status === 'closed'),
                onClick: async () => {
                  const ready = allInspectionsPassed(inspections);
                  let force = '';
                  if (isManager && !ready) {
                    if (!(await confirmAction({
                      message: 'Not every inspection on this permit has passed. Issue the certificate anyway?',
                      confirmLabel: 'Issue Certificate',
                      danger: true,
                    }))) return;
                    force = '?force=true';
                  }
                  window.open(`/api/permits/${permit.id}/certificate-of-occupancy${force}`, '_blank', 'noopener,noreferrer');
                },
              },
              {
                key: 'delete',
                label: 'Delete Permit',
                hidden: !isManager || !onDeleted,
                onClick: async () => {
                  if (!(await confirmAction({
                    message: `Delete permit ${permit.permit_number}? Its documents, fees and history are deleted permanently. To keep the record, set its status to Denied or Closed instead.`,
                    confirmLabel: 'Delete',
                    danger: true,
                  }))) return;
                  try {
                    await api(`/api/permits/${permit.id}`, { method: 'DELETE' });
                    showToast(`Deleted ${permit.permit_number}`, 'ok');
                    onDeleted(permit);
                  } catch (err) {
                    showToast(err.message, 'error');
                  }
                },
              },
            ]}
          />
        </div>
      </div>

      {(() => {
        const fs = permit.fee_summary || {};
        const assessed = Number(fs.fees_assessed_cents || 0);
        const paid = Number(fs.payments_cents || 0) + Number(fs.waivers_cents || 0);
        const balance = Number(fs.balance_due_cents || 0);
        const fmtUsd = (c) => `$${(c / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
        return (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.5rem', marginBottom: '.75rem' }}>
            <div style={{ padding: '.4rem .7rem', border: '1px solid #e2e8f0', borderRadius: 6, background: '#f8fafc', fontSize: '.84rem' }}>
              <span className="muted">Total Assessed: </span>
              <strong>{assessed > 0 ? fmtUsd(assessed) : (permit.fee_amount || '$0.00')}</strong>
            </div>
            <div style={{ padding: '.4rem .7rem', border: '1px solid #e2e8f0', borderRadius: 6, background: '#f8fafc', fontSize: '.84rem' }}>
              <span className="muted">Total Paid: </span>
              <strong>{fmtUsd(paid)}</strong>
            </div>
            {Number(fs.escrow_due_cents || 0) > 0 && (
              <div style={{ padding: '.4rem .7rem', border: '1px solid #f59e0b', borderRadius: 6, background: '#fffbeb', fontSize: '.84rem' }}>
                <span className="muted">Refundable Escrow Due: </span>
                <strong style={{ color: '#92400e' }}>{fmtUsd(fs.escrow_due_cents)}</strong>
              </div>
            )}
            {balance > 0 && paymentsEnabled ? (
              <BusyButton
                type="button"
                busy={busy}
                onClick={startPermitCheckout}
                style={{
                  margin: 0,
                  width: 'auto',
                  padding: '.4rem .7rem',
                  border: '1px solid #f59e0b',
                  borderRadius: 6,
                  background: '#fffbeb',
                  fontSize: '.84rem',
                  cursor: 'pointer',
                }}
              >
                <span className="muted">Balance Due: </span>
                <strong style={{ color: '#92400e' }}>{fmtUsd(balance)}</strong>
                <span style={{ marginLeft: '.4rem', color: '#b45309', fontWeight: 600 }}>
                  {busy ? 'Redirecting…' : '· Pay Now →'}
                </span>
              </BusyButton>
            ) : balance > 0 && externalPayUrl ? (
              <a
                href={buildPermitPaymentUrl(externalPayUrl, permit)}
                target="_blank"
                rel="noreferrer"
                style={{
                  padding: '.4rem .7rem',
                  border: '1px solid #f59e0b',
                  borderRadius: 6,
                  background: '#fffbeb',
                  fontSize: '.84rem',
                  textDecoration: 'none',
                  display: 'inline-block',
                }}
              >
                <span className="muted">Balance Due: </span>
                <strong style={{ color: '#92400e' }}>{fmtUsd(balance)}</strong>
                <span style={{ marginLeft: '.4rem', color: '#b45309', fontWeight: 600 }}>· Pay Online →</span>
              <span className="sr-only"> (opens in new tab)</span></a>
            ) : balance > 0 ? (
              <button
                type="button"
                onClick={() => setTab('fees')}
                style={{
                  margin: 0,
                  width: 'auto',
                  padding: '.4rem .7rem',
                  border: '1px solid #f59e0b',
                  borderRadius: 6,
                  background: '#fffbeb',
                  fontSize: '.84rem',
                  cursor: 'pointer',
                }}
              >
                <span className="muted">Balance Due: </span>
                <strong style={{ color: '#92400e' }}>{fmtUsd(balance)}</strong>
                <span style={{ marginLeft: '.4rem', color: '#b45309', fontWeight: 600 }}>· View Fees →</span>
              </button>
            ) : (
              <div style={{ padding: '.4rem .7rem', border: '1px solid #86efac', borderRadius: 6, background: '#f0fdf4', fontSize: '.84rem' }}>
                <span className="muted">Balance Due: </span>
                <strong style={{ color: '#166534' }}>{fmtUsd(balance)}</strong>
              </div>
            )}
          </div>
        );
      })()}

      {isManager && <PermitNextStep key={permit.id} permit={permit} onUpdated={onUpdated} onOpenFees={() => setTab('fees')} />}
      {!isManager && permit.status === 'needs_info' && (
        <ApplicantChangesPanel permit={permit} onUpdated={onUpdated} onOpenDocuments={() => setTab('documents')} />
      )}

      {isManager && sendReviewOpen && (
        <form
          className="card"
          style={{ marginBottom: '.75rem', background: '#f8fafc', border: '1px solid #bfdbfe' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setSendError(null);
            if (!sendUserIds.length) return;
            setSendBusy(true);
            try {
              const updated = await api(`/api/permits/${permit.id}/send-for-review`, {
                method: 'POST',
                body: JSON.stringify({ user_ids: sendUserIds, message: sendMsg.trim() }),
              });
              setSendMsg('');
              setSendUserIds([]);
              setSendReviewOpen(false);
              onUpdated(updated);
              showToast('Permit sent for review', 'ok');
            } catch (err) {
              setSendError(err);
            } finally {
              setSendBusy(false);
            }
          }}
        >
          <FormError error={sendError} />
          <div className="between" style={{ marginBottom: '.5rem' }}>
            <strong style={{ fontSize: '.95rem' }}>Send Permit for Staff Review</strong>
            <button type="button" className="btn sm" onClick={() => setSendReviewOpen(false)}>Cancel</button>
          </div>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <span id="send-review-staff" style={{ fontWeight: 600, fontSize: '.86rem' }}>Staff Member(s) *</span>
            {staffUsers.length === 0 ? (
              <div className="muted" style={{ fontSize: '.84rem' }}>No active staff users configured.</div>
            ) : (
              <div role="group" aria-labelledby="send-review-staff" style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem .85rem' }}>
                {staffUsers.map((u) => {
                  const checked = sendUserIds.includes(u.id);
                  const lbl = u.title ? `${u.title} (${u.username})` : `${u.username} (${u.role})`;
                  const lacksPerm = u.can_manage_permits === false;
                  return (
                    <label key={u.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.86rem', cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        style={{ width: 'auto' }}
                        checked={checked}
                        onChange={() => setSendUserIds((prev) => (
                          checked ? prev.filter((id) => id !== u.id) : [...prev, u.id]
                        ))}
                      />
                      <span>{lbl}</span>
                      {lacksPerm && <span className="muted" style={{ fontSize: '.76rem' }}>(no permit access)</span>}
                    </label>
                  );
                })}
              </div>
            )}
          </div>
          {(() => {
            const missingPermUsers = staffUsers.filter((u) => sendUserIds.includes(u.id) && u.can_manage_permits === false);
            if (!missingPermUsers.length) return null;
            return (
              <div
                role="alert"
                style={{
                  background: '#fffbeb',
                  border: '1px solid #f59e0b',
                  color: '#92400e',
                  borderRadius: '6px',
                  padding: '.5rem .75rem',
                  fontSize: '.84rem',
                  marginBottom: '.65rem',
                }}
              >
                <strong>Missing Permit Permission:</strong>{' '}
                {missingPermUsers.map((u) => u.username).join(', ')}{' '}
                {missingPermUsers.length === 1 ? 'does' : 'do'} not have{' '}
                <strong>Building &amp; Zoning Permits (permits.manage)</strong> permission and will not be able to open or update this permit until an admin grants it in{' '}
                <a href="/app/users" style={{ color: '#92400e', textDecoration: 'underline' }}>Users</a>.
              </div>
            );
          })()}
          <div className="row" style={{ alignItems: 'flex-end', gap: '.65rem' }}>
            <div className="field" style={{ flex: 2, minWidth: '240px' }}>
              <label htmlFor="send-review-msg">Optional Message (logged &amp; emailed with permit link)</label>
              <input
                id="send-review-msg"
                placeholder="e.g. Please review driveway setback on site plan"
                value={sendMsg}
                onChange={(e) => setSendMsg(e.target.value)}
              />
            </div>
            <BusyButton type="submit" className="btn sm primary" busy={sendBusy || !sendUserIds.length}>
              {sendBusy ? 'Sending…' : `Send & Notify${sendUserIds.length > 1 ? ` (${sendUserIds.length})` : ''}`}
            </BusyButton>
          </div>
        </form>
      )}

      {(permit.missing_documents || []).length > 0 && ['draft', 'submitted', 'under_review', 'needs_info', 'approved'].includes(permit.status) && (
        <div className="between" style={{ background: '#fffbeb', border: '1px solid #f59e0b', color: '#92400e', borderRadius: 8, padding: '.65rem .85rem', marginBottom: '.75rem', fontSize: '.88rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <span><strong>Missing documents:</strong> {permit.missing_documents.join(', ')}</span>
          {tab !== 'documents' && <button type="button" className="btn sm" onClick={() => setTab('documents')}>Go to Documents</button>}
        </div>
      )}

      {(permit.unmet_prerequisites || []).length > 0 && (
        <div
          role="alert"
          style={{
            background: '#fffbeb',
            border: '1px solid #f59e0b',
            color: '#92400e',
            borderRadius: 8,
            padding: '.65rem .85rem',
            marginBottom: '.75rem',
            fontSize: '.88rem',
          }}
        >
          <strong>Prerequisite Permit Pending:</strong>{' '}
          {permit.unmet_prerequisites.map((p) => `${p.permit_number} (${p.permit_type_name} — ${p.status})`).join(', ')}.
          {' '}This permit depends on prerequisite approval before final issuance.
        </div>
      )}

      {readyForCloseout && (
        <div
          style={{
            background: '#f0fdf4',
            border: '1px solid #86efac',
            color: '#166534',
            borderRadius: 8,
            padding: '.65rem .85rem',
            marginBottom: '.75rem',
            fontSize: '.88rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '.5rem',
          }}
        >
          <div>
            <strong>All Inspections Passed — Ready for Closeout:</strong>{' '}
            Download the Certificate of Occupancy PDF or close this permit.
            {escrowBalance > 0 && (
              <span> (Note: {formatMoney(escrowBalance)} remaining in escrow.)</span>
            )}
          </div>
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={busy || (permit.requires_as_built && permit.as_built_status !== 'approved')}
            title={permit.requires_as_built && permit.as_built_status !== 'approved' ? 'Waiting on approved As-Built drawing.' : undefined}
            onClick={async () => {
              setBusy(true);
              try {
                const updated = await api(`/api/permits/${permit.id}`, {
                  method: 'PATCH',
                  body: JSON.stringify({ status: 'closed' }),
                });
                onUpdated(updated);
                showToast(`Closed ${permit.permit_number}`, 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              } finally {
                setBusy(false);
              }
            }}
          >
            Mark Permit Closed
          </BusyButton>
        </div>
      )}

      {permit.as_built_status && permit.as_built_status !== 'not_required' && (
        <div
          className="card"
          style={{
            marginBottom: '.75rem',
            borderColor: permit.as_built_status === 'approved' ? '#86efac' : '#cbd5e1',
            background: permit.as_built_status === 'approved' ? '#f0fdf4' : '#f8fafc',
          }}
        >
          <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
            <div>
              <strong>As-Built Drawing Verification:</strong>{' '}
              <span className={`badge ${permit.as_built_status === 'approved' ? 'ok' : (permit.as_built_status === 'under_review' ? 'review' : 'warn')}`}>
                {(permit.as_built_status || 'pending_submission').replace('_', ' ')}
              </span>
              {permit.as_built_approved_by && (
                <span className="muted" style={{ marginLeft: '.5rem', fontSize: '.82rem' }}>
                  Approved by @{permit.as_built_approved_by} on {formatDate(permit.as_built_approved_at)}
                </span>
              )}
              {permit.as_built_requirements_text && (
                <div className="muted" style={{ fontSize: '.84rem', marginTop: '.3rem' }}>
                  <strong>Requirements:</strong> {permit.as_built_requirements_text}
                </div>
              )}
            </div>
            {!isManager && ['pending_submission', 'revision_requested'].includes(permit.as_built_status) && (
              <div>
                <input
                  id={`as-built-upload-${permit.id}`}
                  type="file"
                  hidden
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    setBusy(true);
                    try {
                      const fd = new FormData();
                      fd.append('file', file);
                      fd.append('doc_category', 'As-Built');
                      fd.append('title', `As-Built Drawing — ${file.name}`);
                      const updated = await api(`/api/permits/${permit.id}/documents`, { method: 'POST', body: fd });
                      onUpdated(updated);
                      showToast('As-Built drawing uploaded for review', 'ok');
                    } catch (err) {
                      showToast(err.message, 'error');
                    } finally {
                      setBusy(false);
                      e.target.value = '';
                    }
                  }}
                />
                <BusyButton
                  type="button"
                  className="btn sm primary"
                  busy={busy}
                  onClick={() => document.getElementById(`as-built-upload-${permit.id}`)?.click()}
                >
                  Upload As-Built Drawing
                </BusyButton>
              </div>
            )}
            {isManager && permit.as_built_status !== 'approved' && (
              <div className="row" style={{ gap: '.35rem', alignItems: 'center' }}>
                <input aria-label="Optional review note"
                  placeholder="Optional review note…"
                  value={asBuiltNote}
                  onChange={(e) => setAsBuiltNote(e.target.value)}
                  style={{ minWidth: 160 }}
                />
                <BusyButton
                  type="button"
                  className="btn sm primary"
                  busy={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const updated = await api(`/api/permits/${permit.id}/as-built/review`, {
                        method: 'POST',
                        body: JSON.stringify({ action: 'approve', notes: asBuiltNote.trim() }),
                      });
                      setAsBuiltNote('');
                      onUpdated(updated);
                      showToast('As-Built approved', 'ok');
                    } catch (err) {
                      showToast(err.message, 'error');
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Approve As-Built
                </BusyButton>
                <BusyButton
                  type="button"
                  className="btn sm"
                  busy={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const updated = await api(`/api/permits/${permit.id}/as-built/review`, {
                        method: 'POST',
                        body: JSON.stringify({ action: 'request_revisions', notes: asBuiltNote.trim() }),
                      });
                      setAsBuiltNote('');
                      onUpdated(updated);
                      showToast('Revisions requested on As-Built', 'ok');
                    } catch (err) {
                      showToast(err.message, 'error');
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Request Revisions
                </BusyButton>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Permit detail sections" onKeyDown={handleTabListKeyDown}>
        {[
          ['overview', 'Overview & Review'],
          ['planning', 'Planning & Zoning'],
          ['fees', `Fees & Escrow (${(permit.fee_entries || []).length})`],
          ['workflow', isManager ? `Workflow & Messages (${workflow.length + messages.length})` : `Status & Messages (${messages.length})`],
          ...(inspectionsEnabled ? [['inspections', `Inspections (${inspections.length})`]] : []),
          ['documents', `Documents (${docs.length})`],
        ].map(([k, lbl]) => (
          <button role="tab" aria-selected={tab === k} tabIndex={tab === k ? 0 : -1} key={k} type="button" className={`btn sm${tab === k ? ' active' : ''}`} onClick={() => setTab(k)}>
            {lbl}
          </button>
        ))}
      </div>

      <div className="permit-apply-layout">
      <div style={{ minWidth: 0 }}>
      {tab === 'overview' && (
        <div className="card">
          <div className="row" style={{ marginBottom: '.85rem', alignItems: 'flex-start' }}>
            <div style={{ flex: 1, minWidth: '240px' }}>
              <div className="between" style={{ marginBottom: '.4rem' }}>
                <h2 style={{ margin: 0, fontSize: '.95rem' }}>
                  {permit.permit_kind === 'annual_license' ? 'License & Applicant Details' : 'Property & Applicant'}
                </h2>
                {isManager && (
                  <button
                    type="button"
                    className="btn sm"
                    onClick={() => {
                      detailsForm.reset();
                      setEditingDetails(v => !v);
                    }}
                  >
                    {editingDetails ? 'Cancel' : 'Edit Details'}
                  </button>
                )}
              </div>

              {editingDetails && isManager ? (
                <form
                  style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '.55rem' }}
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setDetailsError(null);
                    const changed = detailsForm.changes();
                    if (!Object.keys(changed).length) {
                      setEditingDetails(false);
                      return;
                    }
                    if ('contractor_id' in changed) changed.contractor_id = Number(changed.contractor_id) || 0;
                    setBusy(true);
                    try {
                      const updated = await api(`/api/permits/${permit.id}`, {
                        method: 'PATCH',
                        body: JSON.stringify(changed),
                      });
                      detailsForm.markSaved();
                      showToast(`Saved details for ${permit.permit_number}`, 'ok');
                      setEditingDetails(false);
                      onUpdated(updated);
                    } catch (err) {
                      setDetailsError(err);
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <FormError error={detailsError} fields={{ applicant_name: 'permitdetailworkspace-applicant-name', applicant_email: 'permitdetailworkspace-email', applicant_phone: 'permitdetailworkspace-phone', property_address: 'permitdetailworkspace-permit-permit-kind-annual-li', building_name: 'permitdetailworkspace-permit-permit-kind-annual-li-2', suite_name: 'permitdetailworkspace-permit-permit-kind-annual-li-3', parcel_id: 'permitdetailworkspace-parcel-id', owner_name: 'permitdetailworkspace-owner-name', contractor_id: 'permitdetailworkspace-registered-contractor', contractor_name: 'permitdetailworkspace-contractor-name', contractor_license: 'permitdetailworkspace-contractor-license', estimated_value: 'permitdetailworkspace-estimated-value', project_name: 'permitdetailworkspace-project-name', project_description: 'permitdetailworkspace-permit-permit-kind-annual-li-4' }} />
                  <div className="field">
                    <label htmlFor="permitdetailworkspace-applicant-name">Applicant Name (required)</label>
                    <input id="permitdetailworkspace-applicant-name" required value={details.applicant_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, applicant_name: value })); }} />
                  </div>
                  <div className="row">
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-email">Email</label>
                      <input id="permitdetailworkspace-email" type="email" autoComplete="email" value={details.applicant_email} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, applicant_email: value })); }} />
                    </div>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-phone">Phone</label>
                      <input id="permitdetailworkspace-phone" value={details.applicant_phone} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, applicant_phone: value })); }} />
                    </div>
                  </div>
                  <div className="field">
                    <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li">{permit.permit_kind === 'annual_license' ? 'Location / Rack / Resident Address' : 'Land Address'}</label>
                    <input id="permitdetailworkspace-permit-permit-kind-annual-li" value={details.property_address} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, property_address: value })); }} />
                  </div>
                  <div className="row">
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-2">{permit.permit_kind === 'annual_license' ? 'Beach / Zone' : 'Building Name'}</label>
                      <input id="permitdetailworkspace-permit-permit-kind-annual-li-2" value={details.building_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, building_name: value })); }} />
                    </div>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-3">{permit.permit_kind === 'annual_license' ? 'Rack / Slot / Tag #' : 'Suite / Unit ID'}</label>
                      <input id="permitdetailworkspace-permit-permit-kind-annual-li-3" value={details.suite_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, suite_name: value })); }} />
                    </div>
                  </div>
                  {permit.permit_kind !== 'annual_license' && (
                    <>
                      <div className="row">
                        <div className="field" style={{ flex: 1 }}>
                          <label htmlFor="permitdetailworkspace-parcel-id">Parcel ID</label>
                          <input id="permitdetailworkspace-parcel-id" value={details.parcel_id} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, parcel_id: value })); }} />
                        </div>
                        <div className="field" style={{ flex: 1 }}>
                          <label htmlFor="permitdetailworkspace-owner-name">Owner Name</label>
                          <input id="permitdetailworkspace-owner-name" value={details.owner_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, owner_name: value })); }} />
                        </div>
                      </div>
                      {registeredContractors.length > 0 && (
                        <div className="field">
                          <label htmlFor="permitdetailworkspace-registered-contractor">Registered Contractor</label>
                          <select id="permitdetailworkspace-registered-contractor"
                            value={details.contractor_id}
                            onChange={(e) => {
                              const val = e.target.value;
                              const match = registeredContractors.find((c) => String(c.id) === val);
                              setDetails((d) => ({
                                ...d,
                                contractor_id: val,
                                contractor_name: match ? (match.business_name || d.contractor_name) : d.contractor_name,
                                contractor_license: match ? (match.license_number || d.contractor_license) : d.contractor_license,
                              }));
                            }}
                          >
                            <option value="">— Manual / Unlinked —</option>
                            {registeredContractors.map((c) => (
                              <option key={c.id} value={String(c.id)}>
                                {c.business_name} ({c.license_number})
                              </option>
                            ))}
                          </select>
                        </div>
                      )}
                      <div className="row">
                        <div className="field" style={{ flex: 1 }}>
                          <label htmlFor="permitdetailworkspace-contractor-name">Contractor Name</label>
                          <input id="permitdetailworkspace-contractor-name" value={details.contractor_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, contractor_name: value })); }} />
                        </div>
                        <div className="field" style={{ flex: 1 }}>
                          <label htmlFor="permitdetailworkspace-contractor-license">Contractor License #</label>
                          <input id="permitdetailworkspace-contractor-license" value={details.contractor_license} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, contractor_license: value })); }} />
                        </div>
                      </div>
                      <div className="field">
                        <label htmlFor="permitdetailworkspace-estimated-value">Estimated Value</label>
                        <input id="permitdetailworkspace-estimated-value" value={details.estimated_value} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, estimated_value: value })); }} />
                      </div>
                    </>
                  )}
                  <div className="field">
                    <label htmlFor="permitdetailworkspace-project-name">Project Name</label>
                    <input id="permitdetailworkspace-project-name" value={details.project_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, project_name: value })); }} />
                  </div>
                  <div className="field">
                    <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-4">{permit.permit_kind === 'annual_license' ? 'Vessel / Item Details' : 'Project Description'}</label>
                    <textarea id="permitdetailworkspace-permit-permit-kind-annual-li-4" rows={3} value={details.project_description} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, project_description: value })); }} />
                  </div>
                  <div className="actions">
                    <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Details</BusyButton>
                  </div>
                </form>
              ) : (
                <>
                  <div style={{ fontSize: '.9rem', lineHeight: 1.55 }}>
                    {permit.project_name && <div><strong>Project:</strong> {permit.project_name}</div>}
                    <div><strong>Applicant:</strong> {permit.applicant_name} ({permit.applicant_username || '—'})</div>
                    <div><strong>Contact:</strong> {permit.applicant_email || '—'} · {permit.applicant_phone || '—'}</div>
                    <div><strong>{permit.permit_kind === 'annual_license' ? 'Location:' : 'Location:'}</strong> {permit.property_address || '—'}</div>
                    {(permit.building_name || permit.suite_name) && (
                      <div>
                        <strong>{permit.permit_kind === 'annual_license' ? 'Beach / Rack / Tag:' : 'Building / Unit:'}</strong>{' '}
                        {permit.building_name || '—'} / {permit.suite_name || '—'}
                      </div>
                    )}
                    {permit.permit_kind !== 'annual_license' && (
                      <>
                        <div>
                          <strong>Parcel / Owner:</strong> {permit.parcel_id || '—'} / {permit.owner_name || '—'}
                          {isManager && ['approved', 'issued', 'closed'].includes(permit.status) && !permit.parcel_verified && (
                            <div>
                              <span className="muted">Property not confirmed: the applicant cannot see its survey records.</span>{' '}
                              <button
                                type="button"
                                className="btn sm"
                                disabled={confirmingParcel}
                                onClick={confirmParcel}
                              >
                                {confirmingParcel ? 'Confirming…' : 'Confirm Property'}
                              </button>
                            </div>
                          )}
                          {isManager && (permit.parcel_id || permit.property_address) && (
                            <a
                              href={`/app/properties?parcel=${encodeURIComponent(permit.parcel_id || '')}&address=${encodeURIComponent(permit.property_address || '')}`}
                              style={{ marginLeft: '.5rem', fontSize: '.82rem' }}
                            >
                              Property &amp; Parcel Profile &rarr;
                            </a>
                          )}
                        </div>
                        <div>
                          <strong>Contractor:</strong> {permit.contractor_name || '—'} (Lic: {permit.contractor_license || '—'})
                          {contractorCheck?.matched && (
                            <>
                              <span
                                className={`badge ${contractorCheck.compliant ? 'active' : 'disabled'}`}
                                style={{ marginLeft: '.45rem' }}
                                title={contractorCheck.issues?.join('; ') || 'Compliant'}
                              >
                                {contractorCheck.compliant ? 'Licensed & Insured' : `Compliance Blocked: ${contractorCheck.issues.join('; ')}`}
                              </span>
                              {contractorCheck.contractor?.coi_on_file && (
                                <a
                                  className="badge"
                                  style={{ marginLeft: '.35rem', background: '#eff6ff', color: '#1d4ed8', textDecoration: 'none' }}
                                  href={`/api/permits/contractors/${contractorCheck.contractor.id}/coi/download`}
                                  target="_blank"
                                  rel="noreferrer"
                                  title="View Certificate of Insurance linked from contractor registration"
                                >
                                  COI on File ({contractorCheck.contractor.coi_filename || 'View'})
                                <span className="sr-only"> (opens in new tab)</span></a>
                              )}
                              {isManager && (
                                <a
                                  href="/app/contractors"
                                  style={{ marginLeft: '.45rem', fontSize: '.82rem' }}
                                >
                                  View Registration &rarr;
                                </a>
                              )}
                            </>
                          )}
                        </div>
                        <div><strong>Est. Value:</strong> {permit.estimated_value || '—'}</div>
                      </>
                    )}
                    <div><strong>Submitted:</strong> {formatDate(permit.created_at)}</div>
                    {permit.issued_at && <div><strong>Issued:</strong> {formatDate(permit.issued_at)}</div>}
                    {permit.closed_at && <div><strong>Closed:</strong> {formatDate(permit.closed_at)}</div>}
                  </div>
                  {permit.project_description && (
                    <div style={{ marginTop: '.65rem' }}>
                      <strong>{permit.permit_kind === 'annual_license' ? 'Vessel / Item Details:' : 'Project Description:'}</strong>
                      <p className="muted" style={{ margin: '.25rem 0 0' }}>{permit.project_description}</p>
                    </div>
                  )}
                </>
              )}
            </div>

            <div style={{ flex: 1, minWidth: '260px' }}>
              <h2 style={{ margin: '0 0 .4rem', fontSize: '.95rem' }}>Review &amp; Fee Status</h2>
              {isManager ? (
                <>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setReviewError(null);
                    const changed = review.changes();
                    if (!Object.keys(changed).length) {
                      showToast('No changes to save');
                      return;
                    }
                    setBusy(true);
                    try {
                      const updated = await api(`/api/permits/${permit.id}`, {
                        method: 'PATCH',
                        body: JSON.stringify({
                          ...changed,
                          ...(overrideChecks ? { override_compliance: true, override_gates: true } : {}),
                          ...(overrideUnpaidBalance ? { override_unpaid_balance: true } : {}),
                        }),
                      });
                      review.markSaved();
                      showToast(`Updated ${permit.permit_number}`, 'ok');
                      onUpdated(updated);
                    } catch (err) {
                      setReviewError(err);
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <FormError error={reviewError} />
                  <div className="row" style={{ marginBottom: '.6rem' }}>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-status">Status</label>
                      <select id="permitdetailworkspace-status" name="status" value={status} onChange={setReview('status')}>
                        {permit.status === 'draft' && <option value="draft">Draft</option>}
                        <option value="submitted">Submitted</option>
                        <option value="under_review">Under Review</option>
                        <option value="needs_info">Needs Info</option>
                        <option value="approved">Approved</option>
                        <option value="issued">Issued</option>
                        <option value="denied">Denied</option>
                        <option value="closed">Closed</option>
                      </select>
                    </div>
                    <div className="field" style={{ flex: 1 }}>
                      <span style={{ fontWeight: 600, fontSize: '.86rem' }}>Active Reviewers</span>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '.4rem', flexWrap: 'wrap', paddingTop: '.25rem' }}>
                        {outstandingTags.length > 0 ? outstandingTags.map((t) => (
                          <span key={t.id} className="badge" style={{ background: '#dbeafe', color: '#1e40af', fontWeight: 600 }}>
                            {t.label}
                          </span>
                        )) : (
                          <span className="muted" style={{ fontSize: '.85rem' }}>
                            {permit.assigned_to || 'Unassigned'}
                          </span>
                        )}
                        <button
                          type="button"
                          className="btn sm"
                          onClick={() => setSendReviewOpen(true)}
                        >
                          + Add Reviewer
                        </button>
                      </div>
                    </div>
                  </div>
                  <div className="row" style={{ marginBottom: '.6rem' }}>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-assessed-fee">Assessed Fee</label>
                      <input id="permitdetailworkspace-assessed-fee" placeholder="e.g. $150.00" name="fee_amount" value={fee} onChange={setReview('fee_amount')} aria-describedby="permitdetailworkspace-assessed-fee-hint" />
                      <span id="permitdetailworkspace-assessed-fee-hint" className="muted" style={{ fontSize: '.78rem' }}>Sets the total fee. Changes to itemized fees are recorded as adjustments.</span>
                    </div>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-payment-status">Payment Status</label>
                      <select id="permitdetailworkspace-payment-status" name="payment_status" value={payStatus} onChange={setReview('payment_status')}>
                        <option value="unpaid">Unpaid</option>
                        <option value="paid">Paid</option>
                        <option value="waived">Waived</option>
                      </select>
                    </div>
                  </div>
                  <div className="row" style={{ marginBottom: '.6rem' }}>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-expiration-date-optional">Expiration Date (optional)</label>
                      <input id="permitdetailworkspace-expiration-date-optional" type="date" name="expires_at" value={expiresAt} onChange={setReview('expires_at')} />
                    </div>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="permitdetailworkspace-assessment-final-date">Assessment Final Date</label>
                      <input id="permitdetailworkspace-assessment-final-date" type="date" value={finalDate} onChange={setReview('assessment_final_date')} />
                      <span className="muted" style={{ fontSize: '.78rem' }}>Sets the tax year for the property improvement.</span>
                    </div>
                  </div>
                  <div className="field" style={{ marginBottom: '.65rem' }}>
                    <label htmlFor="permitdetailworkspace-review-notes-visible-to-appl">Review Notes (visible to applicant)</label>
                    <textarea id="permitdetailworkspace-review-notes-visible-to-appl" rows={3} name="review_notes" value={notes} onChange={setReview('review_notes')} />
                  </div>
                  {issuanceIssues.length > 0 && (
                    <div
                      role="alert"
                      style={{
                        background: '#fffbeb',
                        border: '1px solid #f59e0b',
                        color: '#92400e',
                        borderRadius: '6px',
                        padding: '.55rem .75rem',
                        fontSize: '.84rem',
                        marginBottom: '.65rem',
                      }}
                    >
                      <strong>Issuance Readiness Check:</strong>
                      <ul style={{ margin: '.3rem 0 .45rem 1.1rem', padding: 0 }}>
                        {issuanceIssues.map((iss, idx) => <li key={idx}>{iss}</li>)}
                      </ul>
                      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontWeight: 600 }}>
                        <input
                          type="checkbox"
                          style={{ width: 'auto' }}
                          checked={overrideChecks}
                          onChange={(e) => setOverrideChecks(e.target.checked)}
                        />
                        <span>Override readiness &amp; compliance checks and issue anyway</span>
                      </label>
                    </div>
                  )}
                  {status === 'closed' && Number((permit.fee_summary || {}).balance_due_cents || 0) > 0 && (
                    <div
                      role="alert"
                      style={{
                        background: '#fffbeb',
                        border: '1px solid #f59e0b',
                        color: '#92400e',
                        borderRadius: '6px',
                        padding: '.55rem .75rem',
                        fontSize: '.84rem',
                        marginBottom: '.65rem',
                      }}
                    >
                      <strong>Unpaid Balance Warning:</strong>{' '}
                      Balance due of {formatMoney(Number((permit.fee_summary || {}).balance_due_cents || 0) / 100)} remains unpaid.
                      <div style={{ marginTop: '.35rem' }}>
                        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontWeight: 600 }}>
                          <input
                            type="checkbox"
                            style={{ width: 'auto' }}
                            checked={overrideUnpaidBalance}
                            onChange={(e) => setOverrideUnpaidBalance(e.target.checked)}
                          />
                          <span>Override unpaid balance and close permit anyway</span>
                        </label>
                      </div>
                    </div>
                  )}
                  <BusyButton
                    type="submit"
                    className="btn primary"
                    title={status === 'closed' && permit.requires_as_built && permit.as_built_status !== 'approved' ? 'Waiting on approved As-Built drawing.' : undefined}
                    busy={
                      busy
                      || (issuanceIssues.length > 0 && !overrideChecks)
                      || (status === 'closed' && Number((permit.fee_summary || {}).balance_due_cents || 0) > 0 && !overrideUnpaidBalance)
                      || (status === 'closed' && permit.requires_as_built && permit.as_built_status !== 'approved')
                    }
                  >
                    Save Review
                  </BusyButton>
                </form>
                <details open={watcherIds.length > 0} style={{ marginTop: '.9rem', paddingTop: '.85rem', borderTop: '1px solid #e2e8f0' }}>
                  <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: '.9rem', marginBottom: '.25rem' }}>
                    Watchers (Per-Permit Email Notifications{watcherIds.length > 0 ? ` · ${watcherIds.length}` : ''})
                  </summary>
                  <div className="muted" style={{ fontSize: '.8rem', marginBottom: '.5rem' }}>
                    Watched staff receive an email with what changed and a link to this permit on updates or document uploads.
                  </div>
                  {staffUsers.filter((u) => u.email).length === 0 ? (
                    <div className="muted" style={{ fontSize: '.82rem' }}>No active staff users with email addresses configured.</div>
                  ) : (
                    <>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem .85rem', marginBottom: '.55rem' }}>
                        {staffUsers.filter((u) => u.email).map((u) => {
                          const checked = watcherIds.includes(u.id);
                          return (
                            <label key={u.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', fontSize: '.84rem', cursor: 'pointer' }}>
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => watchers.setForm((prev) => ({
                                  ids: checked ? prev.ids.filter((id) => id !== u.id) : [...prev.ids, u.id],
                                }))}
                              />
                              <span>{u.username}</span>
                              {(u.title || u.role) && <span className="muted" style={{ fontSize: '.76rem' }}>({u.title || u.role})</span>}
                            </label>
                          );
                        })}
                      </div>
                      <BusyButton
                        type="button"
                        className="btn sm"
                        busy={watchersBusy}
                        onClick={async () => {
                          setWatchersBusy(true);
                          try {
                            const updated = await api(`/api/permits/${permit.id}/watchers`, {
                              method: 'PUT',
                              body: JSON.stringify({ user_ids: watcherIds }),
                            });
                            watchers.markSaved();
                            showToast('Permit watchers updated', 'ok');
                            onUpdated(updated);
                          } catch (err) {
                            showToast(err.message, 'error');
                          } finally {
                            setWatchersBusy(false);
                          }
                        }}
                      >
                        {watchersBusy ? 'Saving…' : 'Save Watchers'}
                      </BusyButton>
                    </>
                  )}
                </details>
                </>
              ) : (
                <div style={{ fontSize: '.9rem', lineHeight: 1.6 }}>
                  <div><strong>Status:</strong> {formatStatusLabel(permit.status)}</div>
                  <div><strong>Fee:</strong> {permit.fee_amount || 'TBD'} ({formatStatusLabel(permit.payment_status)})</div>
                  {paymentsEnabled && amountDue && (
                    <div style={{ margin: '.45rem 0' }}>
                      <BusyButton
                        type="button"
                        className="btn sm primary"
                        busy={busy}
                        onClick={startPermitCheckout}
                      >
                        Pay Fee Online ({amountDue})
                      </BusyButton>
                    </div>
                  )}
                  {!paymentsEnabled && externalPayUrl && amountDue && (
                    <div style={{ margin: '.45rem 0' }}>
                      <a
                        className="btn sm primary"
                        href={buildPermitPaymentUrl(externalPayUrl, permit)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Pay Fee Online ({amountDue})
                      <span className="sr-only"> (opens in new tab)</span></a>
                    </div>
                  )}
                  {permit.expires_at && (() => {
                    const exp = permitExpiryInfo(permit.expires_at);
                    return (
                      <div>
                        <strong>Expires:</strong>{' '}
                        {exp && exp.cls !== 'muted'
                          ? <span className={exp.cls}>{exp.label}</span>
                          : permit.expires_at}
                      </div>
                    );
                  })()}
                  {permit.review_notes && (
                    <div style={{ marginTop: '.5rem', padding: '.5rem .65rem', background: '#fffbeb', border: '1px solid #fde68a', borderRadius: '6px' }}>
                      <strong>Staff Notes:</strong> {permit.review_notes}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>

          {isManager && aiState.enabled && (aiState.checks?.completeness !== false || aiState.checks?.code_check !== false || aiState.reviews.length > 0) && (
            <div style={{ marginTop: '1.25rem', borderTop: '1px solid #e2e8f0', paddingTop: '1rem' }}>
              <div className="between" style={{ marginBottom: '.5rem', flexWrap: 'wrap', gap: '.5rem' }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: '1rem' }}>AI Permit Review (On-Demand)</h2>
                  <div className="muted" style={{ fontSize: '.8rem', marginTop: '.15rem' }}>
                    Advisory only — AI may make mistakes or omit details. Always verify findings against the City Code.
                  </div>
                </div>
                <div className="actions">
                  {aiState.checks?.completeness !== false && (
                  <BusyButton
                    type="button"
                    className="btn sm"
                    busy={!!aiBusy || !aiState.configured || !!aiState.up_to_date?.completeness}
                    onClick={() => runAiEvaluation('completeness')}
                    title={
                      !aiState.configured
                        ? 'Add an AI key under Email & Integrations first'
                        : aiState.up_to_date?.completeness
                          ? 'Permit has not changed since the last completeness check'
                          : 'Run AI completeness check and save to this permit'
                    }
                  >
                    {aiBusy === 'completeness'
                      ? 'Evaluating…'
                      : aiState.up_to_date?.completeness
                        ? 'Completeness Check (Up to Date)'
                        : 'Run Completeness Check'}
                  </BusyButton>
                  )}
                  {aiState.checks?.code_check !== false && (
                  <BusyButton
                    type="button"
                    className="btn sm"
                    busy={!!aiBusy || !aiState.configured || !!aiState.up_to_date?.code_check}
                    onClick={() => runAiEvaluation('code_check')}
                    title={
                      !aiState.configured
                        ? 'Add an AI key under Email & Integrations first'
                        : aiState.up_to_date?.code_check
                          ? 'Permit has not changed since the last City Code check'
                          : 'Evaluate substantive City Code compliance and save to this permit'
                    }
                  >
                    {aiBusy === 'code_check'
                      ? 'Evaluating…'
                      : aiState.up_to_date?.code_check
                        ? 'City Code Check (Up to Date)'
                        : 'Run City Code Check'}
                  </BusyButton>
                  )}
                </div>
              </div>
              {aiError && (
                <div
                  role="alert"
                  style={{
                    background: '#fef2f2',
                    border: '1px solid #fecaca',
                    color: '#991b1b',
                    borderRadius: '6px',
                    padding: '.5rem .75rem',
                    fontSize: '.85rem',
                    marginBottom: '.6rem',
                  }}
                >
                  {aiError}
                </div>
              )}
              {aiState.reviews.length === 0 ? (
                <div className="muted" style={{ fontSize: '.85rem' }}>
                  No AI evaluations saved on this permit yet. Click a button above to run one.
                </div>
              ) : (
                <div style={{ display: 'grid', gap: '.65rem', marginTop: '.6rem' }}>
                  {aiState.reviews.map((rev) => (
                    <div
                      key={rev.id}
                      style={{
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                        borderRadius: '8px',
                        padding: '.75rem .9rem',
                        fontSize: '.88rem',
                      }}
                    >
                      <div className="between" style={{ marginBottom: '.4rem', flexWrap: 'wrap', gap: '.4rem' }}>
                        <span className="badge" style={{ background: '#f5f3ff', color: '#6d28d9' }}>
                          {rev.check_type === 'completeness' ? 'Completeness Check' : 'City Code Check'}
                        </span>
                        <span className="muted" style={{ fontSize: '.78rem' }}>
                          {formatDate(rev.created_at)} · by {rev.created_by || 'staff'}{rev.model ? ` · ${rev.model}` : ''}
                        </span>
                      </div>
                      <Suspense fallback={<LoadingSkeleton variant="table" label="Loading report…" />}>
                        <MarkdownMessage text={rev.report} />
                      </Suspense>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {(customFieldDefs.length > 0 || Object.keys(customData || {}).length > 0) && (
            <div style={{ marginTop: '1.25rem', borderTop: '1px solid #e2e8f0', paddingTop: '1rem' }}>
              <div className="between" style={{ marginBottom: '.65rem' }}>
                <h2 style={{ margin: 0, fontSize: '1rem' }}>Supplemental Application Form</h2>
                {isManager && (
                  <BusyButton
                    type="button"
                    className="btn sm primary"
                    busy={busy}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        const updated = await api(`/api/permits/${permit.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ custom_data: customData }),
                        });
                        customForm.markSaved();
                        onUpdated?.(updated);
                        showToast('Application form responses saved', 'ok');
                      } catch (err) {
                        showToast(err.message, 'error');
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    Save Form Responses
                  </BusyButton>
                )}
              </div>
              <CustomFieldsRenderer
                fields={
                  customFieldDefs.length > 0
                    ? customFieldDefs
                    : Object.keys(customData).map((k) => ({
                        key: k,
                        label: k.replace(/_/g, ' '),
                        type: typeof customData[k] === 'object' && customData[k] !== null && 'answer' in customData[k] ? 'yes_no_explain' : 'text',
                      }))
                }
                value={customData}
                onChange={setCustomData}
                readOnly={!isManager}
              />
            </div>
          )}

          <details open={(permit.linked_permits || []).length > 0} style={{ marginTop: '1.25rem', borderTop: '1px solid #e2e8f0', paddingTop: '1rem' }}>
            <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '1rem', marginBottom: '.5rem' }}>
              Linked &amp; Prerequisite Permits ({(permit.linked_permits || []).length})
            </summary>
            {(permit.linked_permits || []).length === 0 ? (
              <p className="muted" style={{ margin: '0 0 .65rem', fontSize: '.88rem' }}>
                No linked permits yet. Link a prerequisite (e.g., Variance) or a follow-up permit for this project.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem', marginBottom: '.75rem' }}>
                {(permit.linked_permits || []).map((lp) => {
                  const dirLabel = lp.direction === 'prerequisite'
                    ? 'Prerequisite (Must Approve First)'
                    : lp.direction === 'enables'
                      ? 'Enables Follow-Up Permit'
                      : 'Related Project Permit';
                  return (
                    <div
                      key={lp.link_id}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: '.5rem',
                        padding: '.45rem .65rem',
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                        borderRadius: 6,
                        fontSize: '.86rem',
                      }}
                    >
                      <div>
                        <span className="badge neutral" style={{ marginRight: '.4rem' }}>{dirLabel}</span>
                        <strong>{lp.permit_number}</strong> — {lp.permit_type_name} ({lp.permit_use_name}){' '}
                        <StatusBadge status={lp.status} />
                        {lp.project_name && <span className="muted"> · {lp.project_name}</span>}
                      </div>
                      <BusyButton
                        type="button"
                        className="btn sm danger"
                        busy={busy}
                        aria-label={`Unlink permit ${lp.permit_number}`}
                        onClick={async () => {
                          if (!(await confirmAction({ message: `Remove the link to ${lp.permit_number}?`, confirmLabel: 'Unlink', danger: true }))) return;
                          setBusy(true);
                          try {
                            const updated = await api(`/api/permits/${permit.id}/links/${lp.link_id}`, { method: 'DELETE' });
                            onUpdated?.(updated);
                            showToast('Link removed', 'ok');
                          } catch (err) {
                            showToast(err.message, 'error');
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        Unlink
                      </BusyButton>
                    </div>
                  );
                })}
              </div>
            )}

            <form
              className="row"
              style={{ alignItems: 'flex-end', gap: '.5rem' }}
              onSubmit={async (e) => {
                e.preventDefault();
                setLinkError(null);
                if (!linkTargetId) return;
                setBusy(true);
                try {
                  const updated = await api(`/api/permits/${permit.id}/links`, {
                    method: 'POST',
                    body: JSON.stringify({
                      related_permit_id: Number(linkTargetId),
                      relationship: linkRel,
                    }),
                  });
                  setLinkTargetId('');
                  onUpdated?.(updated);
                  showToast('Permits linked', 'ok');
                } catch (err) {
                  setLinkError(err);
                } finally {
                  setBusy(false);
                }
              }}
            >
              <FormError error={linkError} />
              <div className="field" style={{ flex: '1 1 340px', minWidth: 0 }}>
                <label htmlFor="permitdetailworkspace-relationship">Relationship</label>
                <select id="permitdetailworkspace-relationship" name="relationship" value={linkRel} onChange={(e) => setLinkRel(e.target.value)}>
                  <option value="enabled_by">Requires Prerequisite Permit (e.g. Variance)</option>
                  <option value="enables">Enables Follow-Up Permit (e.g. Building Permit)</option>
                  <option value="related">Related Project Permit</option>
                </select>
              </div>
              <div className="field" style={{ flex: '1 1 260px', minWidth: 0 }}>
                <label htmlFor="permitdetailworkspace-select-permit">Select Permit</label>
                <select id="permitdetailworkspace-select-permit" name="related_permit_id" value={linkTargetId} onChange={(e) => setLinkTargetId(e.target.value)}>
                  <option value="">Choose a permit...</option>
                  {linkCandidates.map((c) => (
                    <option key={c.id} value={String(c.id)}>
                      {c.permit_number} — {c.permit_type_name} ({formatStatusLabel(c.status)}){c.property_address ? ` @ ${c.property_address}` : ''}
                    </option>
                  ))}
                </select>
              </div>
              <BusyButton type="submit" className="btn sm primary" busy={busy || !linkTargetId}>
                + Link Permit
              </BusyButton>
            </form>
          </details>
        </div>
      )}

      {tab === 'planning' && <PermitPlanningTab permit={permit} isManager={isManager} onUpdated={onUpdated} />}

      {tab === 'fees' && <PermitFeesTab permit={permit} isManager={isManager} onUpdated={onUpdated} />}

      {tab === 'workflow' && (
        <PermitWorkflowTab
          permit={permit}
          isManager={isManager}
          staffUsers={staffUsers}
          onUpdated={onUpdated}
        />
      )}

      {inspectionsEnabled && tab === 'inspections' && <PermitInspectionsTab permit={permit} isManager={isManager} onUpdated={onUpdated} />}

      {tab === 'documents' && <PermitDocumentsTab permit={permit} me={me} isManager={isManager} onUpdated={onUpdated} />}
      </div>

      <aside className="card permit-summary-card" aria-label="Permit Summary" style={{ background: '#f8fafc', marginBottom: 0 }}>
        <h2 style={{ margin: '0 0 .75rem', fontSize: '1.02rem' }}>Permit Summary</h2>
        <dl style={{ margin: 0, display: 'grid', gap: '.6rem', fontSize: '.9rem' }}>
          <div>
            <dt className="muted" style={{ fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Status</dt>
            <dd style={{ margin: '.15rem 0 0' }}><StatusBadge status={permit.status} /></dd>
          </div>
          <div>
            <dt className="muted" style={{ fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Applicant</dt>
            <dd style={{ margin: '.15rem 0 0', fontWeight: 600 }}>{permit.applicant_name || '—'}</dd>
          </div>
          <div>
            <dt className="muted" style={{ fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Permit #</dt>
            <dd style={{ margin: '.15rem 0 0', fontWeight: 600 }}>{permit.permit_number || `#${permit.id}`}</dd>
          </div>
          {permit.parcel_id && (
            <div>
              <dt className="muted" style={{ fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Parcel</dt>
              <dd style={{ margin: '.15rem 0 0' }}>{permit.parcel_id}</dd>
            </div>
          )}
          <div>
            <dt className="muted" style={{ fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Fee Balance</dt>
            <dd style={{ margin: '.15rem 0 0', fontWeight: 700, color: Number(permit.fee_summary?.balance_due_cents || 0) > 0 ? '#b91c1c' : '#065f46' }}>
              ${(Number(permit.fee_summary?.balance_due_cents || 0) / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </dd>
          </div>
          {inspectionsEnabled && (
            <div>
              <dt className="muted" style={{ fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>Inspections</dt>
              <dd style={{ margin: '.15rem 0 0' }}>{inspections.length} recorded</dd>
            </div>
          )}
          {permit.requires_as_built && (
            <div>
              <dt className="muted" style={{ fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.04em' }}>As-Built Drawing</dt>
              <dd style={{ margin: '.15rem 0 0' }}>
                {permit.as_built_status && permit.as_built_status !== 'not_required'
                  ? permit.as_built_status.replace('_', ' ')
                  : 'Required at final'}
              </dd>
            </div>
          )}
        </dl>
      </aside>
      </div>
    </div>
  );
}
