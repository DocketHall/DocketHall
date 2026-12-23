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
import { useFeature } from '../../core/features.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api, formatTime12h, toTimeInputValue } from '../../core/api.js';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import LoadError from '../../core/LoadError.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import { useLoad } from '../../core/useLoad.js';

const AGENDA_PREF_TABS = ['cover', 'structure', 'templates', 'notifications'];

const AGENDA_NOTIFICATION_EVENTS = [
  {
    key: 'agendas_council_submission',
    label: 'New Council Submission',
    description: 'Triggered when a councilmember submits a proposed agenda item.',
  },
  {
    key: 'agendas_public_comment',
    label: 'New Public Comment on Agenda',
    description: 'Triggered when a resident submits an online public comment on a published agenda.',
  },
  {
    key: 'agendas_speaker_signup',
    label: 'New Public Speaker Sign-Up',
    description: 'Triggered when a resident signs up to speak on a published agenda.',
  },
  {
    key: 'agendas_finalized',
    label: 'Agenda Finalized',
    description: 'Triggered when an agenda is moved to a finalized status.',
  },
];

/** Preferences in the form the page edits and sends them. */
function toForm(prefs) {
  return {
    include_item_cover_sheets: !!prefs.include_item_cover_sheets,
    include_page_numbers: !!prefs.include_page_numbers,
    city_name: (prefs.city_name || '').trim(),
    meeting_location: (prefs.meeting_location || '').trim(),
    meeting_time: toTimeInputValue(prefs.meeting_time),
    other_notes: (prefs.other_notes || '').trim(),
    footer_disclosures: (prefs.footer_disclosures || '').trim(),
    bodies: Array.isArray(prefs.bodies) ? prefs.bodies : [],
    sections: Array.isArray(prefs.sections) ? prefs.sections : [],
    categories: (prefs.categories || []).map((c) => ({ name: c.name, warn_on_leave: !!c.warn_on_leave })),
    posting_notice_hours: Math.max(0, Number.parseInt(prefs.posting_notice_hours ?? 72, 10) || 0),
  };
}

