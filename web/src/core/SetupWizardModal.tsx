/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useCallback, useEffect, useState } from 'react';
import Tag from './Tag.jsx';
import type { FormEvent, ReactNode } from 'react';
import type { Navigate } from './componentTypes.js';
import ModalDialog, { useDialog } from './ModalDialog.jsx';
import ModalHeader from './ModalHeader.jsx';
import TimezoneSelect from './TimezoneSelect.jsx';
import { api } from './api.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';
import CloseDialogButton from './CloseDialogButton.jsx';
import LoadError from './LoadError.jsx';
import { counted } from './words.js';
import type { BrandingOut, EmailConfigOut, SeededPagesOut } from './apiTypes/index.js';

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
type CityForm = Record<'city_title' | 'home_heading' | 'city_timezone', string>;

interface IdentityStepProps {
  form: CityForm;
  setField: (key: keyof CityForm, value: string) => void;
  timezoneInUse: string;
  ready: boolean;
  saving: boolean;
  loadError: string;
  loadBranding: () => void;
  saveError: unknown;
  onSave: (event: FormEvent<HTMLFormElement>) => void;
}

function IdentityStep({ form, setField, timezoneInUse, ready, saving, loadError, loadBranding, saveError, onSave }: IdentityStepProps) {
  return (
    <form onSubmit={onSave} className="stack">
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
        <LoadError message={`The current settings could not be loaded. ${loadError}`} onRetry={loadBranding} />
      )}
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={saving || !ready}>
          {saving ? 'Saving…' : 'Save & Continue'}
        </BusyButton>
      </div>
    </form>
  );
}

/** Leave the wizard for a page. City settings typed in the first step and not saved are asked about. */
function OpenPage({ go, children }: { go: () => void; children: ReactNode }) {
  const { leave } = useDialog();
  return <button type="button" className="btn" onClick={() => leave(go)}>{children}</button>;
}

export default function SetupWizardModal({ onClose, onNavigate }: { onClose?: () => void; onNavigate?: Navigate }) {
  const showToast = useToast();
  const [step, setStep] = useState(0);
  const [saved, setSaved] = useState<CityForm | null>(null);
  const [form, setForm] = useState({ city_title: '', home_heading: '', city_timezone: '' });
  const [timezoneInUse, setTimezoneInUse] = useState('');
  const [loadError, setLoadError] = useState('');
  const [emailStatus, setEmailStatus] = useState('checking');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<unknown>(null);

  const loadBranding = useCallback(async () => {
    setLoadError('');
    try {
      const b = await api<BrandingOut>('/api/branding');
      const current = {
        city_title: b.city_title || '',
        home_heading: b.home_heading || '',
        city_timezone: b.city_timezone || '',
      };
      setSaved(current);
      setForm(current);
      setTimezoneInUse(b.city_timezone_effective || '');
    } catch (err) {
      setLoadError((err as Error).message || 'Could not load the current settings.'); // api() throws errors
    }
  }, []);

  useEffect(() => {
    void loadBranding();
    setEmailStatus('checking');
    api<EmailConfigOut>('/api/integrations/email')
      .then((e) => setEmailStatus(e?.configured ? 'configured' : 'missing'))
      .catch(() => setEmailStatus('unknown'));
  }, [loadBranding]);

  const goTo = (page: string) => { onClose?.(); onNavigate?.(page); };

  const setField = (key: keyof CityForm, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const saveBranding = async (e: FormEvent) => {
    e.preventDefault();
    if (saving || !saved) return;
    setSaveError(null);
    const changes: Partial<CityForm> = {};
    for (const [key, value] of Object.entries(form) as [keyof CityForm, string][]) { // entries() forgets the keys
      if (value.trim() !== saved[key]) changes[key] = value.trim();
    }
    if (!Object.keys(changes).length) {
      setStep(1);
      return;
    }
    setSaving(true);
    try {
      await api('/api/branding', { method: 'PUT', body: JSON.stringify(changes), opened: saved });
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
      const res = await api<SeededPagesOut>('/api/pages/seed-legal-templates', { method: 'POST' });
      showToast(
        res.created?.length
          ? `Created ${counted(res.created.length, 'draft legal/accessibility page')}. Review and publish them under City Pages.`
          : 'Legal & accessibility pages already present',
        'ok',
      );
    } catch (err) {
      showToast((err as Error).message || 'Failed to seed legal pages', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalDialog
      ariaLabelledBy="setup-wizard-title"
      onClose={() => onClose?.()}
      busy={saving}
      unsaved={Boolean(saved) && (Object.keys(form) as (keyof CityForm)[]).some((key) => form[key].trim() !== saved?.[key])}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="setup-wizard-title">Setup Wizard</ModalHeader>

        <div className="actions gap-below">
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
          <div className="stack">
            <p className="muted flush">
              Enable only the modules your municipality uses (Agendas, Permits, Code Enforcement, Records, Calendar, Utilities, Forms, Codification).
            </p>
            <div className="actions">
              <OpenPage go={() => goTo('#modules')}>
                Open Modules Manager
              </OpenPage>
              <button type="button" className="btn primary" onClick={() => setStep(2)}>Next</button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="stack">
            <p className="muted flush">
              SMTP Email Status:{' '}
              <Tag tone={emailStatus === 'configured' ? 'ok' : 'warn'}>
                {(EMAIL_STATUS_LABELS as Record<string, string>)[emailStatus]}
              </Tag>
            </p>
            <div className="actions">
              <OpenPage go={() => goTo('#integrations')}>
                Configure SMTP &amp; Integrations
              </OpenPage>
              <button type="button" className="btn primary" onClick={() => setStep(3)}>Next</button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="stack">
            <p className="muted flush">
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
          <div className="stack">
            <p className="muted flush">
              Invite staff &amp; council members, or import existing parcels, contractors, and historical permits via CSV.
            </p>
            <div className="actions">
              <OpenPage go={() => goTo('#users')}>
                Manage Users
              </OpenPage>
              <OpenPage go={() => goTo('#permits-review')}>
                Open Permits &amp; Parcels
              </OpenPage>
              <CloseDialogButton className="btn primary">Finish Setup</CloseDialogButton>
            </div>
          </div>
        )}
      </div>
    </ModalDialog>
  );
}
