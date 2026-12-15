/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useEffect, useState } from 'react';
import ModalDialog from './ModalDialog.jsx';
import { api } from './api.js';
import { useToast } from './toast.jsx';

const STEPS = [
  { key: 'identity', title: '1. City Identity' },
  { key: 'modules', title: '2. Modules' },
  { key: 'email', title: '3. Email & Alerts' },
  { key: 'legal', title: '4. Legal & Accessibility' },
  { key: 'launch', title: '5. Team & Migration' },
];

export default function SetupWizardModal({ open, onClose, onNavigate }) {
  const showToast = useToast();
  const [step, setStep] = useState(0);
  const [cityTitle, setCityTitle] = useState('');
  const [tagline, setTagline] = useState('');
  const [emailConfigured, setEmailConfigured] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    api('/api/branding')
      .then((b) => {
        setCityTitle(b.city_title || '');
        setTagline(b.tagline || '');
      })
      .catch(() => {});
    api('/api/integrations/email')
      .then((e) => setEmailConfigured(Boolean(e?.configured || e?.smtp_host)))
      .catch(() => {});
  }, [open]);

  if (!open) return null;

  const saveBranding = async () => {
    setSaving(true);
    try {
      await api('/api/branding', {
        method: 'PUT',
        body: JSON.stringify({ city_title: cityTitle.trim(), tagline: tagline.trim() }),
      });
      showToast('City branding saved', 'ok');
      setStep(1);
    } catch (err) {
      showToast(err.message || 'Failed to save branding', 'error');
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
          ? `Created ${res.created.length} legal/accessibility page(s)`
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
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(15, 23, 42, 0.5)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1rem',
        zIndex: 1100,
      }}
    >
      <div className="card" style={{ width: '100%', maxWidth: 620, margin: 0 }}>
        <div className="between" style={{ marginBottom: '.75rem' }}>
          <h2 id="setup-wizard-title" style={{ margin: 0 }}>First-Run Municipal Setup Wizard</h2>
          <button type="button" className="btn sm" onClick={onClose}>Close</button>
        </div>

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
          <div style={{ display: 'grid', gap: '.75rem' }}>
            <div className="field">
              <label htmlFor="wiz-city-title">Municipality / Organization Name</label>
              <input
                id="wiz-city-title"
                placeholder="e.g. City of Millbrook"
                value={cityTitle}
                onChange={(e) => setCityTitle(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="wiz-tagline">Public Portal Tagline</label>
              <input
                id="wiz-tagline"
                placeholder="e.g. Official Agendas, Permits & Resident Services"
                value={tagline}
                onChange={(e) => setTagline(e.target.value)}
              />
            </div>
            <div className="actions">
              <button type="button" className="btn primary" disabled={saving} onClick={saveBranding}>
                {saving ? 'Saving…' : 'Save & Continue'}
              </button>
            </div>
          </div>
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
              <span className={`badge ${emailConfigured ? 'active' : 'draft'}`}>
                {emailConfigured ? 'Configured' : 'Not Configured'}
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
              <button type="button" className="btn primary" disabled={saving} onClick={seedLegal}>
                {saving ? 'Seeding…' : 'Seed Legal & Accessibility Pages'}
              </button>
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