export default function AgendaPrefsPage({ initialTab = '' }) {
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const [tab, setTab] = useUrlTab('preferences-agenda', AGENDA_PREF_TABS, 'cover', initialTab);
  const [coverSheets, setCoverSheets] = useState(true);
  const [pageNumbers, setPageNumbers] = useState(true);
  const [cityName, setCityName] = useState('');
  const [meetingLocation, setMeetingLocation] = useState('');
  const [meetingTime, setMeetingTime] = useState('');
  const [otherNotes, setOtherNotes] = useState('');
  const [footerDisclosures, setFooterDisclosures] = useState('');
  const [bodies, setBodies] = useState([]);
  const [sections, setSections] = useState([]);
  const [categories, setCategories] = useState([]);
  const [newBody, setNewBody] = useState('');
  const [newSection, setNewSection] = useState('');
  const [newCatName, setNewCatName] = useState('');
  const [newCatWarn, setNewCatWarn] = useState(false);
  const [postingNoticeHours, setPostingNoticeHours] = useState('72');
  const [templates, setTemplates] = useState([]);
  const [tplLoading, setTplLoading] = useState(true);
  const [msg, setMsg] = useState({ text: '', isError: false });
  const savedRef = useRef(null);
  const [loaded, setLoaded] = useState(false);
  const [loadErr, setLoadErr] = useState('');
  const [saving, setSaving] = useState(false);
  const [storedTime, setStoredTime] = useState('');
  const [tplErr, setTplErr] = useState('');

  usePageTitle({ cover: 'Cover Sheet & Timing', structure: 'Bodies, Sections & Categories', templates: 'Meeting Templates', notifications: 'Email Notifications' }[tab]);

  const loadTemplates = useCallback(async () => {
    setTplLoading(true);
    setTplErr('');
    try {
      const list = await api('/api/agendas/templates');
      setTemplates(Array.isArray(list) ? list : []);
    } catch (e) {
      setTplErr(e.message || 'Templates could not be loaded.');
    } finally {
      setTplLoading(false);
    }
  }, []);

  const fillForm = (prefs) => {
    const form = toForm(prefs);
    savedRef.current = form;
    setCoverSheets(form.include_item_cover_sheets);
    setPageNumbers(form.include_page_numbers);
    setCityName(form.city_name);
    setMeetingLocation(form.meeting_location);
    setMeetingTime(form.meeting_time);
    setStoredTime(prefs.meeting_time || '');
    setOtherNotes(form.other_notes);
    setFooterDisclosures(form.footer_disclosures);
    setBodies(form.bodies);
    setSections(form.sections);
    setCategories(form.categories);
    setPostingNoticeHours(String(form.posting_notice_hours));
  };

  const loadPrefs = useCallback(() => {
    setLoadErr('');
    api('/api/agendas/preferences')
      .then((prefs) => {
        fillForm(prefs);
        setLoaded(true);
      })
      .catch(e => setLoadErr(e.message || 'Preferences could not be loaded.'));
  }, []);

  useEffect(() => {
    loadPrefs();
    loadTemplates();
  }, [loadPrefs, loadTemplates]);

  const handleSave = async (e) => {
    e.preventDefault();
    const form = toForm({
      include_item_cover_sheets: coverSheets,
      include_page_numbers: pageNumbers,
      city_name: cityName,
      meeting_location: meetingLocation,
      meeting_time: meetingTime,
      other_notes: otherNotes,
      footer_disclosures: footerDisclosures,
      bodies,
      sections,
      categories,
      posting_notice_hours: postingNoticeHours,
    });
    const changed = Object.fromEntries(Object.entries(form).filter(
      ([name, value]) => JSON.stringify(value) !== JSON.stringify(savedRef.current[name]),
    ));
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setMsg({ text: '', isError: false });
    setSaving(true);
    try {
      fillForm(await api('/api/agendas/preferences', { method: 'PUT', body: JSON.stringify(changed) }));
      setMsg({ text: 'Preferences saved.', isError: false });
      announce('Preferences saved');
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      setSaving(false);
    }
  };

  const unreadableTime = Boolean(storedTime && !toTimeInputValue(storedTime));

  return (
    <section id="section-preferences-agenda">
      <h1>Agenda Preferences</h1>
      <div className="tabs" role="tablist" aria-label="Agenda settings sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'cover'} tabIndex={tab === 'cover' ? 0 : -1} type="button" className={`btn sm${tab === 'cover' ? ' active' : ''}`} onClick={() => setTab('cover')}>
          Cover Sheet &amp; Timing
        </button>
        <button role="tab" aria-selected={tab === 'structure'} tabIndex={tab === 'structure' ? 0 : -1} type="button" className={`btn sm${tab === 'structure' ? ' active' : ''}`} onClick={() => setTab('structure')}>
          Bodies, Sections &amp; Categories
        </button>
        <button role="tab" aria-selected={tab === 'templates'} tabIndex={tab === 'templates' ? 0 : -1} type="button" className={`btn sm${tab === 'templates' ? ' active' : ''}`} onClick={() => setTab('templates')}>
          Meeting Templates ({templates.length})
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>

      {(tab === 'cover' || tab === 'structure') && !loaded && (
        <div className="card">
          {loadErr ? <LoadError message={loadErr} onRetry={loadPrefs} /> : <div role="status" className="muted">Loading…</div>}
        </div>
      )}

      {(tab === 'cover' || tab === 'structure') && loaded && (
      <div className="card">
        <form onSubmit={handleSave}>
          {tab === 'cover' && (
          <>
          <p className="muted" style={{ marginTop: 0 }}>
            These settings apply to all agendas when generating a PDF packet.
          </p>
          <label style={{ display: 'flex', alignItems: 'center', gap: '.55rem', marginBottom: '.75rem', cursor: 'pointer' }}>
            <input type="checkbox" style={{ width: 'auto' }} checked={coverSheets} onChange={(e) => setCoverSheets(e.target.checked)} />
            <span>Include a cover sheet before each agenda item (with the item title and TOC page number pointing to the cover sheet)</span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: '.55rem', marginBottom: '1.25rem', cursor: 'pointer' }}>
            <input type="checkbox" style={{ width: 'auto' }} checked={pageNumbers} onChange={(e) => setPageNumbers(e.target.checked)} />
            <span>Add agenda page numbers to each page (e.g. Page 1 of 18)</span>
          </label>

          <h2 style={{ margin: '1rem 0 .75rem', fontSize: '1rem' }}>Cover Sheet Details</h2>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: '200px' }}>
              <label htmlFor="pref-city-name">City Name</label>
              <input id="pref-city-name" placeholder="e.g. City of Northfield" value={cityName} onChange={(e) => setCityName(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '220px' }}>
              <label htmlFor="pref-meeting-location">Meeting Location</label>
              <input id="pref-meeting-location" placeholder="e.g. City Hall Council Chambers" value={meetingLocation} onChange={(e) => setMeetingLocation(e.target.value)} />
            </div>
            <div className="field" style={{ minWidth: '150px' }}>
              <label htmlFor="pref-meeting-time">Meeting Time</label>
              <input id="pref-meeting-time" type="time" aria-describedby={unreadableTime ? 'pref-meeting-time-hint' : undefined} value={meetingTime} onChange={(e) => setMeetingTime(e.target.value)} />
              {unreadableTime && <span id="pref-meeting-time-hint" className="muted" style={{ fontSize: '.8rem' }}>Currently &ldquo;{storedTime}&rdquo;; kept unless you pick a time.</span>}
            </div>
          </div>
          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="pref-other-notes">Other Notes / Standing Information</label>
            <textarea id="pref-other-notes" rows={2} placeholder="e.g. Televised live on Channel 12; public comment limited to 3 minutes" value={otherNotes} onChange={(e) => setOtherNotes(e.target.value)} />
          </div>
          <div className="field" style={{ marginBottom: '1.1rem' }}>
            <label htmlFor="pref-footer-disclosures">Page Footer / Accessibility &amp; Legal Disclosures</label>
            <textarea id="pref-footer-disclosures" rows={3} placeholder="e.g. Auxiliary aids and services are available upon request 48 hours prior to the meeting." value={footerDisclosures} onChange={(e) => setFooterDisclosures(e.target.value)} />
          </div>

          <div className="field" style={{ maxWidth: 320, marginBottom: '1rem' }}>
            <label htmlFor="pref-notice-hours">Open-Meeting Posting Notice Window (hours, 0 disables)</label>
            <input
              id="pref-notice-hours"
              type="number"
              min={0}
              max={720}
              value={postingNoticeHours}
              onChange={(e) => setPostingNoticeHours(e.target.value)}
            />
          </div>
          </>
          )}

          {tab === 'structure' && (
          <>
          <h2 style={{ margin: '0 0 .4rem', fontSize: '1rem' }}>Governing Bodies</h2>
          <p className="muted" style={{ margin: '0 0 .6rem' }}>
            Bodies available when creating or editing an agenda (e.g. City Council, Parks Committee).
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem', marginBottom: '.65rem' }}>
            {bodies.map((b, idx) => (
              <span key={b} className="badge neutral" style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', padding: '.25rem .55rem', fontSize: '.85rem' }}>
                {b}
                {bodies.length > 1 && (
                  <button
                    type="button"
                    aria-label={`Remove ${b}`}
                    style={{ border: 0, background: 'transparent', cursor: 'pointer', fontWeight: 700, minWidth: 24, minHeight: 24, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: 0, lineHeight: 1 }}
                    data-focus-group="pref-body"
                    onClick={(e) => { const restore = holdFocus(e.currentTarget); setBodies(prev => prev.filter((_, i) => i !== idx)); restore(); }}
                  >
                    &times;
                  </button>
                )}
              </span>
            ))}
          </div>
          <div className="row" style={{ marginBottom: '1.1rem' }}>
            <div className="field" style={{ minWidth: '220px' }}>
              <label className="labelled-field">
                <span>Add governing body</span>
                <input aria-label="Add governing body (e.g. Finance Committee)"
                  placeholder="Add governing body (e.g. Finance Committee)"
                  value={newBody}
                  onChange={(e) => setNewBody(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      const v = newBody.trim();
                      if (v && !bodies.includes(v)) setBodies(prev => [...prev, v]);
                      setNewBody('');
                    }
                  }}
                />
              </label>
            </div>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                const v = newBody.trim();
                if (v && !bodies.includes(v)) setBodies(prev => [...prev, v]);
                setNewBody('');
              }}
            >
              Add Body
            </button>
          </div>

          <h2 style={{ margin: '1rem 0 .4rem', fontSize: '1rem' }}>Agenda Sections</h2>
          <p className="muted" style={{ margin: '0 0 .6rem' }}>
            Suggested section headings when adding or editing agenda items (e.g. Consent, Old Business, New Business).
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem', marginBottom: '.65rem' }}>
            {sections.map((s, idx) => (
              <span key={s} className="badge neutral" style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', padding: '.25rem .55rem', fontSize: '.85rem' }}>
                {s}
                <button
                  type="button"
                  aria-label={`Remove ${s}`}
                  style={{ border: 0, background: 'transparent', cursor: 'pointer', fontWeight: 700, minWidth: 24, minHeight: 24, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: 0, lineHeight: 1 }}
                  data-focus-group="pref-section"
                    onClick={(e) => { const restore = holdFocus(e.currentTarget); setSections(prev => prev.filter((_, i) => i !== idx)); restore(); }}
                >
                  &times;
                </button>
              </span>
            ))}
          </div>
          <div className="row" style={{ marginBottom: '1.1rem' }}>
            <div className="field" style={{ minWidth: '220px' }}>
              <label className="labelled-field">
                <span>Add section</span>
                <input aria-label="Add section (e.g. Executive Session)"
                  placeholder="Add section (e.g. Executive Session)"
                  value={newSection}
                  onChange={(e) => setNewSection(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      const v = newSection.trim();
                      if (v && !sections.includes(v)) setSections(prev => [...prev, v]);
                      setNewSection('');
                    }
                  }}
                />
              </label>
            </div>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                const v = newSection.trim();
                if (v && !sections.includes(v)) setSections(prev => [...prev, v]);
                setNewSection('');
              }}
            >
              Add Section
            </button>
          </div>

          <h2 style={{ margin: '1rem 0 .4rem', fontSize: '1rem' }}>Agenda Categories</h2>
          <p className="muted" style={{ margin: '0 0 .6rem' }}>
            Categories shown in Manage Agendas. Moving an agenda into a category marked &ldquo;Final&rdquo; finalizes and publishes it: its items can no longer be changed, and only an administrator can move it out again.
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem', marginBottom: '.65rem' }}>
            {categories.map((cat, idx) => (
              <div key={cat.name} className="between" style={{ padding: '.45rem .65rem', background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: '6px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
                  <strong>{cat.name}</strong>
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.85rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      aria-label={`Final: ${cat.name}`}
                      style={{ width: 'auto' }}
                      checked={!!cat.warn_on_leave}
                      onChange={(e) => { const { checked } = e.target; setCategories(prev => prev.map((c, i) => (i === idx ? { ...c, warn_on_leave: checked } : c))); }}
                    />
                    <span>Final</span>
                  </label>
                </div>
                {categories.length > 1 && (
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Remove ${cat.name || `category ${idx + 1}`}`}
                    data-focus-group="pref-category"
                    onClick={(e) => { const restore = holdFocus(e.currentTarget); setCategories(prev => prev.filter((_, i) => i !== idx)); restore(); }}
                  >
                    Remove
                  </button>
                )}
              </div>
            ))}
          </div>
          <div className="row" style={{ marginBottom: '1.1rem', alignItems: 'center' }}>
            <div className="field" style={{ minWidth: '220px' }}>
              <label className="labelled-field">
                <span>Add category</span>
                <input aria-label="Add category (e.g. Archived Agendas)"
                  placeholder="Add category (e.g. Archived Agendas)"
                  value={newCatName}
                  onChange={(e) => setNewCatName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      const v = newCatName.trim();
                      if (v && !categories.some(c => c.name === v)) {
                        setCategories(prev => [...prev, { name: v, warn_on_leave: newCatWarn }]);
                      }
                      setNewCatName('');
                      setNewCatWarn(false);
                    }
                  }}
                />
              </label>
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontSize: '.88rem', cursor: 'pointer' }}>
              <input type="checkbox" aria-label="Final: new category" style={{ width: 'auto' }} checked={newCatWarn} onChange={(e) => setNewCatWarn(e.target.checked)} />
              <span>Final</span>
            </label>
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                const v = newCatName.trim();
                if (v && !categories.some(c => c.name === v)) {
                  setCategories(prev => [...prev, { name: v, warn_on_leave: newCatWarn }]);
                }
                setNewCatName('');
                setNewCatWarn(false);
              }}
            >
              Add Category
            </button>
          </div>
          </>
          )}

          <BusyButton type="submit" className="btn primary" busy={saving}>Save Preferences</BusyButton>
          {msg.text && !msg.isError && <div className="ok-msg" role="status">{msg.text}</div>}
          <FormError
            error={msg.isError ? (msg.error || msg.text) : null}
            fields={{ city_name: 'pref-city-name', meeting_location: 'pref-meeting-location', meeting_time: 'pref-meeting-time', other_notes: 'pref-other-notes', footer_disclosures: 'pref-footer-disclosures', posting_notice_hours: 'pref-notice-hours' }}
          />
        </form>
      </div>
      )}

      {tab === 'templates' && (
      <>
      <div className="card">
        <h2>Meeting Templates</h2>
        <p className="muted" style={{ marginTop: 0 }}>
          Reusable templates available when creating a new agenda. You can also save any agenda as a template from its detail page.
        </p>
        {tplLoading && !templates.length ? (
          <div role="status" aria-live="polite" className="muted">Loading…</div>
        ) : tplErr ? (
          <LoadError message={tplErr} onRetry={loadTemplates} />
        ) : !templates.length ? (
          <div className="muted">No saved meeting templates.</div>
        ) : (
          <div role="region" tabIndex={0} aria-label="Meeting Templates" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Meeting Templates">
            <thead>
              <tr><th scope="col">Template Name</th><th scope="col">Body</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Actions</th></tr>
            </thead>
            <tbody>
              {templates.map(t => (
                <tr key={t.id}>
                  <td>{t.name}</td>
                  <td>{t.body || '—'}</td>
                  <td>{t.meeting_time ? formatTime12h(t.meeting_time) : '—'}</td>
                  <td>{t.item_count}</td>
                  <td>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Delete template ${t.name}`}
                      data-focus-group="meeting-template"
                      onClick={async (e) => {
                        const restore = holdFocus(e.currentTarget);
                        if (!(await confirmAction(`Delete template "${t.name}"?`))) return;
                        await api(`/api/agendas/templates/${t.id}`, { method: 'DELETE' });
                        await loadTemplates();
                        announce(`Deleted template ${t.name}`);
                        restore();
                      }}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
        )}
      </div>
      <DocumentTemplatesCard />
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="agendas"
        title="Agenda Email Notifications"
        events={AGENDA_NOTIFICATION_EVENTS.filter((e) => proposalsOn || e.key !== 'agendas_council_submission')}
      />
      )}
    </section>
  );
}

