/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useCallback, useEffect, useState } from 'react';
import ModalDialog from './ModalDialog.jsx';
import ModalHeader from './ModalHeader.jsx';
import TimezoneSelect from './TimezoneSelect.jsx';
import { api } from './api.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';

const STEPS = [
  { key: 'identity', title: '1. City Identity' },
  { key: 'modules', title: '2. Modules' },
  { key: 'email', title: '3. Email & Alerts' },
  { key: 'legal', title: '4. Legal & Accessibility' },
  { key: 'launch', title: '5. Team & Migration' },
];

const EMAIL_STATUS_LABELS = {
  checking: 'Checking…',
  configured: 'Configured',
  missing: 'Not Configured',
  unknown: 'Could not check',
};

/** The city's name, welcome heading and time zone. */
function IdentityStep({ form, setField, timezoneInUse, ready, saving, loadError, loadBranding, saveError, onSave }) {
  return (
    <form onSubmit={onSave} style={{ display: 'grid', gap: '.75rem' }}>
      <FormError error={saveError} fields={{ city_title: 'wiz-city-title', home_heading: 'wiz-home-heading', city_timezone: 'wiz-timezone' }} />
      <div className="field">
        <label htmlFor="wiz-city-title">Municipality / Organization Name</label>
        <input
          id="wiz-city-title"
          placeholder="e.g. City of Example"
          value={form.city_title}
          onChange={(e) => setField('city_title', e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="wiz-home-heading">Public Portal Welcome Heading</label>
        <input
          id="wiz-home-heading"
          placeholder={form.city_title.trim() ? `Welcome to ${form.city_title.trim()}` : 'City Services & Community Hub'}
          value={form.home_heading}
          onChange={(e) => setField('home_heading', e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="wiz-timezone">City Time Zone (used for deadlines and due dates)</label>
        <TimezoneSelect
          id="wiz-timezone"
          value={form.city_timezone}
          effective={timezoneInUse}
          onChange={(v) => setField('city_timezone', v)}
        />
      </div>
      {loadError && (
        <div className="error-msg" role="alert">
          The current settings could not be loaded. {loadError}{' '}
          <button type="button" className="btn sm" onClick={loadBranding}>Try again</button>
        </div>
      )}
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={saving || !ready}>
          {saving ? 'Saving…' : 'Save & Continue'}
        </BusyButton>
      </div>
    </form>
  );
}

export default function SetupWizardModal({ open, onClose, onNavigate }) {
  const showToast = useToast();
  const [step, setStep] = useState(0);
  const [saved, setSaved] = useState(null);
  const [form, setForm] = useState({ city_title: '', home_heading: '', city_timezone: '' });
  const [timezoneInUse, setTimezoneInUse] = useState('');
  const [loadError, setLoadError] = useState('');
  const [emailStatus, setEmailStatus] = useState('checking');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(/** @type {any} */ (null));

  const loadBranding = useCallback(async () => {
    setLoadError('');
    try {
      const b = await api('/api/branding');
      const current = {
        city_title: b.city_title || '',
        home_heading: b.home_heading || '',
        city_timezone: b.city_timezone || '',
      };
      setSaved(current);
      setForm(current);
      setTimezoneInUse(b.city_timezone_effective || '');
    } catch (err) {
      setLoadError(err.message || 'Could not load the current settings.');
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    loadBranding();
    setEmailStatus('checking');
    api('/api/integrations/email')
      .then((e) => setEmailStatus(e?.configured ? 'configured' : 'missing'))
      .catch(() => setEmailStatus('unknown'));
  }, [open, loadBranding]);

  if (!open) return null;

  const setField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));

  const saveBranding = async (e) => {
    e.preventDefault();
    if (saving || !saved) return;
    setSaveError(null);
    const changes = {};
    for (const [key, value] of Object.entries(form)) {
      if (value.trim() !== saved[key]) changes[key] = value.trim();
    }
    if (!Object.keys(changes).length) {
      setStep(1);
      return;
    }
    setSaving(true);
    try {
      await api('/api/branding', { method: 'PUT', body: JSON.stringify(changes) });
      setSaved({ ...saved, ...changes });
      showToast('City settings saved', 'ok');
      setStep(1);
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  };

  const seedLegal = async () => {
    setSaving(true);
    try {
      const res = await api('/api/pages/seed-legal-templates', { method: 'POST' });
      showToast(
        res.created?.length
          ? `Created ${res.created.length} draft legal/accessibility page(s). Review and publish them under City Pages.`
          : 'Legal & accessibility pages already present',
        'ok',
      );
    } catch (err) {
      showToast(err.message || 'Failed to seed legal pages', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalDialog
      ariaLabelledBy="setup-wizard-title"
      onClose={() => onClose?.()}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="setup-wizard-title" onClose={onClose}>Setup Wizard</ModalHeader>

        <div className="actions" style={{ flexWrap: 'wrap', marginBottom: '1rem' }}>
          {STEPS.map((s, idx) => (
            <button
              key={s.key}
              type="button"
              className={`btn sm${step === idx ? ' active' : ''}`}
              aria-current={step === idx ? 'step' : undefined}
              onClick={() => setStep(idx)}
            >
              {s.title}
            </button>
          ))}
        </div>

        {step === 0 && (
          <IdentityStep
            form={form} setField={setField} timezoneInUse={timezoneInUse} ready={Boolean(saved)} saving={saving}
            loadError={loadError} loadBranding={loadBranding} saveError={saveError} onSave={saveBranding}
          />
        )}

        {step === 1 && (
          <div style={{ display: 'grid', gap: '.75rem' }}>
            <p className="muted" style={{ margin: 0 }}>
              Enable only the modules your municipality uses (Agendas, Permits, Code Enforcement, Records, Calendar, Utilities, Forms, Codification).
            </p>
            <div className="actions">
              <button type="button" className="btn" onClick={() => { onClose?.(); onNavigate?.('#modules'); }}>
                Open Modules Manager
              </button>
              <button type="button" className="btn primary" onClick={() => setStep(2)}>Next</button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div style={{ display: 'grid', gap: '.75rem' }}>
            <p className="muted" style={{ margin: 0 }}>
              SMTP Email Status:{' '}
              <span className={`badge ${emailStatus === 'configured' ? 'active' : 'draft'}`}>
                {EMAIL_STATUS_LABELS[emailStatus]}
              </span>
            </p>
            <div className="actions">
              <button type="button" className="btn" onClick={() => { onClose?.(); onNavigate?.('#integrations'); }}>
                Configure SMTP &amp; Integrations
              </button>
              <button type="button" className="btn primary" onClick={() => setStep(3)}>Next</button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div style={{ display: 'grid', gap: '.75rem' }}>
            <p className="muted" style={{ margin: 0 }}>
              Publish standard Accessibility Statement (WCAG 2.1 AA), Privacy Policy, and Portal Terms of Use pages in one click.
            </p>
            <div className="actions">
              <BusyButton type="button" className="btn primary" busy={saving} onClick={seedLegal}>
                {saving ? 'Seeding…' : 'Seed Legal & Accessibility Pages'}
              </BusyButton>
              <button type="button" className="btn" onClick={() => setStep(4)}>Next</button>
            </div>
          </div>
        )}

        {step === 4 && (
          <div style={{ display: 'grid', gap: '.75rem' }}>
            <p className="muted" style={{ margin: 0 }}>
              Invite staff &amp; council members, or import existing parcels, contractors, and historical permits via CSV.
            </p>
            <div className="actions" style={{ flexWrap: 'wrap' }}>
              <button type="button" className="btn" onClick={() => { onClose?.(); onNavigate?.('#users'); }}>
                Manage Users
              </button>
              <button type="button" className="btn" onClick={() => { onClose?.(); onNavigate?.('#permits-review'); }}>
                Open Permits &amp; Parcels
              </button>
              <button type="button" className="btn primary" onClick={onClose}>
                Finish Setup
              </button>
            </div>
          </div>
        )}
      </div>
    </ModalDialog>
  );
}
