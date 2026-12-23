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

import React, { useState } from 'react';
import { useFeature } from '../../../core/features.js';
import { api, formatDateOnly } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useRecordForm } from '../useRecordForm.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';

function buildPlanForm(permit) {
  return {
    complete_date: permit.planning_data?.complete_date || '',
    extended_60_days: Boolean(permit.planning_data?.extended_60_days),
    extension_notice_date: permit.planning_data?.extension_notice_date || '',
    zoning_district: permit.planning_data?.zoning_district || '',
    neighbor_notice_sent_date: permit.planning_data?.neighbor_notice_sent_date || '',
    planning_commission_date: permit.planning_data?.planning_commission_date || '',
    public_hearing_date: permit.planning_data?.public_hearing_date || '',
    council_hearing_date: permit.planning_data?.council_hearing_date || '',
    conditions_of_approval: permit.planning_data?.conditions_of_approval || '',
    abutting_owners: Array.isArray(permit.planning_data?.abutting_owners) ? permit.planning_data.abutting_owners : [],
  };
}

export default function PermitPlanningTab({ permit, isManager, onUpdated }) {
  const plan = useRecordForm(permit.id, buildPlanForm(permit));
  const { form: planForm, setForm: setPlanForm } = plan;
  const [planError, setPlanError] = useState(null);
  const [newAbutting, setNewAbutting] = useState({ name: '', address: '', parcel_id: '' });
  const [busy, setBusy] = useState(false);
  const showToast = useToast();
  const backlogOn = useFeature('agendas', 'backlog');

  const sc = permit.statutory_clock || {};
  const badgeBg = sc.urgency === 'overdue' ? 'var(--c-red-50)' : (sc.urgency === 'warning' ? 'var(--c-amber-50)' : (sc.urgency === 'completed' || sc.urgency === 'ok' ? 'var(--c-green-50)' : 'var(--c-slate-50)'));
  const badgeBorder = sc.urgency === 'overdue' ? 'var(--c-red-300)' : (sc.urgency === 'warning' ? 'var(--c-amber-300)' : 'var(--c-slate-300)');

  return (
    <div className="card">
      <div className="between u-margin-bottom-0p85rem u-flex-wrap-wrap u-gap-0p5rem">
        <h2 className="u-margin-0">Planning &amp; Zoning Case Tracking</h2>
        {isManager && backlogOn && (
          <BusyButton
            type="button"
            className="btn sm"
            busy={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const updated = await api(`/api/permits/${permit.id}/push-to-agenda`, { method: 'POST' });
                onUpdated(updated);
                showToast('Hearing item added to Agenda Backlog', 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              } finally {
                setBusy(false);
              }
            }}
          >
            {permit.planning_data?.agenda_backlog_id
              ? `In Agenda Backlog (#${permit.planning_data.agenda_backlog_id}) — Push Again`
              : 'Send Hearing to Agenda Backlog'}
          </BusyButton>
        )}
      </div>

      <div style={{ padding: '.75rem 1rem', borderRadius: 8, border: `1px solid ${badgeBorder}`, background: badgeBg, marginBottom: '1rem' }}>
        <strong>Statutory Review Clock: </strong>
        {!sc.started ? (
          <span className="muted">
            {isManager
              ? 'Not started — set the Application Complete Date below to start the 60-day statutory review clock.'
              : 'Not started — city staff will start the 60-day statutory review clock once the application is marked complete.'}
          </span>
        ) : (
          <span>
            <strong>{sc.statutory_days}-Day Rule</strong> · Due <strong>{formatDateOnly(sc.deadline_date)}</strong> ·{' '}
            {sc.urgency === 'completed'
              ? 'Decision Completed'
              : sc.days_remaining < 0
                ? <span className="u-color-red-700 u-font-weight-700">OVERDUE by {Math.abs(sc.days_remaining)} day(s)</span>
                : `${sc.days_remaining} day(s) remaining`}
          </span>
        )}
      </div>

      {isManager ? (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setPlanError(null);
            setBusy(true);
            try {
              const updated = await api(`/api/permits/${permit.id}`, {
                method: 'PATCH',
                body: JSON.stringify({
                  planning_data: {
                    ...planForm,
                    agenda_backlog_id: permit.planning_data?.agenda_backlog_id || undefined,
                  },
                }),
              });
              plan.markSaved();
              onUpdated(updated);
              showToast('Planning & Zoning details saved', 'ok');
            } catch (err) {
              setPlanError(err);
            } finally {
              setBusy(false);
            }
          }}
        >
          <FormError error={planError} fields={{ complete_date: 'permitplanningtab-application-complete-date-st', zoning_district: 'permitplanningtab-zoning-district', neighbor_notice_sent_date: 'permitplanningtab-abutting-neighbor-notice-sen', planning_commission_date: 'permitplanningtab-planning-commission-date', public_hearing_date: 'permitplanningtab-public-hearing-date', council_hearing_date: 'permitplanningtab-city-council-action-date', extension_notice_date: 'permitplanningtab-extension-notice-date', conditions_of_approval: 'permitplanningtab-conditions-of-approval-findi', name: 'permitplanningtab-owner-name', address: 'permitplanningtab-mailing-address', parcel_id: 'permitplanningtab-parcel-id' }} />
          <div className="row u-margin-bottom-0p75rem">
            <div className="field u-flex-1 u-min-width-160px">
              <label htmlFor="permitplanningtab-application-complete-date-st">Application Complete Date (Starts 60-Day Clock)</label>
              <input id="permitplanningtab-application-complete-date-st" type="date" value={planForm.complete_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, complete_date: value })); }} />
            </div>
            <div className="field u-flex-1 u-min-width-180px">
              <label htmlFor="permitplanningtab-zoning-district">Zoning District</label>
              <input id="permitplanningtab-zoning-district" placeholder="e.g. R-1 Shoreland Residential" value={planForm.zoning_district} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, zoning_district: value })); }} />
            </div>
            <div className="field u-flex-1 u-min-width-160px">
              <label htmlFor="permitplanningtab-abutting-neighbor-notice-sen">Abutting Neighbor Notice Sent</label>
              <input id="permitplanningtab-abutting-neighbor-notice-sen" type="date" value={planForm.neighbor_notice_sent_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, neighbor_notice_sent_date: value })); }} />
            </div>
          </div>

          <div className="row u-margin-bottom-0p75rem">
            <div className="field u-flex-1 u-min-width-160px">
              <label htmlFor="permitplanningtab-planning-commission-date">Planning Commission Date</label>
              <input id="permitplanningtab-planning-commission-date" type="date" value={planForm.planning_commission_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, planning_commission_date: value })); }} />
            </div>
            <div className="field u-flex-1 u-min-width-160px">
              <label htmlFor="permitplanningtab-public-hearing-date">Public Hearing Date</label>
              <input id="permitplanningtab-public-hearing-date" type="date" value={planForm.public_hearing_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, public_hearing_date: value })); }} />
            </div>
            <div className="field u-flex-1 u-min-width-160px">
              <label htmlFor="permitplanningtab-city-council-action-date">City Council Action Date</label>
              <input id="permitplanningtab-city-council-action-date" type="date" value={planForm.council_hearing_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, council_hearing_date: value })); }} />
            </div>
          </div>

          <div className="u-display-flex u-gap-1rem u-align-items-center u-flex-wrap-wrap u-margin-bottom-0p75rem">
            <label className="u-display-inline-flex u-align-items-center u-gap-0p4rem u-cursor-pointer u-font-size-0p9rem">
              <input
                type="checkbox"
                className="u-width-auto u-flex-shrink-0"
                checked={planForm.extended_60_days}
                onChange={(e) => { const { checked } = e.target; setPlanForm((f) => ({ ...f, extended_60_days: checked })); }}
              />
              <span>60-Day Statutory Extension Notice Sent (120-Day Total)</span>
            </label>
            {planForm.extended_60_days && (
              <div className="field u-width-170px">
                <label htmlFor="permitplanningtab-extension-notice-date">Extension Notice Date</label>
                <input id="permitplanningtab-extension-notice-date" type="date" value={planForm.extension_notice_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, extension_notice_date: value })); }} />
              </div>
            )}
          </div>

          <div className="field u-margin-bottom-0p75rem">
            <label htmlFor="permitplanningtab-conditions-of-approval-findi">Conditions of Approval / Findings</label>
            <textarea id="permitplanningtab-conditions-of-approval-findi"
              rows={3}
              placeholder="Record conditions attached to Variance, CUP, or Site Plan approval..."
              value={planForm.conditions_of_approval}
              onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, conditions_of_approval: value })); }}
            />
          </div>

          <div className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p75rem u-margin-bottom-0p85rem u-background-slate-50">
            <div className="between u-margin-bottom-0p5rem u-flex-wrap-wrap u-gap-0p4rem">
              <strong className="u-font-size-0p9rem">Abutting Property Owners ({(planForm.abutting_owners || []).length})</strong>
              {(permit.planning_data?.abutting_owners || []).length > 0 && (
                <a className="btn sm" href={`/api/permits/${permit.id}/neighbor-notices-pdf`} target="_blank" rel="noreferrer">
                  Download Neighbor Notice Letters PDF
                <span className="sr-only"> (opens in new tab)</span></a>
              )}
            </div>
            {(planForm.abutting_owners || []).length > 0 && (
              <div className="u-display-flex u-flex-direction-column u-gap-0p3rem u-margin-bottom-0p5rem">
                {planForm.abutting_owners.map((ow, idx) => (
                  <div key={idx} className="between" style={{ fontSize: '.84rem', background: 'var(--c-white)', padding: '.3rem .55rem', borderRadius: 4, border: '1px solid var(--c-slate-200)' }}>
                    <span><strong>{ow.name || 'Owner'}</strong> · {ow.address} {ow.parcel_id ? `(${ow.parcel_id})` : ''}</span>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove abutting owner ${ow.name || ow.address || idx + 1}`}
                      onClick={() => setPlanForm((f) => ({ ...f, abutting_owners: f.abutting_owners.filter((_, j) => j !== idx) }))}
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            )}
            <div className="row u-gap-0p4rem u-align-items-flex-end">
              <div className="field u-flex-1 u-min-width-130px">
                <label htmlFor="permitplanningtab-owner-name">Owner Name</label>
                <input id="permitplanningtab-owner-name" placeholder="Neighbor name" value={newAbutting.name} onChange={(e) => { const { value } = e.target; setNewAbutting((a) => ({ ...a, name: value })); }} />
              </div>
              <div className="field u-flex-2 u-min-width-160px">
                <label htmlFor="permitplanningtab-mailing-address">Mailing Address</label>
                <input id="permitplanningtab-mailing-address" placeholder="Street, City, State ZIP" value={newAbutting.address} onChange={(e) => { const { value } = e.target; setNewAbutting((a) => ({ ...a, address: value })); }} />
              </div>
              <div className="field u-flex-1 u-min-width-110px">
                <label htmlFor="permitplanningtab-parcel-id">Parcel ID</label>
                <input id="permitplanningtab-parcel-id" placeholder="Optional" value={newAbutting.parcel_id} onChange={(e) => { const { value } = e.target; setNewAbutting((a) => ({ ...a, parcel_id: value })); }} />
              </div>
              <button
                type="button"
                className="btn sm"
                onClick={() => {
                  if (!newAbutting.name.trim() && !newAbutting.address.trim()) return;
                  setPlanForm((f) => ({ ...f, abutting_owners: [...(f.abutting_owners || []), { ...newAbutting }] }));
                  setNewAbutting({ name: '', address: '', parcel_id: '' });
                }}
              >
                + Add Neighbor
              </button>
            </div>
          </div>

          <BusyButton type="submit" className="btn primary" busy={busy}>Save Planning &amp; Zoning</BusyButton>
        </form>
      ) : (
        <div className="u-font-size-0p9rem u-line-height-1p6">
          <div><strong>Zoning District:</strong> {planForm.zoning_district || '—'}</div>
          <div><strong>Application Complete Date:</strong> {formatDateOnly(planForm.complete_date, '—')}</div>
          <div><strong>Planning Commission Date:</strong> {formatDateOnly(planForm.planning_commission_date, '—')}</div>
          <div><strong>Public Hearing Date:</strong> {formatDateOnly(planForm.public_hearing_date, '—')}</div>
          <div><strong>City Council Date:</strong> {formatDateOnly(planForm.council_hearing_date, '—')}</div>
          {planForm.conditions_of_approval && (
            <div className="u-margin-top-0p5rem">
              <strong>Conditions of Approval:</strong>
              <p className="muted u-margin-0p25rem-0-0">{planForm.conditions_of_approval}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
