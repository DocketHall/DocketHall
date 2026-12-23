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
import { announce } from '../core/announce.js';
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';
import { usePageTitle } from '../core/pageTitle.js';
import RequestAccessibleVersionButton from '../core/RequestAccessibleVersionButton.jsx';
import { useViewFocus } from '../core/useViewFocus.js';
import { countFound, useResultAnnouncement } from './useResultAnnouncement.js';
import CustomFieldsRenderer from '../core/CustomFieldsRenderer.jsx';
import LoadingSkeleton from '../core/LoadingSkeleton.jsx';
import EmptyState from '../core/EmptyState.jsx';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import RichTextContent from '../core/RichTextContent.jsx';
import { isExternalHttpUrl, safeHttpUrl } from '../core/safeUrl.js';
import { publicJson } from './publicJson.js';

export function PagesPublicTab({ initialItemId = '', onItemChange }) {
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
    <div className="u-display-flex u-flex-direction-column u-gap-1rem">
      {data.quick_links.length > 0 && (
        <div className="card">
          <h2 className="u-margin-0-0-0p65rem">Quick Links</h2>
          <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-230px-1fr u-gap-0p65rem">
            {data.quick_links.map((l) => {
              const safeUrl = safeHttpUrl(l.url) || '#';
              const isExternal = isExternalHttpUrl(safeUrl);
              return (
                <a
                  key={l.id}
                  href={safeUrl}
                  target={isExternal ? '_blank' : undefined}
                  rel={isExternal ? 'noreferrer' : undefined}
                  className="u-display-block u-border-1px-solid-slate-300 u-border-radius-8px u-padding-0p75rem u-background-slate-50 u-text-decoration-none u-color-inherit"
                >
                  <strong className="u-color-primary-3">{l.label} <span aria-hidden="true">&rarr;</span></strong>
                  {l.description && <div className="muted u-font-size-0p83rem u-margin-top-3px">{l.description}</div>}
                  {isExternal && <span className="sr-only"> (opens in new tab)</span>}
                </a>
              );
            })}
          </div>
        </div>
      )}

      <div className="card">
        <div className="between u-margin-bottom-0p75rem u-flex-wrap-wrap u-gap-0p5rem">
          <p className="muted u-margin-0">
            Browse city guides, resident information, and community resources.
          </p>
          <input
            aria-label="Search city info pages"
            placeholder="Search city info…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="u-min-width-210px"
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
          <p className="u-margin-0-0-0p75rem">
            <RequestAccessibleVersionButton
              documentTitle="a city document"
              documentUrl="/pages/accessibility-statement"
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
          <div className="u-display-flex u-flex-direction-column u-gap-0p65rem">
            {data.pages.map((p) => {
              const isOpen = openId === p.id;
              return (
                <div
                  key={p.id}
                  id={`pub-page-card-${p.id}`}
                  tabIndex={isOpen ? -1 : undefined}
                  className="u-border-1px-solid-slate-200 u-border-radius-8px u-padding-0p85rem-1rem u-background-white u-scroll-margin-top-1rem"
                >
                  <div className="between u-gap-0p5rem u-flex-wrap-wrap">
                    <div>
                      <span className="badge neutral u-margin-right-0p45rem">{p.category}</span>
                      <h2 className="u-display-inline u-margin-0 u-font-size-1p04rem">{p.title}</h2>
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
                  {p.summary && <p className="muted u-margin-0p35rem-0-0 u-font-size-0p9rem">{p.summary}</p>}
                  {isOpen && p.body && (
                    <div className="u-margin-top-0p65rem u-padding-top-0p65rem u-border-top-1px-solid-slate-200">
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
  const [msg, setMsg] = useState({ text: '', isError: false });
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
      saveKnownContact({ name: subName, email: subEmail });
      setResponses({});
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
    <div className="u-display-flex u-flex-direction-column u-gap-1rem">
      <div className="card">
        <p className="muted u-margin-0-0-0p75rem">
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
          <div className="u-display-grid u-grid-template-columns-repeat-auto-fill-minmax-min-100pct-260px-1fr u-gap-0p75rem">
            {forms.map((frm) => (
              <div
                key={frm.id}
                className="u-padding-0p85rem u-background-white u-display-flex u-flex-direction-column u-justify-content-space-between u-gap-0p5rem" style={{ border: activeFormId === frm.id ? '2px solid var(--cd-primary)' : '1px solid var(--c-slate-200)', borderRadius: 8 }}
              >
                <div>
                  <span className="badge neutral u-margin-bottom-0p35rem u-display-inline-block">
                    {frm.form_kind === 'poll' ? 'Opinion Poll' : 'Online Form'}
                  </span>
                  <h2 className="u-margin-0-0-0p25rem u-font-size-1p02rem">{frm.title}</h2>
                  {frm.description && <p className="muted u-margin-0 u-font-size-0p86rem">{frm.description}</p>}
                </div>
                <div>
                  <button
                    type="button"
                    className={`btn sm ${activeFormId === frm.id ? 'primary' : ''}`}
                    aria-label={`${frm.form_kind === 'poll' ? 'Vote / View Poll' : 'Open Form'}: ${frm.title}`}
                    onClick={() => {
                      setActiveFormId(frm.id);
                      setResponses({});
                      setMsg({ text: '', isError: false });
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
          <div className="between u-margin-bottom-0p65rem">
            <h2 ref={formHeadingRef} id="pub-active-form-title" tabIndex={-1} className="u-margin-0">{activeForm.title}</h2>
            <button type="button" className="btn sm" onClick={() => { setActiveFormId(null); onItemChange?.(''); }}>Close</button>
          </div>
          {activeForm.description && <p className="muted u-margin-top-0">{activeForm.description}</p>}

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
          <form onSubmit={handleSubmit} className="u-display-flex u-flex-direction-column u-gap-0p85rem">
            {activeForm.form_kind === 'poll' && (
              <p className="u-margin-0">
                {activeForm.allow_anonymous
                  ? 'This is an informal poll. Anyone can vote without signing in, so the results are not an official count.'
                  : `Each person can vote once.${me ? '' : ' Sign in to your account to vote.'}`}
              </p>
            )}
            {activeForm.form_kind !== 'poll' && (
              <div className="row">
                <div className="field u-flex-1 u-min-width-180px">
                  <label htmlFor="pub-frm-name">Your Name{activeForm.allow_anonymous ? ' (optional)' : ' *'}</label>
                  <input id="pub-frm-name" autoComplete="name" required={!activeForm.allow_anonymous} value={subName} onChange={(e) => setSubName(e.target.value)} />
                </div>
                <div className="field u-flex-1 u-min-width-180px">
                  <label htmlFor="pub-frm-email">Email{activeForm.allow_anonymous ? ' (optional)' : ' *'}</label>
                  <input id="pub-frm-email" type="email" autoComplete="email" required={!activeForm.allow_anonymous} value={subEmail} onChange={(e) => setSubEmail(e.target.value)} />
                </div>
              </div>
            )}

            <CustomFieldsRenderer fields={activeForm.fields || []} value={responses} onChange={setResponses} />

            <FormError error={msg.isError ? msg.error : null} fields={{ submitter_name: 'pub-frm-name', submitter_email: 'pub-frm-email' }} />

            <div>
              <BusyButton type="submit" className="btn primary" busy={busy} disabled={needsSignIn}>
                {busy ? 'Submitting…' : (activeForm.form_kind === 'poll' ? 'Submit Vote' : 'Submit Form')}
              </BusyButton>
            </div>
          </form>
          )}

          {activeForm.form_kind === 'poll' && activeForm.show_poll_results && activeForm.poll_results && (
            <div className="u-margin-top-1rem u-padding-top-0p85rem u-border-top-1px-solid-slate-200">
              <h3 className="u-margin-0-0-0p5rem u-font-size-0p98rem">
                Current Poll Results ({activeForm.poll_results.total_votes} {activeForm.poll_results.total_votes === 1 ? 'vote' : 'votes'})
              </h3>
              {Object.entries(activeForm.poll_results.tallies || {}).map(([key, counts]) => (
                <div key={key} className="u-display-flex u-flex-direction-column u-gap-0p45rem u-margin-bottom-0p85rem">
                  <h4 className="u-margin-0 u-font-size-0p9rem">
                    {activeForm.poll_results.labels?.[key] || (activeForm.fields || []).find((f) => f.key === key)?.label || key}
                  </h4>
                  {Object.entries(counts).map(([opt, cnt]) => {
                    const tot = activeForm.poll_results.total_votes || 0;
                    const pct = tot > 0 ? Math.round((cnt / tot) * 100) : 0;
                    return (
                      <div key={opt} className="u-font-size-0p86rem">
                        <div className="between u-margin-bottom-2px">
                          <span>{opt}</span>
                          <span className="muted">{cnt} ({pct}%)</span>
                        </div>
                        <div className="u-height-8px u-background-slate-200 u-border-radius-4px u-overflow-hidden">
                          <div className="u-height-100pct u-background-primary-3" style={{ width: `${pct}%` }} />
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

