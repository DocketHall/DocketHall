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
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { linkedDocument } from '../../core/linkedDocument.js';
import RequestAccessibleVersionButton from '../../core/RequestAccessibleVersionButton.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { countFound, useResultAnnouncement } from '../../public/useResultAnnouncement.js';
import CustomFieldsRenderer, { answersFromContact, contactFromAnswers } from '../../core/CustomFieldsRenderer.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import RichTextContent from '../../core/RichTextContent.jsx';
import { isExternalHttpUrl, safeHttpUrl } from '../../core/safeUrl.js';
import { publicJson } from '../../public/publicJson.js';

export function PagesPublicTab({ me = null, initialItemId = '', onItemChange }) {
  const [data, setData] = useState({ pages: [], quick_links: [] });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState(null);
  const lastScrolledInitialRef = useRef('');

  const loadAbortRef = useRef(null);
  usePageTitle(data.pages.find((p) => p.id === openId)?.title
    || (initialItemId === 'accessibility-statement' ? 'Accessibility Statement' : ''));
  useResultAnnouncement(q, loading ? null : countFound(data.pages.length, 'page'));

  const load = useCallback(() => {
    loadAbortRef.current?.abort();
    const ctrl = new AbortController();
    loadAbortRef.current = ctrl;
    setLoading(true);
    setLoadError('');
    const qs = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : '';
    publicJson(`/api/pages/public${qs}`, { signal: ctrl.signal })
      .then((d) => {
        if (!ctrl.signal.aborted) {
          setData({ pages: d.pages || [], quick_links: d.quick_links || [] });
          setLoading(false);
        }
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !ctrl.signal.aborted) {
          setData((prev) => ({ ...prev, pages: [] }));
          setLoadError(err.message);
          setLoading(false);
        }
      });
  }, [q]);

  useEffect(() => {
    const t = setTimeout(() => load(), q ? 150 : 0);
    return () => {
      clearTimeout(t);
      loadAbortRef.current?.abort();
    };
  }, [load, q]);

  useEffect(() => {
    if (!initialItemId) {
      setOpenId(null);
      lastScrolledInitialRef.current = '';
      return;
    }
    const match = data.pages.find((p) => p.slug === initialItemId || String(p.id) === String(initialItemId));
    if (match) {
      setOpenId(match.id);
      if (lastScrolledInitialRef.current !== String(initialItemId)) {
        lastScrolledInitialRef.current = String(initialItemId);
        requestAnimationFrame(() => {
          const el = document.getElementById(`pub-page-card-${match.id}`);
          if (el) {
            const reduced = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
            el.scrollIntoView?.({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
            el.focus?.({ preventScroll: true });
          }
        });
      }
    }
  }, [initialItemId, data.pages]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {data.quick_links.length > 0 && (
        <div className="card">
          <h2 style={{ margin: '0 0 .65rem' }}>Quick Links</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 230px), 1fr))', gap: '.65rem' }}>
            {data.quick_links.map((l) => {
              const safeUrl = safeHttpUrl(l.url) || '#';
              const isExternal = isExternalHttpUrl(safeUrl);
              return (
                <a
                  key={l.id}
                  href={safeUrl}
                  target={isExternal ? '_blank' : undefined}
                  rel={isExternal ? 'noreferrer' : undefined}
                  style={{
                    display: 'block',
                    border: '1px solid var(--cd-border-interactive)',
                    borderRadius: 8,
                    padding: '.75rem',
                    background: 'var(--cd-slate-50)',
                    textDecoration: 'none',
                    color: 'inherit',
                  }}
                >
                  <strong style={{ color: 'var(--cd-primary)' }}>{l.label} <span aria-hidden="true">&rarr;</span></strong>
                  {l.description && <div className="muted" style={{ fontSize: '.83rem', marginTop: 3 }}>{l.description}</div>}
                  {isExternal && <span className="sr-only"> (opens in new tab)</span>}
                </a>
              );
            })}
          </div>
        </div>
      )}

      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <p className="muted" style={{ margin: 0 }}>
            Browse city guides, resident information, and community resources.
          </p>
          <input
            aria-label="Search city info pages"
            placeholder="Search city info…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            style={{ minWidth: 210 }}
          />
        </div>

        {!loading && !loadError && !q.trim() && initialItemId
          && !data.pages.some((p) => p.slug === initialItemId || String(p.id) === String(initialItemId)) && (
          <p role="status">
            {initialItemId === 'accessibility-statement'
              ? 'The city has not published its accessibility statement yet. If you need help using this site, or a document in another format, please contact City Hall.'
              : 'That page is not available. It may have been moved or removed.'}
          </p>
        )}

        {initialItemId === 'accessibility-statement' && (
          <p style={{ margin: '0 0 .75rem' }}>
            <RequestAccessibleVersionButton
              documentTitle="a city document"
              documentUrl="/pages/accessibility-statement"
              {...linkedDocument(window.location.search)}
              me={me}
            />
          </p>
        )}

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading city info pages…" />
        ) : loadError ? (
          <div role="alert" className="error-msg">
            City information could not be loaded: {loadError}{' '}
            <button type="button" className="btn sm" onClick={load}>Try Again</button>
          </div>
        ) : data.pages.length === 0 ? (
          <p className="muted" role="status">
            {q.trim() ? 'No city information pages match your search.' : 'No city information pages published yet.'}
          </p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.65rem' }}>
            {data.pages.map((p) => {
              const isOpen = openId === p.id;
              return (
                <div
                  key={p.id}
                  id={`pub-page-card-${p.id}`}
                  tabIndex={isOpen ? -1 : undefined}
                  style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.85rem 1rem', background: 'var(--cd-white)', scrollMarginTop: '1rem' }}
                >
                  <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
                    <div>
                      <span className="badge neutral" style={{ marginRight: '.45rem' }}>{p.category}</span>
                      <h2 style={{ display: 'inline', margin: 0, fontSize: '1.04rem' }}>{p.title}</h2>
                    </div>
                    <button
                      type="button"
                      className="btn sm"
                      aria-expanded={isOpen}
                      aria-label={`${isOpen ? 'Collapse' : 'Read Page'}: ${p.title}`}
                      onClick={() => {
                        const nextOpen = isOpen ? null : p.id;
                        setOpenId(nextOpen);
                        onItemChange?.(nextOpen ? (p.slug || String(p.id)) : '');
                      }}
                    >
                      {isOpen ? 'Collapse' : 'Read Page'}
                    </button>
                  </div>
                  {p.summary && <p className="muted" style={{ margin: '.35rem 0 0', fontSize: '.9rem' }}>{p.summary}</p>}
                  {isOpen && p.body && (
                    <div style={{ marginTop: '.65rem', paddingTop: '.65rem', borderTop: '1px solid var(--cd-slate-200)' }}>
                      <RichTextContent text={p.body} />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

const focusOnce = (el) => {
  if (el && !el.dataset.focused) {
    el.dataset.focused = '1';
    el.focus();
  }
};

export function FormsPublicTab({ me = null, initialItemId = '', onItemChange }) {
  const initialContact = loadKnownContact(me);
  const [forms, setForms] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeFormId, setActiveFormId] = useState(() => (initialItemId ? Number(initialItemId) || null : null));
  const [subName, setSubName] = useState(initialContact.name);
  const [subEmail, setSubEmail] = useState(initialContact.email);
  useEffect(() => {
    if (me?.email) setSubEmail((prev) => prev || me.email.trim());
  }, [me?.email]);
  const [responses, setResponses] = useState({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(/** @type {{ text: string, isError: boolean, error?: unknown }} */ ({ text: '', isError: false }));
  const [loadError, setLoadError] = useState('');
  const [submitted, setSubmitted] = useState(false);
  // State updates too late to stop a second click in the same moment.
  const submittingRef = useRef(false);

  const loadForms = useCallback(() => {
    setLoading(true);
    setLoadError('');
    publicJson('/api/forms/public')
      .then((rows) => setForms(Array.isArray(rows) ? rows : []))
      .catch((err) => { setForms([]); setLoadError(err.message); })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { loadForms(); }, [loadForms]);

  useEffect(() => {
    setActiveFormId(initialItemId ? (Number(initialItemId) || null) : null);
  }, [initialItemId]);

  // A result or thank-you message belongs to one form only.
  useEffect(() => {
    setSubmitted(false);
    setResponses({});
    setMsg({ text: '', isError: false });
  }, [activeFormId]);

  const activeForm = forms.find((f) => f.id === activeFormId) || null;
  const formFields = activeForm?.fields;
  const { email: myEmail, first_name: myFirstName, last_name: myLastName } = me || {};
  // Questions about the sender start with what is known; anything already typed or cleared stays.
  const fillKnown = useCallback((typed) => ({
    ...answersFromContact(formFields, loadKnownContact({ email: myEmail, first_name: myFirstName, last_name: myLastName })),
    ...typed,
  }), [formFields, myEmail, myFirstName, myLastName]);
  useEffect(() => { setResponses((typed) => fillKnown(typed)); }, [fillKnown, activeFormId]);
  const needsSignIn = activeForm?.form_kind === 'poll' && !activeForm.allow_anonymous && !me;
  const formHeadingRef = useViewFocus(activeFormId, { ready: Boolean(activeForm) });
  usePageTitle(activeForm?.title);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!activeForm || needsSignIn || submittingRef.current) return;
    submittingRef.current = true;
    setBusy(true);
    setMsg({ text: '', isError: false });
    try {
      const data = await publicJson(`/api/forms/public/${activeForm.id}/submit`, {
        method: 'POST',
        body: JSON.stringify({
          submitter_name: subName.trim(),
          submitter_email: subEmail.trim(),
          responses,
        }),
      }, 'Submission failed');
      const thanks = activeForm.form_kind === 'poll' ? 'Thank you! Your vote has been recorded.' : 'Thank you! Your form has been submitted.';
      setMsg({ text: thanks, isError: false });
      announce(thanks);
      saveKnownContact(contactFromAnswers(formFields, responses));
      saveKnownContact({ name: subName, email: subEmail });
      setResponses(fillKnown({}));
      setSubmitted(true);
      if (data.poll_results) {
        setForms((prev) => prev.map((f) => (f.id === activeForm.id ? { ...f, poll_results: data.poll_results } : f)));
      }
    } catch (err) {
      setMsg({ text: err.message, isError: true, error: err });
    } finally {
      submittingRef.current = false;
      setBusy(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card">
        <p className="muted" style={{ margin: '0 0 .75rem' }}>
          Submit city applications, data requests, and vote in community polls.
        </p>
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading forms & polls…" />
        ) : loadError ? (
          <div role="alert" className="error-msg">
            Forms could not be loaded: {loadError}{' '}
            <button type="button" className="btn sm" onClick={loadForms}>Try Again</button>
          </div>
        ) : forms.length === 0 ? (
          <EmptyState role="status">No active forms or polls right now.</EmptyState>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 260px), 1fr))', gap: '.75rem' }}>
            {forms.map((frm) => (
              <div
                key={frm.id}
                style={{
                  border: activeFormId === frm.id ? '2px solid var(--cd-primary)' : '1px solid var(--cd-slate-200)',
                  borderRadius: 8,
                  padding: '.85rem',
                  background: 'var(--cd-white)',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  gap: '.5rem',
                }}
              >
                <div>
                  <span className="badge neutral" style={{ marginBottom: '.35rem', display: 'inline-block' }}>
                    {frm.form_kind === 'poll' ? 'Opinion Poll' : 'Online Form'}
                  </span>
                  <h2 style={{ margin: '0 0 .25rem', fontSize: '1.02rem' }}>{frm.title}</h2>
                  {frm.description && <p className="muted" style={{ margin: 0, fontSize: '.86rem' }}>{frm.description}</p>}
                </div>
                <div>
                  <button
                    type="button"
                    className={`btn sm ${activeFormId === frm.id ? 'primary' : ''}`}
                    aria-label={`${frm.form_kind === 'poll' ? 'Vote / View Poll' : 'Open Form'}: ${frm.title}`}
                    onClick={() => {
                      // Pressed again, it takes the person back to the form they are filling in.
                      if (frm.id === activeFormId) {
                        formHeadingRef.current?.focus();
                        return;
                      }
                      setActiveFormId(frm.id);
                      onItemChange?.(String(frm.id));
                    }}
                  >
                    {frm.form_kind === 'poll' ? 'Vote / View Poll' : 'Open Form'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {activeForm && (
        <div className="card">
          <div className="between" style={{ marginBottom: '.65rem' }}>
            <h2 ref={formHeadingRef} id="pub-active-form-title" tabIndex={-1} style={{ margin: 0 }}>{activeForm.title}</h2>
            <button type="button" className="btn sm" onClick={() => { setActiveFormId(null); onItemChange?.(''); }}>Close</button>
          </div>
          {activeForm.description && <p className="muted" style={{ marginTop: 0 }}>{activeForm.description}</p>}

          {submitted ? (
            <div>
              {/* The submit button is gone, so take focus. */}
              <div className="ok-msg" tabIndex={-1} ref={focusOnce}>{msg.text}</div>
              {activeForm.form_kind !== 'poll' && (
                <button type="button" className="btn sm" onClick={() => { setSubmitted(false); setMsg({ text: '', isError: false }); }}>
                  Submit Another Response
                </button>
              )}
            </div>
          ) : (
          <form className="form-stack" onSubmit={handleSubmit}>
            {activeForm.form_kind === 'poll' && (
              <p style={{ margin: 0 }}>
                {activeForm.allow_anonymous
                  ? 'This is an informal poll. Anyone can vote without signing in, so the results are not an official count.'
                  : `Each person can vote once.${me ? '' : ' Sign in to your account to vote.'}`}
              </p>
            )}
            {activeForm.form_kind !== 'poll' && (
              <div className="field-row">
                <Field label={activeForm.allow_anonymous ? 'Your Name (optional)' : 'Your Name'} required={!activeForm.allow_anonymous}>
                  <input name="submitter_name" autoComplete="name" maxLength={160} value={subName} onChange={(e) => setSubName(e.target.value)} />
                </Field>
                <Field label={activeForm.allow_anonymous ? 'Email (optional)' : 'Email'} required={!activeForm.allow_anonymous}>
                  <input name="submitter_email" type="email" autoComplete="email" maxLength={200} value={subEmail} onChange={(e) => setSubEmail(e.target.value)} />
                </Field>
              </div>
            )}

            <CustomFieldsRenderer fields={activeForm.fields || []} value={responses} onChange={setResponses} />

            <FormError error={msg.isError ? msg.error : null} />

            <div className="form-actions">
              <BusyButton type="submit" className="btn primary" busy={busy} disabled={needsSignIn}>
                {busy ? 'Submitting…' : (activeForm.form_kind === 'poll' ? 'Submit Vote' : 'Submit Form')}
              </BusyButton>
            </div>
          </form>
          )}

          {activeForm.form_kind === 'poll' && activeForm.show_poll_results && activeForm.poll_results && (
            <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid var(--cd-slate-200)' }}>
              <h3 style={{ margin: '0 0 .5rem', fontSize: '.98rem' }}>
                Current Poll Results ({activeForm.poll_results.total_votes} {activeForm.poll_results.total_votes === 1 ? 'vote' : 'votes'})
              </h3>
              {Object.entries(activeForm.poll_results.tallies || {}).map(([key, counts]) => (
                <div key={key} style={{ display: 'flex', flexDirection: 'column', gap: '.45rem', marginBottom: '.85rem' }}>
                  <h4 style={{ margin: 0, fontSize: '.9rem' }}>
                    {activeForm.poll_results.labels?.[key] || (activeForm.fields || []).find((f) => f.key === key)?.label || key}
                  </h4>
                  {Object.entries(counts).map(([opt, cnt]) => {
                    const tot = activeForm.poll_results.total_votes || 0;
                    const pct = tot > 0 ? Math.round((cnt / tot) * 100) : 0;
                    return (
                      <div key={opt} style={{ fontSize: '.86rem' }}>
                        <div className="between" style={{ marginBottom: 2 }}>
                          <span>{opt}</span>
                          <span className="muted">{cnt} ({pct}%)</span>
                        </div>
                        <div style={{ height: 8, background: 'var(--cd-slate-200)', borderRadius: 4, overflow: 'hidden' }}>
                          <div style={{ width: `${pct}%`, height: '100%', background: 'var(--cd-primary)' }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