function DocumentTemplatesCard() {
  const [docTemplates, setDocTemplates] = useState([]);
  const [editing, setEditing] = useState(null);
  const [newName, setNewName] = useState('');
  const [newKind, setNewKind] = useState('resolution');
  const [newBody, setNewBody] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [createErr, setCreateErr] = useState(null);
  const editHeadingRef = useViewFocus(editing?.id);

  const fetchTemplates = useCallback(async () => {
    setDocTemplates(await api('/api/agendas/doc-templates'));
  }, []);
  const { loading, loadError: loadErr, reload: load } = useLoad(fetchTemplates, 'The templates could not be loaded.');

  return (
    <div className="card" style={{ marginTop: '1rem' }}>
      <h2>Document Templates (Resolutions &amp; Ordinances)</h2>
      <p className="muted" style={{ marginTop: 0 }}>
        Customize boilerplate templates for Resolutions, Ordinances, Proclamations, and Staff Memos.
        Supported placeholders: <code>{'{{city_name}}'}</code>, <code>{'{{doc_number}}'}</code>, <code>{'{{title}}'}</code>, <code>{'{{meeting_date}}'}</code>, <code>{'{{effective_date}}'}</code>.
      </p>
      {loading && !docTemplates.length ? (
        <div role="status" aria-live="polite" className="muted">Loading…</div>
      ) : (
        <div className="stack" style={{ gap: '.75rem', marginBottom: '1rem' }}>
          {docTemplates.map((t) => (
            <div key={t.id} style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 6, padding: '.75rem', background: 'var(--cd-slate-50)' }}>
              {editing?.id === t.id ? (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setErr('');
                    setMsg('');
                    try {
                      await api(`/api/agendas/doc-templates/${t.id}`, {
                        method: 'PATCH',
                        body: JSON.stringify({
                          name: editing.name,
                          doc_kind: editing.doc_kind,
                          description: editing.description,
                          body_template: editing.body_template,
                        }),
                      });
                      setEditing(null);
                      setMsg(`Saved "${editing.name}".`);
                      announce(`Saved template ${editing.name}`);
                      await load();
                    } catch (error) {
                      setErr(error);
                    }
                  }}
                >
                  <h3 ref={editHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: '1rem' }}>Edit {t.name}</h3>
                  <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
                    <div className="field" style={{ flex: 2 }}>
                      <label htmlFor="agendaprefspage-name">Name (required)</label>
                      <input id="agendaprefspage-name" required value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
                    </div>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="agendaprefspage-kind">Kind</label>
                      <select id="agendaprefspage-kind" value={editing.doc_kind} onChange={(e) => setEditing({ ...editing, doc_kind: e.target.value })}>
                        <option value="resolution">resolution</option>
                        <option value="ordinance">ordinance</option>
                        <option value="proclamation">proclamation</option>
                        <option value="memo">memo</option>
                      </select>
                    </div>
                  </div>
                  <div className="field" style={{ marginBottom: '.5rem' }}>
                    <label htmlFor="agendaprefspage-template-body">Template Body (required)</label>
                    <textarea id="agendaprefspage-template-body" rows={6} required value={editing.body_template} onChange={(e) => setEditing({ ...editing, body_template: e.target.value })} />
                  </div>
                  <div className="actions">
                    <button type="submit" className="btn sm primary">Save Template</button>
                    <button type="button" className="btn sm" onClick={() => setEditing(null)}>Cancel</button>
                  </div>
                  <FormError error={err} fields={{ name: 'agendaprefspage-name', doc_kind: 'agendaprefspage-kind', body_template: 'agendaprefspage-template-body' }} />
                </form>
              ) : (
                <div className="between" style={{ alignItems: 'flex-start', gap: '1rem' }}>
                  <div>
                    <strong>{t.name}</strong> <span className="badge">{t.doc_kind}</span>
                    {t.description && <div className="muted" style={{ fontSize: '.85rem', marginTop: '.2rem' }}>{t.description}</div>}
                  </div>
                  <div className="actions">
                    <button type="button" className="btn sm" aria-label={`Edit ${t.name}`} data-focus-key={`doctpl-edit-${t.id}`} onClick={() => setEditing({ ...t })}>Edit</button>
                    {!t.is_system && (
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete ${t.name}`}
                        data-focus-group="doc-template"
                        onClick={async (e) => {
                          const restore = holdFocus(e.currentTarget);
                          if (!(await confirmAction(`Delete document template "${t.name}"?`))) return;
                          await api(`/api/agendas/doc-templates/${t.id}`, { method: 'DELETE' });
                          await load();
                          announce(`Deleted template ${t.name}`);
                          restore();
                        }}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <details>
        <summary style={{ cursor: 'pointer', fontWeight: 600 }}>+ Create New Document Template</summary>
        <form
          style={{ marginTop: '.6rem' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setCreateErr(null);
            setMsg('');
            try {
              await api('/api/agendas/doc-templates', {
                method: 'POST',
                body: JSON.stringify({ name: newName.trim(), doc_kind: newKind, body_template: newBody }),
              });
              setNewName('');
              setNewBody('');
              setMsg('Created document template.');
              await load();
            } catch (error) {
              setCreateErr(error);
            }
          }}
        >
          <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
            <div className="field" style={{ flex: 2 }}>
              <label htmlFor="agendaprefspage-template-name">Template Name (required)</label>
              <input id="agendaprefspage-template-name" required placeholder="e.g. Budget Amendment Resolution" value={newName} onChange={(e) => setNewName(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1 }}>
              <label htmlFor="agendaprefspage-kind-2">Kind</label>
              <select id="agendaprefspage-kind-2" value={newKind} onChange={(e) => setNewKind(e.target.value)}>
                <option value="resolution">resolution</option>
                <option value="ordinance">ordinance</option>
                <option value="proclamation">proclamation</option>
                <option value="memo">memo</option>
              </select>
            </div>
          </div>
          <div className="field" style={{ marginBottom: '.5rem' }}>
            <label htmlFor="agendaprefspage-template-body-2">Template Body (required)</label>
            <textarea id="agendaprefspage-template-body-2" rows={5} required placeholder="WHEREAS, ..." value={newBody} onChange={(e) => setNewBody(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Create Template</button>
          <FormError error={createErr} fields={{ name: 'agendaprefspage-template-name', doc_kind: 'agendaprefspage-kind-2', body_template: 'agendaprefspage-template-body-2' }} />
        </form>
      </details>
      {loadErr && <LoadError message={loadErr} onRetry={load} />}
      {msg && <div role="status" className="ok-msg" style={{ marginTop: '.5rem' }}>{msg}</div>}
      {err && !editing && <div role="alert" className="error-msg" style={{ marginTop: '.5rem' }}>{typeof err === 'string' ? err : err.message}</div>}
    </div>
  );
}
