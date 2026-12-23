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
import { useRecordForm } from '../../../core/recordForm.js';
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
  const badgeBg = sc.urgency === 'overdue' ? '#fef2f2' : (sc.urgency === 'warning' ? '#fffbeb' : (sc.urgency === 'completed' || sc.urgency === 'ok' ? '#f0fdf4' : '#f8fafc'));
  const badgeBorder = sc.urgency === 'overdue' ? '#fca5a5' : (sc.urgency === 'warning' ? '#fcd34d' : '#cbd5e1');

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h2 style={{ margin: 0 }}>Planning &amp; Zoning Case Tracking</h2>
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
                ? <span style={{ color: '#b91c1c', fontWeight: 700 }}>OVERDUE by {Math.abs(sc.days_remaining)} day(s)</span>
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
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="permitplanningtab-application-complete-date-st">Application Complete Date (Starts 60-Day Clock)</label>
              <input id="permitplanningtab-application-complete-date-st" type="date" value={planForm.complete_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, complete_date: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="permitplanningtab-zoning-district">Zoning District</label>
              <input id="permitplanningtab-zoning-district" placeholder="e.g. R-1 Shoreland Residential" value={planForm.zoning_district} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, zoning_district: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="permitplanningtab-abutting-neighbor-notice-sen">Abutting Neighbor Notice Sent</label>
              <input id="permitplanningtab-abutting-neighbor-notice-sen" type="date" value={planForm.neighbor_notice_sent_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, neighbor_notice_sent_date: value })); }} />
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="permitplanningtab-planning-commission-date">Planning Commission Date</label>
              <input id="permitplanningtab-planning-commission-date" type="date" value={planForm.planning_commission_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, planning_commission_date: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="permitplanningtab-public-hearing-date">Public Hearing Date</label>
              <input id="permitplanningtab-public-hearing-date" type="date" value={planForm.public_hearing_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, public_hearing_date: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="permitplanningtab-city-council-action-date">City Council Action Date</label>
              <input id="permitplanningtab-city-council-action-date" type="date" value={planForm.council_hearing_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, council_hearing_date: value })); }} />
            </div>
          </div>

          <div style={{ display: 'flex', gap: '1rem', alignItems: 'center', flexWrap: 'wrap', marginBottom: '.75rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto', flexShrink: 0 }}
                checked={planForm.extended_60_days}
                onChange={(e) => { const { checked } = e.target; setPlanForm((f) => ({ ...f, extended_60_days: checked })); }}
              />
              <span>60-Day Statutory Extension Notice Sent (120-Day Total)</span>
            </label>
            {planForm.extended_60_days && (
              <div className="field" style={{ width: 170 }}>
                <label htmlFor="permitplanningtab-extension-notice-date">Extension Notice Date</label>
                <input id="permitplanningtab-extension-notice-date" type="date" value={planForm.extension_notice_date} onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, extension_notice_date: value })); }} />
              </div>
            )}
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="permitplanningtab-conditions-of-approval-findi">Conditions of Approval / Findings</label>
            <textarea id="permitplanningtab-conditions-of-approval-findi"
              rows={3}
              placeholder="Record conditions attached to Variance, CUP, or Site Plan approval..."
              value={planForm.conditions_of_approval}
              onChange={(e) => { const { value } = e.target; setPlanForm((f) => ({ ...f, conditions_of_approval: value })); }}
            />
          </div>

          <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: '.75rem', marginBottom: '.85rem', background: '#f8fafc' }}>
            <div className="between" style={{ marginBottom: '.5rem', flexWrap: 'wrap', gap: '.4rem' }}>
              <strong style={{ fontSize: '.9rem' }}>Abutting Property Owners ({(planForm.abutting_owners || []).length})</strong>
              {(permit.planning_data?.abutting_owners || []).length > 0 && (
                <a className="btn sm" href={`/api/permits/${permit.id}/neighbor-notices-pdf`} target="_blank" rel="noreferrer">
                  Download Neighbor Notice Letters PDF
                <span className="sr-only"> (opens in new tab)</span></a>
              )}
            </div>
            {(planForm.abutting_owners || []).length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '.3rem', marginBottom: '.5rem' }}>
                {planForm.abutting_owners.map((ow, idx) => (
                  <div key={idx} className="between" style={{ fontSize: '.84rem', background: '#fff', padding: '.3rem .55rem', borderRadius: 4, border: '1px solid #e2e8f0' }}>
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
            <div className="row" style={{ gap: '.4rem', alignItems: 'flex-end' }}>
              <div className="field" style={{ flex: 1, minWidth: 130 }}>
                <label htmlFor="permitplanningtab-owner-name">Owner Name</label>
                <input id="permitplanningtab-owner-name" placeholder="Neighbor name" value={newAbutting.name} onChange={(e) => { const { value } = e.target; setNewAbutting((a) => ({ ...a, name: value })); }} />
              </div>
              <div className="field" style={{ flex: 2, minWidth: 160 }}>
                <label htmlFor="permitplanningtab-mailing-address">Mailing Address</label>
                <input id="permitplanningtab-mailing-address" placeholder="Street, City, State ZIP" value={newAbutting.address} onChange={(e) => { const { value } = e.target; setNewAbutting((a) => ({ ...a, address: value })); }} />
              </div>
              <div className="field" style={{ flex: 1, minWidth: 110 }}>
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
        <div style={{ fontSize: '.9rem', lineHeight: 1.6 }}>
          <div><strong>Zoning District:</strong> {planForm.zoning_district || '—'}</div>
          <div><strong>Application Complete Date:</strong> {formatDateOnly(planForm.complete_date, '—')}</div>
          <div><strong>Planning Commission Date:</strong> {formatDateOnly(planForm.planning_commission_date, '—')}</div>
          <div><strong>Public Hearing Date:</strong> {formatDateOnly(planForm.public_hearing_date, '—')}</div>
          <div><strong>City Council Date:</strong> {formatDateOnly(planForm.council_hearing_date, '—')}</div>
          {planForm.conditions_of_approval && (
            <div style={{ marginTop: '.5rem' }}>
              <strong>Conditions of Approval:</strong>
              <p className="muted" style={{ margin: '.25rem 0 0' }}>{planForm.conditions_of_approval}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
