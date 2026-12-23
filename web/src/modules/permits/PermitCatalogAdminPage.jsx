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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api, formatMoney } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import { centsFromInput, upfrontFeeCents } from './permitFees.js';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { announce } from '../../core/announce.js';
import { useLoad } from '../../core/useLoad.js';

const PERMIT_ADMIN_TABS = ['catalog', 'portal', 'notifications'];

const STANDARD_TIERED_BRACKETS = [
  { max_valuation: 500, base_fee: 29.5, excess_over: 0, rate_per_unit: 0, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 2000, base_fee: 23.5, excess_over: 500, rate_per_unit: 3.05, unit_size: 100, round_up_fraction: true },
  { max_valuation: 25000, base_fee: 69.25, excess_over: 2000, rate_per_unit: 14.0, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 50000, base_fee: 391.25, excess_over: 25000, rate_per_unit: 10.1, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 100000, base_fee: 643.75, excess_over: 50000, rate_per_unit: 7.0, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 500000, base_fee: 993.75, excess_over: 100000, rate_per_unit: 5.6, unit_size: 1000, round_up_fraction: true },
  { max_valuation: 1000000, base_fee: 3233.75, excess_over: 500000, rate_per_unit: 4.75, unit_size: 1000, round_up_fraction: true },
  { max_valuation: null, base_fee: 5608.75, excess_over: 1000000, rate_per_unit: 3.15, unit_size: 1000, round_up_fraction: true },
];

const PERMIT_FIELD_OPTIONS = [
  ['applicant_email', 'Email'],
  ['applicant_phone', 'Phone'],
  ['property_address', 'Address / Location'],
  ['building_name', 'Building / Zone'],
  ['suite_name', 'Suite / Rack #'],
  ['parcel_id', 'Parcel #'],
  ['owner_name', 'Owner'],
  ['contractor_name', 'Contractor'],
  ['contractor_license', 'License #'],
  ['estimated_value', 'Est. Value'],
  ['project_description', 'Description'],
];

const PERMIT_NOTIFICATION_EVENTS = [
  {
    key: 'permits_submitted',
    label: 'New Permit Application Submitted',
    description: 'Sent when an applicant or staff member submits a new permit application or renewal.',
  },
  {
    key: 'permits_updated',
    label: 'Permit Status or Details Updated',
    description: 'Sent when a permit status, reviewer assignment, application details, or review notes are updated.',
  },
  {
    key: 'permits_documents',
    label: 'Documentation Added or Updated',
    description: 'Sent when plans or supporting documents are uploaded, superseded, or removed from a permit.',
  },
  {
    key: 'permits_activity',
    label: 'Inspections, Workflow & Messages',
    description: 'Sent when workflow steps, inspections, messages, or fee ledger entries are added or updated.',
  },
];

const VARIANCE_TEMPLATE_FIELDS = [
  { key: 'legal_description', section: 'E. Legal Description', label: 'Legal Description of Property', type: 'textarea', required: false, help_text: 'Lot, Block, Subdivision, or metes & bounds from deed/survey.' },
  { key: 'city_code_sections', section: 'G. Applicable City Code Sections', label: 'City Code Section(s) from which variance is requested', type: 'text', required: true, help_text: 'List the specific zoning or city code section numbers.' },
  { key: 'variance_request_details', section: 'H. Variance Request', label: 'State how you wish to vary from the City Code', type: 'textarea', required: true, help_text: 'Describe exact dimensions, setbacks, height, or impervious surface relief requested.' },
  { key: 'practical_difficulties_unique', section: 'J. Variance Criteria', label: '1. Are there practical difficulties or particular hardships due to unique circumstances of the property?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'strict_interpretation_hardship', section: 'J. Variance Criteria', label: '2. Would strict interpretation of the Zoning Ordinance deprive the property of reasonable use?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'not_self_created', section: 'J. Variance Criteria', label: '3. Are the unique circumstances NOT created by the landowner?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'no_special_privilege', section: 'J. Variance Criteria', label: '4. Will granting the variance avoid conferring a special privilege denied to neighboring properties?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'essential_character_preserved', section: 'J. Variance Criteria', label: '5. Is the variance in harmony with the Zoning Ordinance and will it preserve the essential character of the locality?', type: 'yes_no_explain', required: true, help_text: '' },
  { key: 'other_gov_permits', section: 'K. Other Governmental Permits', label: 'Are other governmental permits required (DNR, Watershed District, County, State)?', type: 'yes_no_explain', required: false, help_text: '' },
  { key: 'exceeds_25_impervious', section: 'L. Impervious Surface', label: 'Does the proposed project exceed 25% total impervious surface on the lot?', type: 'yes_no_explain', required: false, help_text: '' },
  { key: 'impervious_surface_table', section: 'L. Impervious Surface', label: 'Impervious Surface Breakdown (sq ft)', type: 'impervious_table', required: false, help_text: '', rows: ['Home Footprint', 'Garage', 'Deck / Porch / Patio', 'Driveway / Parking', 'Sidewalks / Walkways', 'Shed / Accessory Structures', 'Pool / Spa', 'Retaining Walls / Other', 'Total Impervious Surface (sq ft)', 'Lot Area / % Impervious'] },
];

