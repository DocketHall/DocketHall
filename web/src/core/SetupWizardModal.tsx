/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { useWatch } from 'react-hook-form';
import Tag from './Tag.jsx';
import type { ReactNode } from 'react';
import type { Navigate } from './componentTypes.js';
import ModalDialog, { useDialog } from './ModalDialog.jsx';
import ModalHeader from './ModalHeader.jsx';
import TimezoneSelect from './TimezoneSelect.jsx';
import { api } from './api.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import Form from './Form.jsx';
import { NOT_SENT, useAppForm } from './form.js';
import type { AppForm } from './form.js';
import CloseDialogButton from './CloseDialogButton.jsx';
import LoadError from './LoadError.jsx';
import { formPayload } from './formFields.js';
import { useApi } from './useApi.js';
import { counted } from './words.js';
import type { BrandingOut, EmailConfigOut, SavedBrandingOut, SeededPagesOut } from './apiTypes/index.js';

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

const NO_CITY: CityForm = { city_title: '', home_heading: '', city_timezone: '' };

interface IdentityStepProps {
  form: AppForm<CityForm>;
  timezoneInUse: string;
  ready: boolean;
  loadError: string;
  loadBranding: () => void;
}

function IdentityStep({ form, timezoneInUse, ready, loadError, loadBranding }: IdentityStepProps) {
  const [cityTitle, timezone] = useWatch({ control: form.control, name: ['city_title', 'city_timezone'] });
  return (
    <Form of={form} className="stack">
      <div className="field">
        <label htmlFor="wiz-city-title">Municipality / Organization Name</label>
        <input
          id="wiz-city-title"
          placeholder="e.g. City of Example"
          {...form.register('city_title')}
        />
      </div>
      <div className="field">
        <label htmlFor="wiz-home-heading">Public Portal Welcome Heading</label>
        <input
          id="wiz-home-heading"
          placeholder={cityTitle.trim() ? `Welcome to ${cityTitle.trim()}` : 'City Services & Community Hub'}
          {...form.register('home_heading')}
        />
      </div>
      <div className="field">
        <label htmlFor="wiz-timezone">City Time Zone (used for deadlines and due dates)</label>
        <TimezoneSelect
          id="wiz-timezone"
          value={timezone}
          effective={timezoneInUse}
          onChange={(v) => form.set('city_timezone', v)}
        />
      </div>
      {loadError && (
        <LoadError message={`The current settings could not be loaded. ${loadError}`} onRetry={loadBranding} />
      )}
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy || !ready}>
          {form.busy ? 'Saving…' : 'Save & Continue'}
        </BusyButton>
      </div>
    </Form>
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
  const { data: city, error: loadError, reload: loadBranding } = useApi<BrandingOut>('/api/branding', { once: true, fallback: 'Could not load the current settings.' });
  const email = useApi<EmailConfigOut>('/api/integrations/email');
  const emailStatus = email.data ? (email.data.configured ? 'configured' : 'missing') : email.error ? 'unknown' : 'checking';
  const [seeding, setSeeding] = useState(false);
  const form = useAppForm({
    values: formPayload(NO_CITY, city),
    send: async (_values, { changes, opened }) => {
      if (!city) return NOT_SENT;
      if (!Object.keys(changes).length) {
        setStep(1);
        return NOT_SENT;
      }
      const body = Object.fromEntries(Object.entries(changes).map(([key, value]) => [key, value.trim()]));
      return api<SavedBrandingOut>('/api/branding', { method: 'PUT', body: JSON.stringify(body), opened });
    },
    done: () => {
      showToast('City settings saved', 'ok');
      setStep(1);
    },
  });

  const goTo = (page: string) => { onClose?.(); onNavigate?.(page); };

  const seedLegal = async () => {
    setSeeding(true);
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
      setSeeding(false);
    }
  };

  return (
    <ModalDialog
      ariaLabelledBy="setup-wizard-title"
      onClose={() => onClose?.()}
      busy={form.busy || seeding}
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

        {/* Only hidden, so that closing the wizard from a later step still asks about what was typed here. */}
        <div hidden={step !== 0}>
          <IdentityStep
            form={form} timezoneInUse={city?.city_timezone_effective || ''} ready={Boolean(city)} loadError={loadError} loadBranding={loadBranding}
          />
        </div>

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
              <BusyButton type="button" className="btn primary" busy={seeding} onClick={seedLegal}>
                {seeding ? 'Seeding…' : 'Seed Legal & Accessibility Pages'}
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
