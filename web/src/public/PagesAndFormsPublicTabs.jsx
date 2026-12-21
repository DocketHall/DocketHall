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
import CustomFieldsRenderer from '../core/CustomFieldsRenderer.jsx';
import { loadKnownContact, saveKnownContact } from '../core/contactPrefill.js';
import RichTextContent from '../core/RichTextContent.jsx';
import { isExternalHttpUrl, safeHttpUrl } from '../core/safeUrl.js';

export function PagesPublicTab({ initialItemId = '', onItemChange }) {
  const [data, setData] = useState({ pages: [], quick_links: [] });
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState(null);
  const lastScrolledInitialRef = useRef('');

  const loadAbortRef = useRef(null);

  const load = useCallback(() => {
    loadAbortRef.current?.abort();
    const ctrl = new AbortController();
    loadAbortRef.current = ctrl;
    setLoading(true);
    const qs = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : '';
    fetch(`/api/pages/public${qs}`, { signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : { pages: [], quick_links: [] }))
      .then((d) => {
        if (!ctrl.signal.aborted) {
          setData({ pages: d.pages || [], quick_links: d.quick_links || [] });
          setLoading(false);
        }
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !ctrl.signal.aborted) {
          setData({ pages: [], quick_links: [] });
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
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))', gap: '.65rem' }}>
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
                    border: '1px solid #cbd5e1',
                    borderRadius: 8,
                    padding: '.75rem',
                    background: '#f8fafc',
                    textDecoration: 'none',
                    color: 'inherit',
                  }}
                >
                  <strong style={{ color: 'var(--cd-primary, #2563eb)' }}>{l.label} <span aria-hidden="true">&rarr;</span></strong>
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

        {loading ? (
          <p className="muted" role="status">Loading city info pages…</p>
        ) : data.pages.length === 0 ? (
          <p className="muted" role="status">No city information pages published yet.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.65rem' }}>
            {data.pages.map((p) => {
              const isOpen = openId === p.id;
              return (
                <div
                  key={p.id}
                  id={`pub-page-card-${p.id}`}
                  tabIndex={isOpen ? -1 : undefined}
                  style={{ border: '1px solid #e2e8f0', borderRadius: 8, padding: '.85rem 1rem', background: '#fff', scrollMarginTop: '1rem' }}
                >
                  <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
                    <div>
                      <span className="badge draft" style={{ marginRight: '.45rem' }}>{p.category}</span>
                      <strong style={{ fontSize: '1.04rem' }}>{p.title}</strong>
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
                    <div style={{ marginTop: '.65rem', paddingTop: '.65rem', borderTop: '1px solid #e2e8f0' }}>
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

  const loadForms = useCallback(() => {
    setLoading(true);
    fetch('/api/forms/public')
      .then((r) => (r.ok ? r.json() : []))
      .then((rows) => { setForms(Array.isArray(rows) ? rows : []); setLoading(false); })
      .catch(() => { setForms([]); setLoading(false); });
  }, []);

  useEffect(() => { loadForms(); }, [loadForms]);

  useEffect(() => {
    setActiveFormId(initialItemId ? (Number(initialItemId) || null) : null);
  }, [initialItemId]);

  const activeForm = forms.find((f) => f.id === activeFormId) || null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!activeForm) return;
    setBusy(true);
    setMsg({ text: '', isError: false });
    try {
      const r = await fetch(`/api/forms/public/${activeForm.id}/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({
          submitter_name: subName.trim(),
          submitter_email: subEmail.trim(),
          responses,
        }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(data.detail || 'Submission failed');
      setMsg({
        text: activeForm.form_kind === 'poll' ? 'Thank you! Your vote has been recorded.' : 'Thank you! Your form has been submitted.',
        isError: false,
      });
      saveKnownContact({ name: subName, email: subEmail });
      setResponses({});
      if (data.poll_results) {
        setForms((prev) => prev.map((f) => (f.id === activeForm.id ? { ...f, poll_results: data.poll_results } : f)));
      }
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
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
          <p className="muted" role="status">Loading forms &amp; polls…</p>
        ) : forms.length === 0 ? (
          <p className="muted" role="status">No active forms or polls right now.</p>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: '.75rem' }}>
            {forms.map((frm) => (
              <div
                key={frm.id}
                style={{
                  border: activeFormId === frm.id ? '2px solid var(--cd-primary)' : '1px solid #e2e8f0',
                  borderRadius: 8,
                  padding: '.85rem',
                  background: '#fff',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  gap: '.5rem',
                }}
              >
                <div>
                  <span className="badge draft" style={{ marginBottom: '.35rem', display: 'inline-block' }}>
                    {frm.form_kind === 'poll' ? 'Opinion Poll' : 'Online Form'}
                  </span>
                  <h3 style={{ margin: '0 0 .25rem', fontSize: '1.02rem' }}>{frm.title}</h3>
                  {frm.description && <p className="muted" style={{ margin: 0, fontSize: '.86rem' }}>{frm.description}</p>}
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
                      requestAnimationFrame(() => document.getElementById('pub-active-form-title')?.focus?.());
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
            <h2 id="pub-active-form-title" tabIndex={-1} style={{ margin: 0 }}>{activeForm.title}</h2>
            <button type="button" className="btn sm" onClick={() => { setActiveFormId(null); onItemChange?.(''); }}>Close</button>
          </div>
          {activeForm.description && <p className="muted" style={{ marginTop: 0 }}>{activeForm.description}</p>}

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '.85rem' }}>
            {(!activeForm.allow_anonymous || activeForm.form_kind !== 'poll') && (
              <div className="row">
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="pub-frm-name">Your Name{activeForm.allow_anonymous ? ' (optional)' : ' *'}</label>
                  <input id="pub-frm-name" autoComplete="name" required={!activeForm.allow_anonymous} aria-invalid={msg.isError || undefined} aria-describedby={msg.isError ? 'pub-frm-msg' : undefined} value={subName} onChange={(e) => setSubName(e.target.value)} />
                </div>
                <div className="field" style={{ flex: 1, minWidth: 180 }}>
                  <label htmlFor="pub-frm-email">Email{activeForm.allow_anonymous ? ' (optional)' : ' *'}</label>
                  <input id="pub-frm-email" type="email" autoComplete="email" required={!activeForm.allow_anonymous} aria-invalid={msg.isError || undefined} aria-describedby={msg.isError ? 'pub-frm-msg' : undefined} value={subEmail} onChange={(e) => setSubEmail(e.target.value)} />
                </div>
              </div>
            )}

            <CustomFieldsRenderer fields={activeForm.fields || []} value={responses} onChange={setResponses} />

            <div>
              <button type="submit" className="btn primary" disabled={busy}>
                {busy ? 'Submitting…' : (activeForm.form_kind === 'poll' ? 'Submit Vote' : 'Submit Form')}
              </button>
            </div>
            {msg.text && <div id="pub-frm-msg" className={msg.isError ? 'error-msg' : 'ok-msg'} role={msg.isError ? 'alert' : 'status'}>{msg.text}</div>}
          </form>

          {activeForm.form_kind === 'poll' && activeForm.show_poll_results && activeForm.poll_results && (
            <div style={{ marginTop: '1rem', paddingTop: '.85rem', borderTop: '1px solid #e2e8f0' }}>
              <h3 style={{ margin: '0 0 .5rem', fontSize: '.98rem' }}>
                Current Poll Results ({activeForm.poll_results.total_votes} {activeForm.poll_results.total_votes === 1 ? 'vote' : 'votes'})
              </h3>
              {Object.entries(activeForm.poll_results.tallies || {}).map(([key, counts]) => (
                <div key={key} style={{ display: 'flex', flexDirection: 'column', gap: '.45rem' }}>
                  {Object.entries(counts).map(([opt, cnt]) => {
                    const tot = activeForm.poll_results.total_votes || 0;
                    const pct = tot > 0 ? Math.round((cnt / tot) * 100) : 0;
                    return (
                      <div key={opt} style={{ fontSize: '.86rem' }}>
                        <div className="between" style={{ marginBottom: 2 }}>
                          <span>{opt}</span>
                          <span className="muted">{cnt} ({pct}%)</span>
                        </div>
                        <div style={{ height: 8, background: '#e2e8f0', borderRadius: 4, overflow: 'hidden' }}>
                          <div style={{ width: `${pct}%`, height: '100%', background: 'var(--cd-primary, #2563eb)' }} />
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