function CustomFieldsEditor({ permitType, onSave }) {
  const fields = Array.isArray(permitType.custom_fields) ? permitType.custom_fields : [];
  const [section, setSection] = useState('');
  const [label, setLabel] = useState('');
  const [ftype, setFtype] = useState('text');
  const [req, setReq] = useState(false);
  const [editIdx, setEditIdx] = useState(null);
  const [editDraft, setEditDraft] = useState(null);

  const addField = async () => {
    if (!label.trim()) return;
    const next = [
      ...fields,
      {
        key: label.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || `field_${fields.length + 1}`,
        section: section.trim() || 'Additional Questions',
        label: label.trim(),
        type: ftype,
        required: req,
        help_text: '',
      },
    ];
    await onSave(next);
    setLabel('');
    setReq(false);
  };

  return (
    <div style={{ padding: '.6rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, marginTop: '.5rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '.45rem', flexWrap: 'wrap', gap: '.4rem' }}>
        <strong style={{ fontSize: '.82rem' }}>Custom Form Questions ({fields.length})</strong>
        <button
          type="button"
          className="btn sm"
          style={{ fontSize: '.74rem', padding: '2px 8px' }}
          onClick={async () => {
            if (fields.length && !(await confirmAction({ message: `Replace the ${fields.length} question(s) on this form with the variance template?`, confirmLabel: 'Replace Questions', danger: true }))) return;
            await onSave(VARIANCE_TEMPLATE_FIELDS);
          }}
        >
          Load Variance Template
        </button>
      </div>
      {fields.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '.3rem', marginBottom: '.6rem' }}>
          {fields.map((f, idx) => (
            <div key={`${f.key}-${idx}`} style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: 4, padding: '4px 8px', fontSize: '.78rem' }}>
              {editIdx === idx && editDraft ? (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '.3rem', alignItems: 'center' }}>
                  <input aria-label="Section"
                    placeholder="Section"
                    value={editDraft.section || ''}
                    onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d, section: value })); }}
                    style={{ fontSize: '.76rem', padding: '3px 6px' }}
                  />
                  <select aria-label="Field type"
                    value={editDraft.type || 'text'}
                    onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d, type: value })); }}
                    style={{ fontSize: '.76rem', padding: '3px 6px' }}
                  >
                    <option value="text">Short Text</option>
                    <option value="textarea">Long Text</option>
                    <option value="yes_no_explain">Yes / No + Explain</option>
                    <option value="impervious_table">Impervious Surface Table</option>
                    <option value="number">Number</option>
                    <option value="date">Date</option>
                  </select>
                  <input aria-label="Question / Field Label"
                    placeholder="Question / Field Label"
                    value={editDraft.label || ''}
                    onChange={(e) => { const { value } = e.target; setEditDraft(d => ({ ...d, label: value })); }}
                    style={{ fontSize: '.76rem', padding: '3px 6px', gridColumn: '1 / -1' }}
                  />
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.25rem', fontSize: '.75rem' }}>
                    <input
                      type="checkbox"
                      style={{ width: 'auto' }}
                      checked={Boolean(editDraft.required)}
                      onChange={(e) => { const { checked } = e.target; setEditDraft(d => ({ ...d, required: checked })); }}
                    />
                    Required
                  </label>
                  <div style={{ display: 'flex', gap: '.25rem', justifyContent: 'flex-end' }}>
                    <button
                      type="button"
                      className="btn sm primary"
                      style={{ fontSize: '.72rem', padding: '2px 7px' }}
                      onClick={async () => {
                        const next = fields.map((item, i) => (i === idx ? { ...item, ...editDraft } : item));
                        await onSave(next);
                        setEditIdx(null);
                        setEditDraft(null);
                      }}
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      className="btn sm"
                      style={{ fontSize: '.72rem', padding: '2px 7px' }}
                      onClick={() => { setEditIdx(null); setEditDraft(null); }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '.4rem' }}>
                  <div>
                    {f.section && <span className="muted">[{f.section}] </span>}
                    <strong>{f.label}</strong>{' '}
                    <span className="muted">({f.type}{f.required ? ', required' : ''})</span>
                  </div>
                  <div style={{ display: 'flex', gap: '.25rem', flexShrink: 0 }}>
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`Edit custom field ${f.label}`}
                      style={{ fontSize: '.72rem', padding: '1px 6px' }}
                      onClick={() => { setEditIdx(idx); setEditDraft({ ...f }); }}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove custom question ${f.label || idx + 1}`}
                      style={{ fontSize: '.72rem', padding: '1px 6px', minWidth: 24, minHeight: 24 }}
                      onClick={async () => {
                        if (!(await confirmAction({ message: `Remove the question "${f.label}"?`, confirmLabel: 'Remove', danger: true }))) return;
                        await onSave(fields.filter((_, i) => i !== idx));
                      }}
                    >
                      &times;
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '.3rem' }}>
        <input aria-label="Section (e.g. G. City Code)"
          placeholder="Section (e.g. G. City Code)"
          value={section}
          onChange={(e) => setSection(e.target.value)}
          style={{ fontSize: '.76rem', padding: '3px 6px' }}
        />
        <select aria-label="New question field type" value={ftype} onChange={(e) => setFtype(e.target.value)} style={{ fontSize: '.76rem', padding: '3px 6px' }}>
          <option value="text">Short Text</option>
          <option value="textarea">Long Text</option>
          <option value="yes_no_explain">Yes / No + Explain</option>
          <option value="impervious_table">Impervious Surface Table</option>
          <option value="number">Number</option>
          <option value="date">Date</option>
        </select>
        <input aria-label="Question / Field Label"
          placeholder="Question / Field Label"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addField(); } }}
          style={{ fontSize: '.76rem', padding: '3px 6px', gridColumn: '1 / -1' }}
        />
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.25rem', fontSize: '.76rem' }}>
          <input type="checkbox" style={{ width: 'auto' }} checked={req} onChange={(e) => setReq(e.target.checked)} />
          Required
        </label>
        <button type="button" className="btn sm primary" style={{ fontSize: '.75rem', padding: '2px 8px' }} onClick={addField}>
          + Add Question
        </button>
      </div>
    </div>
  );
}

const DEFAULT_WORKFLOW_STEPS = [
  { step_name: 'Staff Review & Approval', department: 'Permits', assigned_to: '' },
];

function WorkflowTemplateEditor({ permitType, onSave }) {
  const steps = Array.isArray(permitType.workflow_template) ? permitType.workflow_template : [];
  const [stepName, setStepName] = useState('');
  const [dept, setDept] = useState('');
  const [assignee, setAssignee] = useState('');
  const [staff, setStaff] = useState([]);
  const [staffError, setStaffError] = useState('');
  useEffect(() => {
    api('/api/permits/staff-users')
      .then((rows) => setStaff(Array.isArray(rows) ? rows : []))
      .catch((e) => setStaffError(e.message || 'Request failed.'));
  }, []);

  const addStep = async () => {
    if (!stepName.trim()) return;
    const next = [
      ...steps,
      { step_name: stepName.trim(), department: dept.trim(), assigned_to: assignee.trim() },
    ];
    await onSave(next);
    setStepName('');
    setDept('');
    setAssignee('');
  };

  const rootRef = useRef(null);
  const movedRef = useRef(null);
  // Focus follows the step that moved, once its row is drawn in the new place.
  const focusMoved = () => {
    const moved = movedRef.current;
    if (!moved || steps[moved.at]?.step_name !== moved.name) return;
    movedRef.current = null;
    rootRef.current?.querySelector(`[aria-label="Move workflow step ${moved.at + 1} ${moved.dir < 0 ? 'up' : 'down'}"]`)?.focus();
  };
  useEffect(focusMoved);
  const moveStep = async (idx, dir) => {
    const target = idx + dir;
    if (target < 0 || target >= steps.length) return;
    const next = [...steps];
    [next[idx], next[target]] = [next[target], next[idx]];
    movedRef.current = { name: steps[idx].step_name, at: target, dir };
    await onSave(next);
    announce(`${steps[idx].step_name} moved to position ${target + 1} of ${steps.length}`);
  };

  return (
    <div ref={rootRef} style={{ marginTop: '.6rem', paddingTop: '.6rem', borderTop: '1px dashed #cbd5e1' }}>
      <div className="between" style={{ marginBottom: '.35rem', gap: '.5rem', flexWrap: 'wrap' }}>
        <div style={{ fontWeight: 600, fontSize: '.82rem' }}>Review Workflow Template</div>
        <button
          type="button"
          className="btn sm"
          style={{ fontSize: '.72rem', padding: '1px 6px' }}
          onClick={async () => {
            if (steps.length && !(await confirmAction({ message: `Replace the ${steps.length} step(s) in this workflow with the default steps?`, confirmLabel: 'Replace Steps', danger: true }))) return;
            await onSave(DEFAULT_WORKFLOW_STEPS);
          }}
        >
          Reset to Default
        </button>
      </div>
      {steps.length > 0 && (
        <div style={{ display: 'grid', gap: '.25rem', marginBottom: '.45rem' }}>
          {steps.map((s, idx) => (
            <div
              key={`${s.step_name}-${idx}`}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                fontSize: '.8rem',
                background: '#f8fafc',
                padding: '.28rem .5rem',
                borderRadius: 4,
                gap: '.4rem',
              }}
            >
              <div>
                <strong>{idx + 1}. {s.step_name}</strong>
                {s.department ? <span className="muted"> · {s.department}</span> : null}
                {s.assigned_to ? <span className="muted"> · Assignee: {s.assigned_to}</span> : null}
              </div>
              <div style={{ display: 'flex', gap: '.2rem', flexShrink: 0 }}>
                <BusyButton
                  type="button"
                  className="btn sm"
                  style={{ fontSize: '.72rem', padding: '1px 5px' }}
                  unavailable={idx === 0}
                  onClick={() => moveStep(idx, -1)}
                  aria-label={`Move workflow step ${idx + 1} up`}
                  title="Move up"
                >
                  &uarr;
                </BusyButton>
                <BusyButton
                  type="button"
                  className="btn sm"
                  style={{ fontSize: '.72rem', padding: '1px 5px' }}
                  unavailable={idx === steps.length - 1}
                  onClick={() => moveStep(idx, 1)}
                  aria-label={`Move workflow step ${idx + 1} down`}
                  title="Move down"
                >
                  &darr;
                </BusyButton>
                <button
                  type="button"
                  className="btn sm danger"
                  aria-label={`Remove workflow step ${idx + 1}`}
                  style={{ minWidth: 24, minHeight: 24, fontSize: '.78rem', padding: '2px 8px' }}
                  onClick={() => onSave(steps.filter((_, i) => i !== idx))}
                >
                  &times;
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '.3rem' }}>
        <input aria-label="Step (e.g. Zoning Tech Check)"
          placeholder="Step (e.g. Zoning Tech Check)"
          value={stepName}
          onChange={(e) => setStepName(e.target.value)}
          style={{ fontSize: '.76rem', padding: '3px 6px' }}
        />
        <input aria-label="Department (e.g. Zoning)"
          placeholder="Department (e.g. Zoning)"
          value={dept}
          onChange={(e) => setDept(e.target.value)}
          style={{ fontSize: '.76rem', padding: '3px 6px' }}
        />
        <input aria-label="Default Assignee (optional)"
          placeholder="Default Assignee (optional)"
          list={`workflow-staff-${permitType.id}`}
          value={assignee}
          onChange={(e) => setAssignee(e.target.value)}
          style={{ fontSize: '.76rem', padding: '3px 6px' }}
        />
        <datalist id={`workflow-staff-${permitType.id}`}>
          {staff.map((u) => <option key={u.id} value={u.username}>{u.title || u.username}</option>)}
        </datalist>
        {staffError && <div role="alert" className="error-msg">Staff names could not be suggested: {staffError} Type the username instead.</div>}
        <button type="button" className="btn sm primary" style={{ fontSize: '.75rem', padding: '2px 8px' }} onClick={addStep}>
          + Add Step
        </button>
      </div>
    </div>
  );
}

function PermitCategoryCard({ permitType, uses, onReload, showToast, expandSignal }) {
  const [itemError, setItemError] = useState(null);
  const [categoryError, setCategoryError] = useState(null);
  const [expanded, setExpanded] = useState(false);
  const [editingCat, setEditingCat] = useState(false);
  const [catName, setCatName] = useState(permitType.name || '');
  const [catDesc, setCatDesc] = useState(permitType.description || '');
  const [catKind, setCatKind] = useState(permitType.kind || 'construction');
  const [catExp, setCatExp] = useState(permitType.expiration_rule || 'none');
  const [catReqFields, setCatReqFields] = useState(Array.isArray(permitType.required_fields) ? permitType.required_fields : []);
  const [catPricingMode, setCatPricingMode] = useState(permitType.pricing_mode || 'quote_required');
  const [catBaseFee, setCatBaseFee] = useState(
    permitType.base_fee_cents != null ? (Number(permitType.base_fee_cents) / 100).toFixed(2) : '',
  );
  const [catSurcharge, setCatSurcharge] = useState(
    permitType.state_surcharge_cents ? (Number(permitType.state_surcharge_cents) / 100).toFixed(2) : '0.00',
  );
  const [catAutoIssue, setCatAutoIssue] = useState(Boolean(permitType.auto_issue_on_payment));
  const [catRequiresAsBuilt, setCatRequiresAsBuilt] = useState(Boolean(permitType.requires_as_built));
  const [catAsBuiltReqText, setCatAsBuiltReqText] = useState(permitType.as_built_requirements_text || '');
  const [catAsBuiltRole, setCatAsBuiltRole] = useState(permitType.as_built_approver_role || 'city_engineer');

  const [editingUseId, setEditingUseId] = useState(null);
  const [useDraft, setUseDraft] = useState(null);

  const [newItemName, setNewItemName] = useState('');
  const [newItemFee, setNewItemFee] = useState('');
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
    setCatName(permitType.name || '');
    setCatDesc(permitType.description || '');
    setCatKind(permitType.kind || 'construction');
    setCatExp(permitType.expiration_rule || 'none');
    setCatReqFields(Array.isArray(permitType.required_fields) ? permitType.required_fields : []);
    setCatPricingMode(permitType.pricing_mode || 'quote_required');
    setCatBaseFee(
      permitType.base_fee_cents != null ? (Number(permitType.base_fee_cents) / 100).toFixed(2) : '',
    );
    setCatSurcharge(
      permitType.state_surcharge_cents ? (Number(permitType.state_surcharge_cents) / 100).toFixed(2) : '0.00',
    );
    setCatAutoIssue(Boolean(permitType.auto_issue_on_payment));
    setCatRequiresAsBuilt(Boolean(permitType.requires_as_built));
    setCatAsBuiltReqText(permitType.as_built_requirements_text || '');
    setCatAsBuiltRole(permitType.as_built_approver_role || 'city_engineer');
    setExpanded(true);
    setEditingCat(true);
  };

  const saveCat = async (e) => {
    e.preventDefault();
    setCategoryError(null);
    if (!catName.trim()) return;
    try {
      const parsedBase = catBaseFee.trim() === '' ? null : Math.max(0, Math.round(parseFloat(catBaseFee) * 100));
      const parsedSurcharge = catSurcharge.trim() === '' ? 0 : Math.max(0, Math.round(parseFloat(catSurcharge) * 100));
      await api(`/api/permits/admin/types/${permitType.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          name: catName.trim(),
          description: catDesc.trim(),
          kind: catKind,
          expiration_rule: catExp,
          required_fields: catReqFields,
          pricing_mode: catPricingMode,
          base_fee_cents: Number.isNaN(parsedBase) ? null : parsedBase,
          state_surcharge_cents: Number.isNaN(parsedSurcharge) ? 0 : parsedSurcharge,
          auto_issue_on_payment: catAutoIssue,
          requires_as_built: catRequiresAsBuilt,
          as_built_requirements_text: catAsBuiltReqText.trim(),
          as_built_approver_role: catAsBuiltRole,
        }),
      });
      setEditingCat(false);
      await onReload();
      showToast(`Saved "${catName.trim()}"`, 'ok');
    } catch (err) {
      setCategoryError(err);
    }
  };

  return (
    <div style={{ border: '1px solid #cbd5e1', borderRadius: 8, padding: '.75rem .85rem', marginBottom: '.65rem', background: '#fff' }}>
      <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap', marginBottom: expanded ? '.65rem' : 0 }}>
        <div
          role="button"
          tabIndex={0}
          aria-expanded={expanded}
          onClick={() => setExpanded(v => !v)}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setExpanded(v => !v); } }}
          style={{ cursor: 'pointer', flex: 1, minWidth: 240 }}
        >
          <span aria-hidden="true" style={{ display: 'inline-block', width: '1.1rem', fontWeight: 700, color: '#475569' }}>
            {expanded ? '▾' : '▸'}
          </span>
          <strong style={{ fontSize: '1.02rem' }}>{permitType.name}</strong>
          <span className="badge neutral" style={{ marginLeft: '.5rem' }}>
            {uses.length} {uses.length === 1 ? 'item' : 'items'}
          </span>
          <span className="badge" style={{ marginLeft: '.35rem' }}>
            {permitType.kind === 'annual_license' ? 'Annual License' : 'Zoning / Construction'}
          </span>
          {permitType.expiration_rule && permitType.expiration_rule !== 'none' && (
            <span className="badge" style={{ marginLeft: '.35rem' }}>
              {permitType.expiration_rule === 'calendar_year' ? 'Expires Dec 31' : 'Expires +365d'}
            </span>
          )}
          {permitType.pricing_mode && permitType.pricing_mode !== 'quote_required' && (
            <span className="badge" style={{ marginLeft: '.35rem', background: '#ecfdf5', color: '#065f46' }}>
              {permitType.pricing_mode === 'fixed_instant' ? 'Fixed Instant' : 'Base + Review'}
              {permitType.base_fee_cents != null ? ` (${formatMoney((permitType.base_fee_cents / 100))})` : ''}
            </span>
          )}
          {permitType.requires_as_built && (
            <span className="badge" style={{ marginLeft: '.35rem', background: '#fef3c7', color: '#92400e' }}>
              As-Built Required
            </span>
          )}
          <span className="muted" style={{ marginLeft: '.5rem', fontSize: '.82rem' }}>
            {(permitType.required_fields || []).length} required · {(permitType.custom_fields || []).length} custom · {(permitType.workflow_template || []).length} steps
          </span>
          {permitType.description && <div className="muted" style={{ fontSize: '.84rem', marginTop: 2, marginLeft: '1.1rem' }}>{permitType.description}</div>}
        </div>
        <div className="actions">
          <button
            type="button"
            className="btn sm"
            aria-expanded={expanded}
            aria-label={`${expanded ? 'Collapse' : 'Expand'} ${permitType.name}`}
            onClick={() => setExpanded(v => !v)}
          >
            {expanded ? 'Collapse' : 'Expand'}
          </button>
          <button
            type="button"
            className="btn sm"
            aria-expanded={editingCat}
            aria-label={`${editingCat ? 'Close Editor' : 'Edit Category & Form'} for ${permitType.name}`}
            onClick={() => (editingCat ? setEditingCat(false) : startEditCat())}
          >
            {editingCat ? 'Close Editor' : 'Edit Category & Form'}
          </button>
          <button
            type="button"
            className="btn sm danger"
            aria-label={`Remove Category ${permitType.name}`}
            onClick={async () => {
              if (!(await confirmAction(`Remove category "${permitType.name}" and its items?`))) return;
              try {
                await api(`/api/permits/admin/types/${permitType.id}`, { method: 'DELETE' });
                await onReload();
              } catch (err) {
                showToast(err.message, 'error');
              }
            }}
          >
            Remove Category
          </button>
        </div>
      </div>

      {expanded && editingCat && (
        <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, padding: '.75rem', marginBottom: '.75rem' }}>
        <form onSubmit={saveCat}>
          <FormError error={categoryError} />
          <div className="row" style={{ marginBottom: '.55rem' }}>
            <div className="field" style={{ flex: 2, minWidth: 180 }}>
              <label htmlFor="permitcatalogadminpage-category-name">Category Name (required)</label>
              <input id="permitcatalogadminpage-category-name" name="name" value={catName} onChange={(e) => setCatName(e.target.value)} required />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="permitcatalogadminpage-form-style">Form Style</label>
              <select id="permitcatalogadminpage-form-style" name="kind" value={catKind} onChange={(e) => setCatKind(e.target.value)}>
                <option value="construction">Zoning / Construction</option>
                <option value="annual_license">Annual License / Permit</option>
              </select>
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="permitcatalogadminpage-auto-expiration">Auto-Expiration</label>
              <select id="permitcatalogadminpage-auto-expiration" name="expiration_rule" value={catExp} onChange={(e) => setCatExp(e.target.value)}>
                <option value="none">No Auto-Expiration</option>
                <option value="calendar_year">Expires Dec 31</option>
                <option value="one_year">Expires +365 Days</option>
              </select>
            </div>
          </div>
          <div className="field" style={{ marginBottom: '.55rem' }}>
            <label htmlFor="permitcatalogadminpage-description-optional">Description (optional)</label>
            <input id="permitcatalogadminpage-description-optional" name="description" value={catDesc} onChange={(e) => setCatDesc(e.target.value)} />
          </div>
          <div className="row" style={{ marginBottom: '.55rem', alignItems: 'flex-end' }}>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="permitcatalogadminpage-pricing-mode">Pricing Mode</label>
              <select id="permitcatalogadminpage-pricing-mode" name="pricing_mode" value={catPricingMode} onChange={(e) => setCatPricingMode(e.target.value)}>
                <option value="quote_required">Quote Required ($0 at submission)</option>
                <option value="fixed_instant">Fixed Instant (seeded upfront)</option>
                <option value="base_plus_review">Base + Review (base upfront, extras later)</option>
              </select>
            </div>
            <div className="field" style={{ width: 140 }}>
              <label htmlFor="permitcatalogadminpage-base-fee">Base Fee ($)</label>
              <input id="permitcatalogadminpage-base-fee" type="number" step="0.01" min="0" placeholder="150.00" name="base_fee_cents" value={catBaseFee} onChange={(e) => setCatBaseFee(e.target.value)} />
            </div>
            <div className="field" style={{ width: 150 }}>
              <label htmlFor="permitcatalogadminpage-state-surcharge">State Surcharge ($)</label>
              <input id="permitcatalogadminpage-state-surcharge" type="number" step="0.01" min="0" placeholder="1.00" name="state_surcharge_cents" value={catSurcharge} onChange={(e) => setCatSurcharge(e.target.value)} />
            </div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '.4rem', fontSize: '.84rem', paddingBottom: '.35rem' }}>
              <input type="checkbox" style={{ width: 'auto' }} checked={catAutoIssue} onChange={(e) => setCatAutoIssue(e.target.checked)} />
              <span>Auto-issue on payment</span>
            </label>
          </div>
          <div style={{ border: '1px solid #e2e8f0', borderRadius: 6, padding: '.55rem .65rem', background: '#fff', marginBottom: '.55rem' }}>
            <div className="row" style={{ alignItems: 'center', marginBottom: catRequiresAsBuilt ? '.45rem' : 0 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '.4rem', fontSize: '.84rem', fontWeight: 600 }}>
                <input type="checkbox" style={{ width: 'auto' }} checked={catRequiresAsBuilt} onChange={(e) => setCatRequiresAsBuilt(e.target.checked)} />
                <span>Require approved As-Built drawing before closing</span>
              </label>
              {catRequiresAsBuilt && (
                <div className="field" style={{ minWidth: 180, marginBottom: 0 }}>
                  <label htmlFor="permitcatalogadminpage-approver-role">Approver Role</label>
                  <select id="permitcatalogadminpage-approver-role" value={catAsBuiltRole} onChange={(e) => setCatAsBuiltRole(e.target.value)}>
                    <option value="city_engineer">City Engineer</option>
                    <option value="building_inspector">Building Inspector</option>
                    <option value="zoning_admin">Zoning Admin</option>
                    <option value="clerk">Clerk</option>
                  </select>
                </div>
              )}
            </div>
            {catRequiresAsBuilt && (
              <div className="field" style={{ marginBottom: 0 }}>
                <label htmlFor="permitcatalogadminpage-applicant-as-built-checklist">Applicant As-Built Checklist / Instructions</label>
                <input id="permitcatalogadminpage-applicant-as-built-checklist"
                  placeholder="e.g. Submit final grade elevations, impervious surface totals, and culvert location"
                  value={catAsBuiltReqText}
                  onChange={(e) => setCatAsBuiltReqText(e.target.value)}
                />
              </div>
            )}
          </div>
          <div className="field" style={{ marginBottom: '.55rem' }}>
            <span id={`required-fields-${permitType.id}`} style={{ fontWeight: 600, fontSize: '.86rem' }}>Required Standard Fields</span>
            <div role="group" aria-labelledby={`required-fields-${permitType.id}`} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(210px, 1fr))', gap: '.4rem .9rem', alignItems: 'start', padding: '.55rem .65rem', background: '#fff', border: '1px solid #e2e8f0', borderRadius: 4 }}>
              {PERMIT_FIELD_OPTIONS.map(([fk, fl]) => {
                const checked = catReqFields.includes(fk);
                return (
                  <label key={fk} style={{ display: 'flex', alignItems: 'flex-start', gap: '.4rem', fontSize: '.82rem', cursor: 'pointer', lineHeight: 1.3 }}>
                    <input
                      type="checkbox"
                      style={{ width: 'auto', margin: '0.15rem 0 0', flexShrink: 0 }}
                      checked={checked}
                      onChange={() => setCatReqFields(prev => (checked ? prev.filter(x => x !== fk) : [...prev, fk]))}
                    />
                    <span>{fl}</span>
                  </label>
                );
              })}
            </div>
          </div>
          <div className="actions" style={{ marginBottom: '.4rem' }}>
            <button type="submit" className="btn sm primary">Save Category Settings</button>
            <button type="button" className="btn sm" onClick={() => setEditingCat(false)}>Cancel</button>
          </div>
        </form>

          {/* These save on their own, so they stay outside the category form. */}
          <CustomFieldsEditor
            permitType={permitType}
            onSave={async (next) => {
              await api(`/api/permits/admin/types/${permitType.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ custom_fields: next }),
              });
              await onReload();
            }}
          />
          <WorkflowTemplateEditor
            permitType={permitType}
            onSave={async (next) => {
              await api(`/api/permits/admin/types/${permitType.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ workflow_template: next }),
              });
              await onReload();
            }}
          />
        </div>
      )}

      {expanded && (
        <>
          <div role="region" aria-label={`Permit items in ${permitType.name}`} tabIndex={0} style={{ overflowX: 'auto' }}>
          <DataTable aria-label={`Permit items in ${permitType.name}`}>
        <thead>
          <tr><th scope="col">Permit Item / Use</th><th scope="col">Fee</th><th scope="col">GL Code</th><th scope="col">Required Attachments</th><th scope="col" style={{ width: 150 }}>Actions</th></tr>
        </thead>
        <tbody>
          {uses.length === 0 ? (
            <tr><td colSpan={5} className="muted">No permit items in this category yet. Add one below.</td></tr>
          ) : uses.map((u) => {
            const isEditingUse = editingUseId === u.id && useDraft;
            if (isEditingUse) {
              return (
                <tr key={`u-${u.id}`} style={{ background: '#f8fafc' }}>
                  <td>
                    <input
                      aria-label="Item name"
                      value={useDraft.name}
                      onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, name: value })); }}
                      style={{ fontSize: '.85rem', padding: '3px 6px' }}
                    />
                  </td>
                  <td>
                    <input
                      aria-label="Fee"
                      placeholder="$75"
                      value={useDraft.fee_amount}
                      onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, fee_amount: value })); }}
                      style={{ fontSize: '.85rem', padding: '3px 6px', width: 95 }}
                    />
                    <label style={{ display: 'block', fontSize: '.76rem', marginTop: 4 }}>
                      Charged on submission ($)
                      <input
                        inputMode="decimal"
                        placeholder="Category fee"
                        value={useDraft.upfront_fee}
                        onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, upfront_fee: value })); }}
                        style={{ fontSize: '.85rem', padding: '3px 6px', width: 110, display: 'block' }}
                      />
                    </label>
                    <label style={{ display: 'block', fontSize: '.76rem', marginTop: 4 }}>
                      Refundable escrow ($)
                      <input
                        inputMode="decimal"
                        placeholder="None"
                        value={useDraft.escrow}
                        onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, escrow: value })); }}
                        style={{ fontSize: '.85rem', padding: '3px 6px', width: 110, display: 'block' }}
                      />
                    </label>
                  </td>
                  <td>
                    <input
                      aria-label="GL Code"
                      placeholder="100-32100"
                      value={useDraft.gl_account_code || ''}
                      onChange={(e) => { const { value } = e.target; setUseDraft(d => ({ ...d, gl_account_code: value })); }}
                      style={{ fontSize: '.85rem', padding: '3px 6px', width: 100 }}
                    />
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', fontSize: '.82rem' }}>
                      {[
                        ['requires_coi', 'COI'],
                        ['requires_plans', 'Plans'],
                        ['requires_survey', 'Survey'],
                      ].map(([prop, lbl]) => (
                        <label key={prop} style={{ display: 'inline-flex', alignItems: 'center', gap: '.25rem', cursor: 'pointer' }}>
                          <input
                            type="checkbox"
                            style={{ width: 'auto' }}
                            checked={Boolean(useDraft[prop])}
                            onChange={(e) => { const { checked } = e.target; setUseDraft(d => ({ ...d, [prop]: checked })); }}
                          />
                          {lbl}
                        </label>
                      ))}
                    </div>
                  </td>
                  <td>
                    <div className="actions">
                      <button
                        type="button"
                        className="btn sm primary"
                        aria-label={`Save permit item ${u.name}`}
                        onClick={async () => {
                          if (!useDraft.name.trim()) return;
                          const upfront = centsFromInput(useDraft.upfront_fee);
                          const escrow = centsFromInput(useDraft.escrow);
                          if (Number.isNaN(upfront) || Number.isNaN(escrow)) {
                            showToast('Enter the submission charge and escrow as dollar amounts, such as 200 or 200.00', 'error');
                            return;
                          }
                          try {
                            await api(`/api/permits/admin/uses/${u.id}`, {
                              method: 'PATCH',
                              body: JSON.stringify({
                                name: useDraft.name.trim(),
                                fee_amount: useDraft.fee_amount.trim(),
                                upfront_fee_cents: upfront,
                                escrow_cents: escrow ?? 0,
                                gl_account_code: (useDraft.gl_account_code || '').trim(),
                                requires_coi: Boolean(useDraft.requires_coi),
                                requires_plans: Boolean(useDraft.requires_plans),
                                requires_survey: Boolean(useDraft.requires_survey),
                              }),
                            });
                            setEditingUseId(null);
                            setUseDraft(null);
                            await onReload();
                            showToast('Permit item updated', 'ok');
                          } catch (err) {
                            showToast(err.message, 'error');
                          }
                        }}
                      >
                        Save
                      </button>
                      <button type="button" className="btn sm" aria-label={`Cancel editing ${u.name}`} onClick={() => { setEditingUseId(null); setUseDraft(null); }}>
                        Cancel
                      </button>
                    </div>
                  </td>
                </tr>
              );
            }
            return (
              <tr key={`u-${u.id}`}>
                <td>{u.name}</td>
                <td>
                  {u.fee_amount || '—'}
                  <div className="muted" style={{ fontSize: '.78rem' }}>
                    Charged on submission: {upfrontFeeCents(permitType, u) == null ? 'nothing; staff set the fee' : formatMoney(upfrontFeeCents(permitType, u) / 100)}
                    {u.escrow_cents > 0 && ` · Escrow: ${formatMoney(u.escrow_cents / 100)}`}
                  </div>
                </td>
                <td>{u.gl_account_code ? <code>{u.gl_account_code}</code> : '—'}</td>
                <td className="muted">
                  {[u.requires_coi && 'COI', u.requires_plans && 'Plans', u.requires_survey && 'Survey'].filter(Boolean).join(', ') || 'None'}
                </td>
                <td>
                  <div className="actions">
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`Edit permit type ${u.name}`}
                      onClick={() => {
                        setEditingUseId(u.id);
                        setUseDraft({
                          name: u.name || '',
                          fee_amount: u.fee_amount || '',
                          upfront_fee: u.upfront_fee_cents != null ? (u.upfront_fee_cents / 100).toFixed(2) : '',
                          escrow: u.escrow_cents ? (u.escrow_cents / 100).toFixed(2) : '',
                          gl_account_code: u.gl_account_code || '',
                          requires_coi: Boolean(u.requires_coi),
                          requires_plans: Boolean(u.requires_plans),
                          requires_survey: Boolean(u.requires_survey),
                        });
                      }}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Delete permit type ${u.name}`}
                      onClick={async () => {
                        if (!(await confirmAction({ message: `Delete "${u.name}" from the catalog?`, confirmLabel: 'Delete', danger: true }))) return;
                        await api(`/api/permits/admin/uses/${u.id}`, { method: 'DELETE' });
                        await onReload();
                      }}
                    >
                      Delete
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </DataTable>
      </div>

      <form
        className="row"
        style={{ marginTop: '.6rem', paddingTop: '.55rem', borderTop: '1px dashed #e2e8f0', alignItems: 'center', gap: '.5rem' }}
        onSubmit={async (e) => {
          e.preventDefault();
          if (!newItemName.trim()) return;
          setItemError(null);
          try {
            await api('/api/permits/admin/uses', {
              method: 'POST',
              body: JSON.stringify({
                permit_type_id: permitType.id,
                name: newItemName.trim(),
                fee_amount: newItemFee.trim(),
                gl_account_code: newItemGl.trim(),
                requires_coi: newItemCoi,
                requires_plans: newItemPlans,
                requires_survey: newItemSurvey,
                sort_order: uses.length + 1,
              }),
            });
            setNewItemName('');
            setNewItemFee('');
            setNewItemGl('');
            await onReload();
          } catch (err) {
            setItemError(err);
          }
        }}
      >
        <FormError error={itemError} />
        <input aria-label="New Item Name"
          placeholder={`+ Add item under ${permitType.name}...`}
          name="name" value={newItemName}
          onChange={(e) => setNewItemName(e.target.value)}
          style={{ flex: 2, minWidth: 180, fontSize: '.84rem', padding: '4px 8px' }}
        />
        <input aria-label="Fee (e.g. $75)"
          placeholder="Fee (e.g. $75)"
          value={newItemFee}
          onChange={(e) => setNewItemFee(e.target.value)}
          style={{ width: 105, fontSize: '.84rem', padding: '4px 8px' }}
        />
        <input aria-label="GL Code (optional)"
          placeholder="GL Code (optional)"
          value={newItemGl}
          onChange={(e) => setNewItemGl(e.target.value)}
          style={{ width: 120, fontSize: '.84rem', padding: '4px 8px' }}
        />
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.25rem', fontSize: '.8rem', cursor: 'pointer' }}>
          <input type="checkbox" style={{ width: 'auto' }} checked={newItemCoi} onChange={(e) => setNewItemCoi(e.target.checked)} />
          COI
        </label>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.25rem', fontSize: '.8rem', cursor: 'pointer' }}>
          <input type="checkbox" style={{ width: 'auto' }} checked={newItemPlans} onChange={(e) => setNewItemPlans(e.target.checked)} />
          Plans
        </label>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.25rem', fontSize: '.8rem', cursor: 'pointer' }}>
          <input type="checkbox" style={{ width: 'auto' }} checked={newItemSurvey} onChange={(e) => setNewItemSurvey(e.target.checked)} />
          Survey
        </label>
        <button type="submit" className="btn sm primary">Add Item</button>
      </form>
        </>
      )}
    </div>
  );
}

export default function PermitCatalogAdminPage({ initialTab = '' }) {
  const keepRef = useKeepFocus();
  const [settings, setSettings] = useState({
    general_instructions: '',
    required_documents_note: '',
    fee_schedule_url: '',
    fee_schedule_label: '',
    payment_instructions: '',
    payment_url: '',
    valuation_brackets: [],
  });
  const [types, setTypes] = useState([]);
  const [uses, setUses] = useState([]);

  const [newTypeName, setNewTypeName] = useState('');
  const [newTypeKind, setNewTypeKind] = useState('construction');
  const [newTypeExpRule, setNewTypeExpRule] = useState('none');
  const [expandSignal, setExpandSignal] = useState(null);
  const [msg, setMsg] = useState({ text: '', isError: false });
  const showToast = useToast();

  const settingsLoadedRef = useRef(false);

  const loadCatalog = useCallback(async () => {
    const data = await api('/api/permits/admin/catalog');
    // Reloading after a catalog change must not discard unsaved portal or bracket edits.
    if (data.settings && !settingsLoadedRef.current) {
      settingsLoadedRef.current = true;
      setSettings(data.settings);
    }
    const tList = Array.isArray(data.types) ? data.types : [];
    setTypes(tList);
    setUses(Array.isArray(data.uses) ? data.uses : []);
  }, []);

  const { loadError, reload: loadFirst } = useLoad(loadCatalog, 'The permit settings could not be loaded.');

  const [typeError, setTypeError] = useState(null);
  const [settingsError, setSettingsError] = useState(null);
  const saveSettings = async (successText) => {
    setSettingsError(null);
    setMsg({ text: '', isError: false });
    try {
      const updated = await api('/api/permits/admin/settings', {
        method: 'PUT',
        body: JSON.stringify(settings),
      });
      if (updated) setSettings(updated);
      setMsg({ text: successText, isError: false });
      showToast(successText, 'ok');
    } catch (err) {
      setMsg({ text: err.message, isError: true });
      setSettingsError(err);
    }
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    await saveSettings('Portal settings saved.');
  };

  const handleSaveBrackets = async (e) => {
    e.preventDefault();
    await saveSettings('Valuation fee brackets saved.');
  };

  const [tab, setTab] = useUrlTab('preferences-permits', PERMIT_ADMIN_TABS, 'catalog', initialTab);

  usePageTitle({ catalog: 'Catalog', portal: 'Portal Settings', notifications: 'Notifications' }[tab]);

  return (
    <section ref={keepRef} id="section-permits-catalog-admin">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>Permit Preferences</h1>
        <a href="/permits" target="_blank" rel="noreferrer" className="btn sm">Open Public Permits Page<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <div className="tabs" role="tablist" aria-label="Permit catalog sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'catalog'} tabIndex={tab === 'catalog' ? 0 : -1} type="button" className={`btn sm${tab === 'catalog' ? ' active' : ''}`} onClick={() => setTab('catalog')}>
          Permit Catalog &amp; Fees ({types.length})
        </button>
        <button role="tab" aria-selected={tab === 'portal'} tabIndex={tab === 'portal' ? 0 : -1} type="button" className={`btn sm${tab === 'portal' ? ' active' : ''}`} onClick={() => setTab('portal')}>
          Portal Instructions &amp; Links
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>

      {/* Settings that were not read must not be saved over. */}
      {loadError && tab !== 'notifications' && (
        <div role="alert" className="error-msg">
          {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadFirst}>Try Again</button>
        </div>
      )}

      {tab === 'portal' && !loadError && (
      <div className="card">
        <h2>Public Portal Instructions &amp; Payment Links</h2>
        <form onSubmit={handleSaveSettings}>
          <FormError error={settingsError} />
          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="permitcatalogadminpage-general-instructions">General Instructions</label>
            <textarea id="permitcatalogadminpage-general-instructions" rows={3} value={settings.general_instructions} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, general_instructions: value })); }} />
          </div>
          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="permitcatalogadminpage-required-documents-checklist">Required Documents Checklist</label>
            <textarea id="permitcatalogadminpage-required-documents-checklist" rows={3} value={settings.required_documents_note} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, required_documents_note: value })); }} />
          </div>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: '200px' }}>
              <label htmlFor="permitcatalogadminpage-fee-schedule-link-label">Fee Schedule Link Label</label>
              <input id="permitcatalogadminpage-fee-schedule-link-label" value={settings.fee_schedule_label} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, fee_schedule_label: value })); }} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: '240px' }}>
              <label htmlFor="permitcatalogadminpage-fee-schedule-url-optional-pd">Fee Schedule URL (optional PDF or webpage)</label>
              <input id="permitcatalogadminpage-fee-schedule-url-optional-pd" placeholder="https://..." value={settings.fee_schedule_url} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, fee_schedule_url: value })); }} />
            </div>
          </div>
          <div className="row" style={{ marginBottom: '.85rem' }}>
            <div className="field" style={{ flex: 2, minWidth: '240px' }}>
              <label htmlFor="permitcatalogadminpage-payment-instructions">Payment Instructions</label>
              <input id="permitcatalogadminpage-payment-instructions" value={settings.payment_instructions} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, payment_instructions: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '220px' }}>
              <label htmlFor="permitcatalogadminpage-external-payment-url-optiona">External Payment URL (optional)</label>
              <input id="permitcatalogadminpage-external-payment-url-optiona"
                placeholder="https://secure.cpteller.com/terminal/portal/?op=..."
                value={settings.payment_url}
                onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, payment_url: value })); }}
              />
              <small className="muted">CP Teller / IntelliPay links automatically pre-fill Permit #, applicant info, and flat fees.</small>
            </div>
          </div>
          <button type="submit" className="btn primary">Save Portal Settings</button>
          {msg.text && <div className={msg.isError ? 'error-msg' : 'ok-msg'} role={msg.isError ? 'alert' : 'status'}>{msg.text}</div>}
        </form>
      </div>
      )}

      {tab === 'catalog' && !loadError && (
      <>
      <div className="card">
        <div className="between" style={{ marginBottom: '.35rem' }}>
          <h2 style={{ margin: 0 }}>Permit Categories &amp; Items</h2>
          <div className="actions">
            <button type="button" className="btn sm" onClick={() => setExpandSignal({ open: true, v: Date.now() })}>
              Expand All
            </button>
            <button type="button" className="btn sm" onClick={() => setExpandSignal({ open: false, v: Date.now() })}>
              Collapse All
            </button>
          </div>
        </div>
        <p className="muted" style={{ marginTop: 0, marginBottom: '.85rem', fontSize: '.88rem' }}>
          Each <strong>Permit Category</strong> (e.g., Building Permit, Variance Application) defines the form fields and renewal rules.
          Inside each category, add specific <strong>Permit Items</strong> (e.g., Deck, New Home) with their fee and required attachments (COI, Plans, Survey).
        </p>

        <form
          className="row"
          style={{ marginBottom: '1.1rem', alignItems: 'flex-end', paddingBottom: '.9rem', borderBottom: '1px solid #e2e8f0' }}
          onSubmit={async (e) => {
            e.preventDefault();
            if (!newTypeName.trim()) return;
            setTypeError(null);
            try {
              await api('/api/permits/admin/types', {
                method: 'POST',
                body: JSON.stringify({
                  name: newTypeName.trim(),
                  sort_order: types.length + 1,
                  kind: newTypeKind,
                  expiration_rule: newTypeExpRule,
                }),
              });
              setNewTypeName('');
              await loadCatalog();
            } catch (err) {
              setTypeError(err);
            }
          }}
        >
          <FormError error={typeError} />
          <div className="field" style={{ flex: 2, minWidth: '200px' }}>
            <label htmlFor="permitcatalogadminpage-new-permit-category">New Permit Category</label>
            <input id="permitcatalogadminpage-new-permit-category" placeholder="e.g. Small Craft Permits, Golf Cart Permits" name="name" value={newTypeName} onChange={(e) => setNewTypeName(e.target.value)} />
          </div>
          <div className="field" style={{ minWidth: '170px' }}>
            <label htmlFor="permitcatalogadminpage-form-style-2">Form Style</label>
            <select id="permitcatalogadminpage-form-style-2"
              name="kind" value={newTypeKind}
              onChange={(e) => {
                const k = e.target.value;
                setNewTypeKind(k);
                if (k === 'annual_license' && newTypeExpRule === 'none') setNewTypeExpRule('calendar_year');
              }}
            >
              <option value="construction">Zoning / Construction</option>
              <option value="annual_license">Annual License / Permit</option>
            </select>
          </div>
          <div className="field" style={{ minWidth: '180px' }}>
            <label htmlFor="permitcatalogadminpage-auto-expiration-on-issue">Auto-Expiration on Issue</label>
            <select id="permitcatalogadminpage-auto-expiration-on-issue" name="expiration_rule" value={newTypeExpRule} onChange={(e) => setNewTypeExpRule(e.target.value)}>
              <option value="none">None</option>
              <option value="calendar_year">End of Year (Dec 31)</option>
              <option value="one_year">1 Year (365 days)</option>
            </select>
          </div>
          <button type="submit" className="btn sm primary">+ Add Category</button>
        </form>

        {types.map((t) => (
          <PermitCategoryCard
            key={t.id}
            permitType={t}
            uses={uses.filter(u => u.permit_type_id === t.id)}
            onReload={loadCatalog}
            showToast={showToast}
            expandSignal={expandSignal}
          />
        ))}
      </div>

      <div className="card" style={{ marginTop: '1rem' }}>
        <form onSubmit={handleSaveBrackets}>
          <FormError error={settingsError} />
          <div className="between" style={{ marginBottom: '.45rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>Building Permit Valuation Fee Brackets</h2>
              <small className="muted">Used by the Fee Calculator on Permit Detail pages. Leave Max Valuation blank for the top open-ended tier.</small>
            </div>
            <div className="actions">
              <button
                type="button"
                className="btn sm"
                onClick={async () => {
                  const count = (settings.valuation_brackets || []).length;
                  if (count && !(await confirmAction({ message: `Replace the ${count} bracket(s) below with the standard preset?`, confirmLabel: 'Replace Brackets', danger: true }))) return;
                  setSettings(s => ({ ...s, valuation_brackets: STANDARD_TIERED_BRACKETS.map(b => ({ ...b })) }));
                }}
              >
                Load Standard Tiered Preset
              </button>
              <button
                type="button"
                className="btn sm"
                onClick={() => setSettings(s => ({
                  ...s,
                  valuation_brackets: [
                    ...(Array.isArray(s.valuation_brackets) ? s.valuation_brackets : []),
                    { max_valuation: null, base_fee: 0, excess_over: 0, rate_per_unit: 0, unit_size: 1000, round_up_fraction: true },
                  ],
                }))}
              >
                + Add Bracket
              </button>
            </div>
          </div>
          <div className="table-scroll" role="region" aria-label="Valuation fee brackets" tabIndex={0} style={{ marginBottom: '.85rem' }}>
            <table aria-label="Valuation fee brackets">
              <caption className="sr-only">Valuation fee brackets</caption>
              <thead>
                <tr>
                  <th scope="col">Max Valuation ($)</th>
                  <th scope="col">Base Fee ($)</th>
                  <th scope="col">Excess Over ($)</th>
                  <th scope="col">Rate / Unit ($)</th>
                  <th scope="col">Unit Size ($)</th>
                  <th scope="col">Round Up</th>
                  <th scope="col"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {(Array.isArray(settings.valuation_brackets) ? settings.valuation_brackets : []).map((b, idx) => {
                  const updateRow = (patch) => setSettings(s => ({
                    ...s,
                    valuation_brackets: (s.valuation_brackets || []).map((row, i) => (i === idx ? { ...row, ...patch } : row)),
                  }));
                  return (
                    <tr key={idx}>
                      <td>
                        <input
                          type="number"
                          min="1"
                          step="any"
                          aria-label={`Bracket ${idx + 1} max valuation`}
                          placeholder="And up"
                          value={b.max_valuation ?? ''}
                          onChange={(e) => updateRow({ max_valuation: e.target.value === '' ? null : Number(e.target.value) })}
                          style={{ minWidth: 105 }}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          aria-label={`Bracket ${idx + 1} base fee`}
                          value={b.base_fee ?? 0}
                          onChange={(e) => updateRow({ base_fee: Number(e.target.value) || 0 })}
                          style={{ minWidth: 95 }}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          min="0"
                          step="any"
                          aria-label={`Bracket ${idx + 1} excess over`}
                          value={b.excess_over ?? 0}
                          onChange={(e) => updateRow({ excess_over: Number(e.target.value) || 0 })}
                          style={{ minWidth: 105 }}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          aria-label={`Bracket ${idx + 1} rate per unit`}
                          value={b.rate_per_unit ?? 0}
                          onChange={(e) => updateRow({ rate_per_unit: Number(e.target.value) || 0 })}
                          style={{ minWidth: 85 }}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          min="1"
                          step="any"
                          aria-label={`Bracket ${idx + 1} unit size`}
                          value={b.unit_size ?? 1000}
                          onChange={(e) => updateRow({ unit_size: Math.max(1, Number(e.target.value) || 1000) })}
                          style={{ minWidth: 85 }}
                        />
                      </td>
                      <td style={{ textAlign: 'center' }}>
                        <input
                          type="checkbox"
                          aria-label={`Bracket ${idx + 1} round up fraction`}
                          checked={Boolean(b.round_up_fraction)}
                          onChange={(e) => updateRow({ round_up_fraction: e.target.checked })}
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Remove bracket ${idx + 1}`}
                          onClick={() => setSettings(s => ({
                            ...s,
                            valuation_brackets: (s.valuation_brackets || []).filter((_, i) => i !== idx),
                          }))}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <button type="submit" className="btn primary">Save Valuation Brackets</button>
        </form>
      </div>
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="permits"
        title="Permit Email Notifications"
        events={PERMIT_NOTIFICATION_EVENTS}
      />
      )}
    </section>
  );
}
