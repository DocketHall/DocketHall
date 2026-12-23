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
import { confirmAction } from './ConfirmDialog.jsx';
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from './a11y.js';
import { api } from './api.js';
import { DEFAULT_THEME, THEME_PRESETS, applyTheme, getThemeContrastWarnings, footerColor } from './theme.js';
import RichTextEditor from './RichTextEditor.jsx';
import TimezoneSelect from './TimezoneSelect.jsx';
import { useUrlTab } from './useUrlTab.js';
import BusyButton from './BusyButton.jsx';
import { usePageTitle } from './pageTitle.js';
import { changedFields } from './formFields.js';

const GENERAL_TABS = ['identity', 'homepage', 'theme'];
const GENERAL_TABS_WITH_UPDATES = [...GENERAL_TABS, 'updates'];

const COLOR_FIELDS = [
  { key: 'theme_primary', label: 'Primary Accent (buttons, links, active tabs)' },
  { key: 'theme_secondary', label: 'Secondary Accent (borders, focus rings)' },
  { key: 'theme_tint', label: 'Soft Highlight (active sidebar item)' },
  { key: 'theme_bg', label: 'Page Background' },
  { key: 'theme_surface', label: 'Card & Sidebar Surface' },
  { key: 'theme_header_bg', label: 'Header Background' },
  { key: 'theme_footer_bg', label: 'Footer Background (blank matches the primary accent)' },
];

const THEME_KEYS = COLOR_FIELDS.map((f) => f.key);
const TEXT_KEYS = [
  'city_title', 'city_timezone', 'alert_title', 'alert_message', 'alert_link_url', 'alert_link_label', 'footer_text', 'footer_important_numbers',
  'city_website_url', 'city_website_label', 'directory_url', 'directory_label', 'home_heading', 'home_intro_body',
];

const themeOf = (form) => Object.fromEntries(THEME_KEYS.map((k) => [k, form[k] || DEFAULT_THEME[k]]));

/** @returns {Record<string, any>} the saved fields, by their API names */
function formFromBranding(b) {
  return {
    ...Object.fromEntries(TEXT_KEYS.map((k) => [k, b?.[k] || ''])),
    alert_enabled: !!b?.alert_enabled,
    alert_level: b?.alert_level || 'danger',
    home_hidden_cards: Array.isArray(b?.home_hidden_cards) ? b.home_hidden_cards : [],
    ...themeOf(b || {}),
  };
}

const BLANK_FORM = formFromBranding(null);

/** What differs from the saved settings, with the text settings trimmed as they will be sent. */
function changedSettings(before, after) {
  const trimmed = Object.entries(after).map(([key, value]) => [key, TEXT_KEYS.includes(key) ? value.trim() : value]);
  return changedFields(Object.fromEntries(trimmed), before);
}

export default function GeneralPrefsPage({ onBrandingChange, initialTab = '', user = null }) {
  const canManageInfra = user?.can_manage_infra !== false;
  const visibleTabs = canManageInfra ? GENERAL_TABS_WITH_UPDATES : GENERAL_TABS;
  // `saved` is what the server has; only fields that differ from it are sent on save.
  const [saved, setSaved] = useState(null);
  const [form, setForm] = useState(BLANK_FORM);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const latest = useRef({ saved: null, form: BLANK_FORM });
  useEffect(() => { latest.current = { saved, form }; }, [saved, form]);
  const setField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));
  const [tab, setTab] = useUrlTab('preferences-general', visibleTabs, 'identity', initialTab);
  usePageTitle({ identity: 'Identity & Footer', homepage: 'Homepage Text & Alerts', theme: 'Color Theme', updates: 'System Updates' }[tab]);
  const [timezoneInUse, setTimezoneInUse] = useState('');
  const [hasLogo, setHasLogo] = useState(false);
  const [logoVer, setLogoVer] = useState(() => Date.now());
  const [logoLoadErr, setLogoLoadErr] = useState(false);
  const [hasHero, setHasHero] = useState(false);
  const [heroVer, setHeroVer] = useState(() => Date.now());
  const [heroLoadErr, setHeroLoadErr] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });

  const loadBranding = useCallback(async () => {
    try {
      const b = await api('/api/branding');
      const next = formFromBranding(b);
      const { saved: prevSaved, form: prevForm } = latest.current;
      // Keep edits that have not been saved yet when something else reloads the page data.
      const unsaved = prevSaved ? changedSettings(prevSaved, prevForm) : {};
      setSaved(next);
      setForm({ ...next, ...unsaved });
      setTimezoneInUse(b.city_timezone_effective || '');
      setHasLogo(!!b.has_city_logo);
      setLogoLoadErr(false);
      setHasHero(!!b.has_hero_image);
      setHeroLoadErr(false);
      setLoadError('');
    } catch (err) {
      setLoadError(err.message || 'Could not load the current settings.');
    }
  }, []);

  useEffect(() => {
    loadBranding();
  }, [loadBranding]);

  useEffect(() => {
    const onAiAction = () => { loadBranding(); };
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadBranding]);

  // A previewed theme that was not saved ends with the page.
  useEffect(() => () => {
    if (latest.current.saved) applyTheme(themeOf(latest.current.saved));
  }, []);

  const uploadLogoFile = async (file) => {
    if (!file) return;
    setMsg({ text: 'Uploading logo...', isError: false });
    try {
      const fd = new FormData();
      fd.append('file', file);
      const data = await api('/api/branding/logo', { method: 'POST', body: fd });
      const ver = Date.now();
      setHasLogo(!!data.has_city_logo);
      setLogoVer(ver);
      setLogoLoadErr(false);
      setMsg({ text: 'City logo uploaded.', isError: false });
      onBrandingChange?.({ cityTitle: data.city_title ?? form.city_title, hasLogo: !!data.has_city_logo, logoVer: ver });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    }
  };

  const uploadHeroFile = async (file) => {
    if (!file) return;
    setMsg({ text: 'Uploading hero banner...', isError: false });
    try {
      const fd = new FormData();
      fd.append('file', file);
      const data = await api('/api/branding/hero', { method: 'POST', body: fd });
      const ver = Date.now();
      setHasHero(!!data.has_hero_image);
      setHeroVer(ver);
      setHeroLoadErr(false);
      setMsg({ text: 'Hero banner image uploaded.', isError: false });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    }
  };

  const handleRemoveHero = async () => {
    if (!(await confirmAction({ message: 'Remove the hero banner image? You will need to upload it again to restore it.', confirmLabel: 'Remove', danger: true }))) return;
    setMsg({ text: '', isError: false });
    try {
      const saved = await api('/api/branding/hero', { method: 'DELETE' });
      setHasHero(!!saved.has_hero_image);
      setHeroVer(Date.now());
      setHeroLoadErr(false);
      setMsg({ text: 'Hero banner image removed.', isError: false });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    }
  };

  const handleRemoveLogo = async () => {
    if (!(await confirmAction({ message: 'Remove the city logo? You will need to upload it again to restore it.', confirmLabel: 'Remove', danger: true }))) return;
    setMsg({ text: '', isError: false });
    try {
      const saved = await api('/api/branding/logo', { method: 'DELETE' });
      const ver = Date.now();
      setHasLogo(!!saved.has_city_logo);
      setLogoVer(ver);
      setLogoLoadErr(false);
      setMsg({ text: 'City logo removed.', isError: false });
      onBrandingChange?.({ cityTitle: saved.city_title ?? form.city_title, hasLogo: !!saved.has_city_logo, logoVer: ver });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!saved) return;
    const changes = changedSettings(saved, form);
    if (!Object.keys(changes).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setMsg({ text: '', isError: false });
    setSaving(true);
    try {
      const res = await api('/api/branding', { method: 'PUT', body: JSON.stringify(changes) });
      const next = formFromBranding(res);
      setSaved(next);
      setForm(next);
      setTimezoneInUse(res.city_timezone_effective || '');
      applyTheme(themeOf(next));
      setMsg({ text: 'General preferences saved.', isError: false });
      onBrandingChange?.({ cityTitle: next.city_title, hasLogo, logoVer });
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
      setSaving(false);
    }
  };

  return (
    <section id="section-preferences-general">
      <h1>General &amp; Branding</h1>
      <div className="tabs" role="tablist" aria-label="General settings sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'identity'} {...tabAttrs('prefs', 'identity', tab)} tabIndex={tab === 'identity' ? 0 : -1} type="button" className={`btn sm${tab === 'identity' ? ' active' : ''}`} onClick={() => setTab('identity')}>
          Identity &amp; Footer
        </button>
        <button role="tab" aria-selected={tab === 'homepage'} {...tabAttrs('prefs', 'homepage', tab)} tabIndex={tab === 'homepage' ? 0 : -1} type="button" className={`btn sm${tab === 'homepage' ? ' active' : ''}`} onClick={() => setTab('homepage')}>
          Homepage Text &amp; Alerts
        </button>
        <button role="tab" aria-selected={tab === 'theme'} {...tabAttrs('prefs', 'theme', tab)} tabIndex={tab === 'theme' ? 0 : -1} type="button" className={`btn sm${tab === 'theme' ? ' active' : ''}`} onClick={() => setTab('theme')}>
          Color Theme
        </button>
        {canManageInfra && (
          <button role="tab" aria-selected={tab === 'updates'} {...tabAttrs('prefs', 'updates', tab)} tabIndex={tab === 'updates' ? 0 : -1} type="button" className={`btn sm${tab === 'updates' ? ' active' : ''}`} onClick={() => setTab('updates')}>
            System Updates
          </button>
        )}
      </div>
      <div {...tabPanelAttrs('prefs', tab)}>

      {tab !== 'updates' && (
        <div className="card">
          {loadError && (
            <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
              The current settings could not be loaded, so nothing can be saved yet. {loadError}{' '}
              <button type="button" className="btn sm" onClick={loadBranding}>Try again</button>
            </div>
          )}
          <form onSubmit={handleSave}>
            {tab === 'identity' && (
              <>
                <h2 className="sr-only">City Identity</h2>
                <p className="muted" style={{ marginTop: 0 }}>
                  Site-wide city branding, logo, and public portal footer links.
                </p>
                <div className="settings-section-row">
                  <div className="settings-section-meta">
                    <h2 style={{ margin: '0 0 .25rem', fontSize: '.96rem', fontWeight: 600, color: 'var(--cd-slate-900)' }}>City Title</h2>
                    <p>Appears before DocketHall in page headers and browser titles.</p>
                  </div>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label htmlFor="pref-city-title">City Title (appears before DocketHall at the top of each page)</label>
                    <input
                      id="pref-city-title"
                      placeholder="e.g. City of Northfield"
                      value={form.city_title}
                      onChange={(e) => setField('city_title', e.target.value)}
                    />
                  </div>
                </div>
                <div className="settings-section-row">
                  <div className="settings-section-meta">
                    <h2 style={{ margin: '0 0 .25rem', fontSize: '.96rem', fontWeight: 600, color: 'var(--cd-slate-900)' }}>Time Zone</h2>
                    <p>Decides what counts as &quot;today&quot; for deadlines, due dates, and public postings.</p>
                  </div>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label htmlFor="pref-city-timezone">City Time Zone</label>
                    <TimezoneSelect
                      id="pref-city-timezone"
                      value={form.city_timezone}
                      effective={timezoneInUse}
                      onChange={(v) => setField('city_timezone', v)}
                    />
                  </div>
                </div>
                <div className="settings-section-row">
                  <div className="settings-section-meta">
                    <h2 style={{ margin: '0 0 .25rem', fontSize: '.96rem', fontWeight: 600, color: 'var(--cd-slate-900)' }}>City Logo</h2>
                    <p>Prints on the public portal header, Agenda packets, and Permit PDFs.</p>
                  </div>
                  <div className="field" style={{ marginBottom: 0 }}>
                    <label htmlFor="pref-logo-file">City Logo (prints on first page &amp; page header)</label>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
                    {hasLogo && !logoLoadErr && (
                      <img
                        id="pref-logo-preview"
                        alt="City Logo"
                        src={`/api/branding/logo?t=${logoVer}`}
                        onError={() => setLogoLoadErr(true)}
                        style={{ maxHeight: '72px', maxWidth: '220px', border: '1px solid var(--cd-steel-line-strong)', borderRadius: '4px', padding: '4px', background: 'var(--cd-white)' }}
                      />
                    )}
                    {hasLogo && logoLoadErr && (
                      <span className="muted" role="status" style={{ fontSize: '.84rem' }}>
                        Logo image unavailable — upload a replacement or remove.
                      </span>
                    )}
                    <input
                      id="pref-logo-file"
                      type="file"
                      accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
                      style={{ width: 'auto' }}
                      onChange={async (e) => {
                        const f = e.target.files?.[0];
                        await uploadLogoFile(f);
                        e.target.value = '';
                      }}
                    />
                    {hasLogo && (
                      <button type="button" id="pref-logo-remove" className="btn sm danger" onClick={handleRemoveLogo}>
                        Remove Logo
                      </button>
                    )}
                  </div>
                  <div
                    id="pref-logo-drop"
                    className={`drop-zone${dragOver ? ' drag-over' : ''}`}
                    style={{ marginTop: '.5rem' }}
                    onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                    onDragLeave={() => setDragOver(false)}
                    onDrop={async (e) => {
                      e.preventDefault();
                      setDragOver(false);
                      const f = e.dataTransfer?.files?.[0];
                      if (f) await uploadLogoFile(f);
                    }}
                  >
                    Drag &amp; drop a city logo image (PNG, JPG, GIF, WEBP) here
                  </div>
                </div>
                </div>
                <div className="field" style={{ marginBottom: '1.1rem' }}>
                  <label htmlFor="pref-hero-file">Public Portal Hero Banner Image (full-bleed welcome banner)</label>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
                    {hasHero && !heroLoadErr && (
                      <img
                        id="pref-hero-preview"
                        alt="Public Portal Hero Banner"
                        src={`/api/branding/hero?t=${heroVer}`}
                        onError={() => setHeroLoadErr(true)}
                        style={{ maxHeight: '90px', maxWidth: '280px', objectFit: 'cover', border: '1px solid var(--cd-steel-line-strong)', borderRadius: '6px' }}
                      />
                    )}
                    {hasHero && heroLoadErr && (
                      <span className="muted" role="status" style={{ fontSize: '.84rem' }}>
                        Hero banner image unavailable — upload a replacement or remove.
                      </span>
                    )}
                    <input
                      id="pref-hero-file"
                      type="file"
                      accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
                      style={{ width: 'auto' }}
                      onChange={async (e) => {
                        const f = e.target.files?.[0];
                        await uploadHeroFile(f);
                        e.target.value = '';
                      }}
                    />
                    {hasHero && (
                      <button type="button" id="pref-hero-remove" className="btn sm danger" onClick={handleRemoveHero}>
                        Remove Banner
                      </button>
                    )}
                  </div>
                  <div className="muted" style={{ fontSize: '.78rem', marginTop: '.25rem' }}>
                    Recommended: wide landscape image (1600×500px or larger, WebP/JPEG/PNG, up to 10 MB).
                  </div>
                </div>

                <h2 style={{ margin: '1.25rem 0 .4rem', fontSize: '1.05rem' }}>Public Portal Footer</h2>
                <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
                  Shown at the bottom of the Public Portal, Permits Portal, and City Code pages.
                </p>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="pref-footer-text">Footer Contact / Office Hours Text</label>
                  <textarea
                    id="pref-footer-text"
                    rows={2}
                    placeholder="e.g. City Hall · 101 Main St · Mon–Fri 8:00 AM–4:30 PM · (555) 123-4567"
                    value={form.footer_text}
                    onChange={(e) => setField('footer_text', e.target.value)}
                  />
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="pref-footer-numbers">Important Numbers (one per line: name | phone number)</label>
                  <textarea
                    id="pref-footer-numbers"
                    rows={4}
                    maxLength={2000}
                    placeholder={'Water Emergency | 555-123-4567\nSewer Emergency | 555-123-4568'}
                    value={form.footer_important_numbers}
                    onChange={(e) => setField('footer_important_numbers', e.target.value)}
                  />
                  <div className="muted" style={{ fontSize: '.78rem', marginTop: '.25rem' }}>911 is always listed first.</div>
                </div>
                <div className="row" style={{ marginBottom: '1.1rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 220 }}>
                    <label htmlFor="pref-city-website-url">Main City Website URL (optional)</label>
                    <input
                      id="pref-city-website-url"
                      type="url"
                      placeholder="https://www.cityofexample.gov"
                      value={form.city_website_url}
                      onChange={(e) => setField('city_website_url', e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="pref-city-website-label">Website Link Label (optional)</label>
                    <input
                      id="pref-city-website-label"
                      placeholder="Visit Main City Website"
                      value={form.city_website_label}
                      onChange={(e) => setField('city_website_label', e.target.value)}
                    />
                  </div>
                </div>
                <div className="row" style={{ marginBottom: '1.1rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 220 }}>
                    <label htmlFor="pref-directory-url">Contact / Directory URL (shown in Public Portal header, optional)</label>
                    <input
                      id="pref-directory-url"
                      type="url"
                      placeholder="https://www.cityofexample.gov/staff-directory/"
                      value={form.directory_url}
                      onChange={(e) => setField('directory_url', e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="pref-directory-label">Contact / Directory Label (optional)</label>
                    <input
                      id="pref-directory-label"
                      placeholder="Contact / Directory"
                      value={form.directory_label}
                      onChange={(e) => setField('directory_label', e.target.value)}
                    />
                  </div>
                </div>
              </>
            )}

            {tab === 'homepage' && (
              <>
                <h2 style={{ margin: '0 0 .4rem', fontSize: '1.05rem' }}>Public Portal Welcome &amp; Custom Page Text</h2>
                <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
                  Customize the welcome heading and rich intro text displayed on the Public Portal overview page. Manage main-page blog feed display under <strong>Blog &amp; Articles → Settings</strong>.
                </p>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="pref-home-heading">Portal Welcome Heading (blank uses default)</label>
                  <input
                    id="pref-home-heading"
                    placeholder={form.city_title.trim() ? `Welcome to ${form.city_title.trim()}` : 'City Services & Community Hub'}
                    value={form.home_heading}
                    onChange={(e) => setField('home_heading', e.target.value)}
                  />
                </div>
                <div style={{ marginBottom: '1.25rem' }}>
                  <RichTextEditor
                    id="pref-home-intro"
                    label="Custom Portal Page Text (blank uses default intro)"
                    rows={6}
                    placeholder="Add custom announcements, City Hall welcome notes, hours, or formatted links..."
                    value={form.home_intro_body}
                    onChange={(v) => setField('home_intro_body', v)}
                  />
                </div>

                <h2 style={{ margin: '1.25rem 0 .4rem', fontSize: '1.05rem' }}>Urgent Public Alert Banner</h2>
                <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
                  Display an urgent notice across the top of the Public Portal (e.g. snow emergency, water shutoff, or City Hall closure).
                </p>
                <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: '.75rem', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    style={{ width: 'auto' }}
                    checked={form.alert_enabled}
                    onChange={(e) => setField('alert_enabled', e.target.checked)}
                  />
                  <span>Show urgent alert banner on Public Portal</span>
                </label>
                <div className="row" style={{ marginBottom: '.75rem' }}>
                  <div className="field" style={{ minWidth: 160 }}>
                    <label htmlFor="pref-alert-level">Severity</label>
                    <select id="pref-alert-level" value={form.alert_level} onChange={(e) => setField('alert_level', e.target.value)}>
                      <option value="danger">Emergency (Red)</option>
                      <option value="warning">Advisory / Notice (Amber)</option>
                      <option value="info">Information (Blue)</option>
                    </select>
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 200 }}>
                    <label htmlFor="pref-alert-title">Short Title (optional)</label>
                    <input
                      id="pref-alert-title"
                      placeholder="e.g. Snow Emergency"
                      value={form.alert_title}
                      onChange={(e) => setField('alert_title', e.target.value)}
                    />
                  </div>
                </div>
                <div className="field" style={{ marginBottom: '.75rem' }}>
                  <label htmlFor="pref-alert-message">Alert Message</label>
                  <textarea
                    id="pref-alert-message"
                    rows={2}
                    placeholder="e.g. No street parking until 8:00 AM tomorrow for snow removal."
                    value={form.alert_message}
                    onChange={(e) => setField('alert_message', e.target.value)}
                  />
                </div>
                <div className="row" style={{ marginBottom: '1.1rem' }}>
                  <div className="field" style={{ flex: 2, minWidth: 220 }}>
                    <label htmlFor="pref-alert-link-url">Alert Link URL (optional)</label>
                    <input
                      id="pref-alert-link-url"
                      type="url"
                      placeholder="https://..."
                      value={form.alert_link_url}
                      onChange={(e) => setField('alert_link_url', e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="pref-alert-link-label">Link Label (optional)</label>
                    <input
                      id="pref-alert-link-label"
                      placeholder="More Details"
                      value={form.alert_link_label}
                      onChange={(e) => setField('alert_link_label', e.target.value)}
                    />
                  </div>
                </div>
              </>
            )}

            {tab === 'theme' && (
              <>
                <h2 style={{ margin: '0 0 .4rem', fontSize: '1.05rem' }}>Color Theme</h2>
                <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
                  Customize site-wide colors for both the Public Portal and the Staff Workspace.
                </p>
                <div className="actions" style={{ marginBottom: '.85rem' }}>
                  <span className="muted" style={{ fontSize: '.85rem' }}>Presets:</span>
                  {THEME_PRESETS.map((preset) => (
                    <button
                      key={preset.id}
                      type="button"
                      className="btn sm"
                      onClick={() => {
                        const next = { ...preset.colors };
                        setForm((prev) => ({ ...prev, ...next }));
                        applyTheme(next);
                      }}
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                    gap: '.75rem',
                    marginBottom: '1.25rem',
                  }}
                >
                  {COLOR_FIELDS.map(({ key, label }) => {
                    const val = form[key] || DEFAULT_THEME[key];
                    // A blank footer color is automatic, so the picker shows what the site will use.
                    const shown = key === 'theme_footer_bg' ? footerColor(themeOf(form)) : val;
                    const pickerVal = /^#[0-9a-f]{6}$/i.test(shown) ? shown : DEFAULT_THEME[key];
                    return (
                      <div key={key} className="field">
                        <label htmlFor={`pref-${key}`}>{label}</label>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '.45rem' }}>
                          <input
                            type="color"
                            aria-label={label}
                            value={pickerVal}
                            onChange={(e) => {
                              const next = { ...themeOf(form), [key]: e.target.value };
                              setForm((prev) => ({ ...prev, ...next }));
                              applyTheme(next);
                            }}
                            style={{ width: 42, height: 34, padding: 2, cursor: 'pointer', flexShrink: 0 }}
                          />
                          <input
                            id={`pref-${key}`}
                            value={val}
                            placeholder={key === 'theme_footer_bg' ? 'Automatic' : undefined}
                            maxLength={7}
                            onChange={(e) => {
                              const next = { ...themeOf(form), [key]: e.target.value };
                              setForm((prev) => ({ ...prev, ...next }));
                              if (/^#[0-9a-f]{6}$/i.test(e.target.value)) applyTheme(next);
                            }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>

                {(() => {
                  const contrastWarnings = getThemeContrastWarnings(themeOf(form));
                  if (!contrastWarnings.length) return null;
                  return (
                    <div
                      className="banner show"
                      role="alert"
                      style={{
                        background: 'var(--cd-amber-50)',
                        borderColor: 'var(--cd-amber-500)',
                        color: 'var(--cd-amber-800)',
                        flexDirection: 'column',
                        alignItems: 'flex-start',
                        gap: '.35rem',
                        marginBottom: '1rem',
                      }}
                    >
                      <strong>WCAG 2.1 AA Contrast Warning:</strong>
                      <ul style={{ margin: '0 0 0 1.2rem', padding: 0, fontSize: '.86rem' }}>
                        {contrastWarnings.map((w) => <li key={w}>{w}</li>)}
                      </ul>
                      <span style={{ fontSize: '.84rem' }}>Accent colors that are too light are darkened automatically on the site so buttons and links stay readable.</span>
                    </div>
                  );
                })()}
              </>
            )}

            <hr style={{ border: 0, borderTop: '1px solid var(--cd-slate-200)', margin: '1rem 0' }} />
            {(() => {
              const serviceCards = [
                ['agendas', 'Meeting Agendas & Minutes'],
                ['permits', 'Permits & Fees'],
                ['codification', 'City Code'],
                ['records', 'Public Records'],
                ['complaints', 'Report an Issue'],
                ['calendar', 'City Calendar'],
                ['reservations', 'Reservations & Rentals'],
                ['notices', 'News, Notices, Bids & Jobs'],
                ['blog', 'Blog & Community Updates'],
                ['directory', 'Directory, Locations & FAQs'],
                ['forms', 'Forms & Opinion Polls'],
                ['pages', 'City Info Pages & Quick Links'],
                ['utilities', 'Pay Utility Bill'],
                ['citations', 'Pay / Contest Citation'],
                ['transparency', 'City Transparency Snapshot & Performance Dashboard'],
              ];
              return (
                <>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem', marginBottom: '.35rem' }}>
                    <h2 style={{ margin: 0, fontSize: '.95rem' }}>Public Home Page Service Cards</h2>
                    <div style={{ display: 'flex', gap: '.4rem' }}>
                      <button
                        type="button"
                        className="btn sm"
                        onClick={() => setField('home_hidden_cards', [])}
                      >
                        Check All
                      </button>
                      <button
                        type="button"
                        className="btn sm"
                        onClick={() => setField('home_hidden_cards', serviceCards.map(([id]) => id))}
                      >
                        Uncheck All
                      </button>
                    </div>
                  </div>
                  <p className="muted" style={{ marginTop: 0, fontSize: '.85rem' }}>
                    Choose which service cards and tabs are visible on the public home page. Unchecking a card hides it from residents while keeping staff tools active.
                  </p>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: '.45rem .85rem', marginBottom: '1rem' }}>
                    {serviceCards.map(([id, label]) => {
                      const isVisible = !form.home_hidden_cards.includes(id);
                      return (
                        <label key={id} style={{ display: 'inline-flex', alignItems: 'center', gap: '.45rem', cursor: 'pointer', fontSize: '.88rem' }}>
                          <input
                            type="checkbox"
                            style={{ width: 'auto', flexShrink: 0 }}
                            checked={isVisible}
                            onChange={(e) => {
                              const checked = e.target.checked;
                              setForm((prev) => {
                                const others = prev.home_hidden_cards.filter((c) => c !== id);
                                return { ...prev, home_hidden_cards: checked ? others : [...others, id] };
                              });
                            }}
                          />
                          <span>{label}</span>
                        </label>
                      );
                    })}
                  </div>
                </>
              );
            })()}

            <BusyButton type="submit" className="btn primary" busy={!saved || saving}>
              {saving ? 'Saving…' : 'Save General Preferences'}
            </BusyButton>
            {msg.text && (
              <div className={msg.isError ? 'error-msg' : 'ok-msg'} role={msg.isError ? 'alert' : 'status'}>{msg.text}</div>
            )}
          </form>
        </div>
      )}

      {tab === 'updates' && canManageInfra && <SystemUpdatesCard />}
      </div>
    </section>
  );
}

function SystemUpdatesCard() {
  const [info, setInfo] = useState(null);
  const [loading, setLoading] = useState(false);
  const [triggering, setTriggering] = useState(false);
  const [err, setErr] = useState('');

  const loadUpdates = async () => {
    setLoading(true);
    setErr('');
    try {
      const data = await api('/api/system/updates');
      setInfo(data);
    } catch (e) {
      setErr(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadUpdates();
  }, []);

  const state = info?.upgrade_status?.state;
  useEffect(() => {
    if (state !== 'queued' && state !== 'running') return undefined;
    const t = setInterval(loadUpdates, 3000);
    return () => clearInterval(t);
  }, [state]);

  const startUpgrade = async () => {
    if (!(await confirmAction('Pull the latest DocketHall release from GitHub and restart services? Your database and uploaded files will be preserved.'))) {
      return;
    }
    setTriggering(true);
    setErr('');
    try {
      await api('/api/system/upgrade', { method: 'POST' });
      await loadUpdates();
    } catch (e) {
      setErr(e.message);
    } finally {
      setTriggering(false);
    }
  };

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>System Version &amp; Updates</h2>
          <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
            Check GitHub for newer DocketHall releases without affecting your database or uploaded files.
          </p>
        </div>
        <div className="actions">
          <BusyButton type="button" className="btn sm" busy={loading} onClick={loadUpdates}>
            {loading ? 'Checking…' : 'Check for Updates'}
          </BusyButton>
          {info?.upgrade_supported && (
            <BusyButton
              type="button"
              className="btn sm primary"
              busy={triggering || state === 'queued' || state === 'running'}
              onClick={startUpgrade}
            >
              {state === 'queued' || state === 'running' ? 'Upgrading…' : 'Upgrade Now'}
            </BusyButton>
          )}
        </div>
      </div>

      {err && <div className="error-msg" role="alert" style={{ marginBottom: '.65rem' }}>{err}</div>}

      {info && (
        <div style={{ fontSize: '.9rem', display: 'grid', gap: '.45rem' }}>
          <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', alignItems: 'center' }}>
            <div><strong>Running Commit:</strong> <code>{info.current_commit}</code></div>
            <div><strong>Latest on GitHub:</strong> <code>{info.latest_commit}</code></div>
            <div>
              {info.update_available ? (
                <span className="badge" style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>Update Available</span>
              ) : info.current_commit !== 'unknown' && info.latest_commit !== 'unknown' ? (
                <span className="badge active">Up to Date</span>
              ) : null}
            </div>
          </div>

          {info.github_error && (
            <div className="muted" style={{ fontSize: '.82rem' }}>GitHub check note: {info.github_error}</div>
          )}

          {info.upgrade_status && info.upgrade_status.state && info.upgrade_status.state !== 'idle' && (
            <div style={{ padding: '.55rem .75rem', borderRadius: 6, background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', fontSize: '.84rem' }}>
              <strong>Upgrade Status:</strong> {info.upgrade_status.state}
              {info.upgrade_status.message ? ` — ${info.upgrade_status.message}` : ''}
            </div>
          )}

          {info.upgrade_log && (
            <details>
              <summary style={{ cursor: 'pointer', fontSize: '.82rem', color: 'var(--cd-blue-600)' }}>View Upgrade Log</summary>
              <pre tabIndex={0} aria-label="Upgrade log" style={{ marginTop: '.4rem', padding: '.6rem', background: 'var(--cd-slate-900)', color: 'var(--cd-slate-200)', borderRadius: 6, fontSize: '.76rem', overflowX: 'auto', maxHeight: 240 }}>
                {info.upgrade_log}
              </pre>
            </details>
          )}

          {Array.isArray(info.recent_commits) && info.recent_commits.length > 0 && (
            <details style={{ marginTop: '.25rem' }}>
              <summary style={{ cursor: 'pointer', fontSize: '.84rem', color: 'var(--cd-blue-600)' }}>
                Recent GitHub Commits ({info.repo})
              </summary>
              <ul style={{ margin: '.4rem 0 0 1.1rem', padding: 0, fontSize: '.82rem', lineHeight: 1.55 }}>
                {info.recent_commits.map((c) => (
                  <li key={c.full_sha}>
                    <code>{c.sha}</code> — {c.message}
                  </li>
                ))}
              </ul>
            </details>
          )}

          {!info.upgrade_supported && (
            <div className="muted" style={{ fontSize: '.8rem', marginTop: '.25rem' }}>
              In-app 1-click upgrade activates automatically on VPS deployments installed via <code>scripts/install-vps.sh</code>.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
