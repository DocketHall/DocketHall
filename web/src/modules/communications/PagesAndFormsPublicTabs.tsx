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
import AccessibilityResults from './pages/AccessibilityResults.jsx';
import type { Dispatch, FormEvent, RefObject, SetStateAction } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { PollResults, PublicForm, PublicPage, QuickLink } from './types.js';
import { receiptNote } from '../../core/receiptNote.js';

interface TabProps {
  me?: Partial<UserPayload> | null;
  initialItemId?: string;
  onItemChange?: (itemId: string) => void;
}

function QuickLinks({ links }: { links: QuickLink[] }) {
  return (
    <div className="card">
      <h2 className="gap-below flush-top">Quick Links</h2>
      <div className="card-grid">
        {links.map((l) => {
          const safeUrl = safeHttpUrl(l.url) || '#';
          const isExternal = isExternalHttpUrl(safeUrl);
          return (
            <a
              key={l.id}
              href={safeUrl}
              target={isExternal ? '_blank' : undefined}
              rel={isExternal ? 'noreferrer' : undefined}
              className="surface item"
            >
              <strong className="text-accent">{l.label} <span aria-hidden="true">&rarr;</span></strong>
              {l.description && <div className="muted small-text gap-above-sm">{l.description}</div>}
              {isExternal && <span className="sr-only"> (opens in new tab)</span>}
            </a>
          );
        })}
      </div>
    </div>
  );
}

function PageCard({ page: p, isOpen, onToggle }: { page: PublicPage; isOpen: boolean; onToggle: () => void }) {
  return (
    <div
      id={`pub-page-card-${p.id}`}
      tabIndex={isOpen ? -1 : undefined}
      className="panel item"
    >
      <div className="between wraps">
        <div className="cluster-center">
          <span className="badge neutral">{p.category}</span>
          <h2 className="block-title flush-bottom">{p.title}</h2>
        </div>
        <button
          type="button"
          className="btn sm"
          aria-expanded={isOpen}
          aria-label={`${isOpen ? 'Collapse' : 'Read Page'}: ${p.title}`}
          onClick={onToggle}
        >
          {isOpen ? 'Collapse' : 'Read Page'}
        </button>
      </div>
      {p.summary && <p className="muted subtitle">{p.summary}</p>}
      {isOpen && p.body && (
        <div className="divided">
          <RichTextContent text={p.body} />
        </div>
      )}
      {isOpen && p.shows_test_results && <AccessibilityResults />}
    </div>
  );
}

interface PageListProps {
  loading: boolean;
  loadError: string;
  pages: PublicPage[];
  q: string;
  openId: number | null;
  onRetry: () => void;
  onToggle: (page: PublicPage) => void;
}

function PageList({ loading, loadError, pages, q, openId, onRetry, onToggle }: PageListProps) {
  if (loading) return <LoadingSkeleton variant="table" label="Loading city info pages…" />;
  if (loadError) {
    return (
      <div role="alert" className="error-msg">
        City information could not be loaded: {loadError}{' '}
        <button type="button" className="btn sm" onClick={onRetry}>Try Again</button>
      </div>
    );
  }
  if (pages.length === 0) {
    return (
      <p className="muted" role="status">
        {q.trim() ? 'No city information pages match your search.' : 'No city information pages published yet.'}
      </p>
    );
  }
  return (
    <div className="stack">
      {pages.map((p) => <PageCard key={p.id} page={p} isOpen={openId === p.id} onToggle={() => onToggle(p)} />)}
    </div>
  );
}

/** Which page is open. The one named in the address is opened, and scrolled to the first time. */
function useOpenPage(initialItemId: string, pages: PublicPage[]) {
  const [openId, setOpenId] = useState<number | null>(null);
  const lastScrolledInitialRef = useRef('');

  useEffect(() => {
    if (!initialItemId) {
      setOpenId(null);
      lastScrolledInitialRef.current = '';
      return;
    }
    const match = pages.find((p) => p.slug === initialItemId || String(p.id) === String(initialItemId));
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
  }, [initialItemId, pages]);

  return [openId, setOpenId] as const;
}

export function PagesPublicTab({ me = null, initialItemId = '', onItemChange }: TabProps) {
  const [data, setData] = useState<{ pages: PublicPage[]; quick_links: QuickLink[] }>({ pages: [], quick_links: [] });
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [q, setQ] = useState('');
  const loadAbortRef = useRef<AbortController | null>(null);
  const [openId, setOpenId] = useOpenPage(initialItemId, data.pages);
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

  function toggle(p: PublicPage) {
    const nextOpen = openId === p.id ? null : p.id;
    setOpenId(nextOpen);
    onItemChange?.(nextOpen ? (p.slug || String(p.id)) : '');
  }

  return (
    <div className="stack-lg">
      {data.quick_links.length > 0 && <QuickLinks links={data.quick_links} />}

      <div className="card">
        <div className="between wraps-head">
          <p className="muted flush">
            Browse city guides, resident information, and community resources.
          </p>
          <input
            aria-label="Search city info pages"
            placeholder="Search city info…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="min-lg"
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
          <p className="gap-below flush-top">
            <RequestAccessibleVersionButton
              documentTitle="a city document"
              documentUrl="/pages/accessibility-statement"
              {...linkedDocument(window.location.search)}
              me={me}
            />
          </p>
        )}

        <PageList loading={loading} loadError={loadError} pages={data.pages} q={q} openId={openId} onRetry={load} onToggle={toggle} />
      </div>
    </div>
  );
}

const focusOnce = (el: HTMLElement | null) => {
  if (el && !el.dataset.focused) {
    el.dataset.focused = '1';
    el.focus();
  }
};

interface FormCardProps {
  form: PublicForm;
  isActive: boolean;
  onOpen: () => void;
}

function FormCard({ form: frm, isActive, onOpen }: FormCardProps) {
  return (
    <div className={`${isActive ? 'box-info' : 'panel'} box-pad stack`}>
      <div className="grow">
        <div className="gap-below-sm">
          <span className="badge neutral">
            {frm.form_kind === 'poll' ? 'Opinion Poll' : 'Online Form'}
          </span>
        </div>
        <h2 className="card-title gap-below-sm">{frm.title}</h2>
        {frm.description && <p className="muted flush small-text">{frm.description}</p>}
      </div>
      <div>
        <button
          type="button"
          className={`btn sm ${isActive ? 'primary' : ''}`}
          aria-label={`${frm.form_kind === 'poll' ? 'Vote / View Poll' : 'Open Form'}: ${frm.title}`}
          onClick={onOpen}
        >
          {frm.form_kind === 'poll' ? 'Vote / View Poll' : 'Open Form'}
        </button>
      </div>
    </div>
  );
}

interface FormListProps {
  loading: boolean;
  loadError: string;
  forms: PublicForm[];
  activeFormId: number | null;
  onRetry: () => void;
  onOpen: (id: number) => void;
}

function FormList({ loading, loadError, forms, activeFormId, onRetry, onOpen }: FormListProps) {
  if (loading) return <LoadingSkeleton variant="table" label="Loading forms & polls…" />;
  if (loadError) {
    return (
      <div role="alert" className="error-msg">
        Forms could not be loaded: {loadError}{' '}
        <button type="button" className="btn sm" onClick={onRetry}>Try Again</button>
      </div>
    );
  }
  if (forms.length === 0) return <EmptyState role="status">No active forms or polls right now.</EmptyState>;
  return (
    <div className="card-grid">
      {forms.map((frm) => <FormCard key={frm.id} form={frm} isActive={activeFormId === frm.id} onOpen={() => onOpen(frm.id)} />)}
    </div>
  );
}

function PollResultsPanel({ form, results }: { form: PublicForm; results: PollResults }) {
  return (
    <div className="divided">
      <h3 className="panel-title">
        Current Poll Results ({results.total_votes} {results.total_votes === 1 ? 'vote' : 'votes'})
      </h3>
      {Object.entries(results.tallies || {}).map(([key, counts]) => (
        <div key={key} className="stack-md gap-below">
          <h4 className="small-text flush-top flush-bottom">
            {results.labels?.[key] || (form.fields || []).find((f) => f.key === key)?.label || key}
          </h4>
          {Object.entries(counts).map(([opt, cnt]) => {
            const tot = results.total_votes || 0;
            const pct = tot > 0 ? Math.round((cnt / tot) * 100) : 0;
            return (
              <div key={opt} className="small-text">
                <div className="between gap-below-sm">
                  <span>{opt}</span>
                  <span className="muted">{cnt} ({pct}%)</span>
                </div>
                <div className="com-poll-track">
                  <div style={{ width: `${pct}%`, height: '100%', background: 'var(--cd-primary)' }} />
                </div>
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

interface Message {
  text: string;
  isError: boolean;
  error?: unknown;
}

/** What the person has typed into the open form. */
interface Draft {
  subName: string;
  setSubName: (name: string) => void;
  subEmail: string;
  setSubEmail: (email: string) => void;
  subPhone: string;
  setSubPhone: (phone: string) => void;
  responses: Record<string, unknown>;
  setResponses: Dispatch<SetStateAction<Record<string, unknown>>>;
}

interface ResponseFormProps {
  form: PublicForm;
  signedIn: boolean;
  needsSignIn: boolean;
  draft: Draft;
  msg: Message;
  busy: boolean;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
}

function ResponseForm({ form, signedIn, needsSignIn, draft, msg, busy, onSubmit }: ResponseFormProps) {
  const { subName, setSubName, subEmail, setSubEmail, subPhone, setSubPhone, responses, setResponses } = draft;
  const noReply = !form.allow_anonymous && !subEmail.trim() && !subPhone.trim();
  return (
    <form className="form-stack" onSubmit={onSubmit}>
      {form.form_kind === 'poll' && (
        <p className="flush">
          {form.allow_anonymous
            ? 'This is an informal poll. Anyone can vote without signing in, so the results are not an official count.'
            : `Each person can vote once.${signedIn ? '' : ' Sign in to your account to vote.'}`}
        </p>
      )}
      {form.form_kind !== 'poll' && (
        <div className="field-row">
          <Field label={form.allow_anonymous ? 'Your Name (optional)' : 'Your Name'} required={!form.allow_anonymous}>
            <input name="submitter_name" autoComplete="name" maxLength={160} value={subName} onChange={(e) => setSubName(e.target.value)} />
          </Field>
          <Field label={form.allow_anonymous ? 'Email (optional)' : 'Email'}>
            <input name="submitter_email" type="email" autoComplete="email" maxLength={200} value={subEmail} onChange={(e) => setSubEmail(e.target.value)} />
          </Field>
          <Field label={form.allow_anonymous ? 'Phone (optional)' : 'Phone'}>
            <input name="submitter_phone" type="tel" autoComplete="tel" maxLength={60} value={subPhone} onChange={(e) => setSubPhone(e.target.value)} />
          </Field>
        </div>
      )}
      {form.form_kind !== 'poll' && noReply && (
        <p className="field-hint">Enter an email or a phone number, so the city can reply to you.</p>
      )}

      <CustomFieldsRenderer fields={form.fields || []} value={responses} onChange={setResponses} />

      <FormError error={msg.isError ? msg.error : null} />

      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy} disabled={needsSignIn}>
          {busy ? 'Submitting…' : (form.form_kind === 'poll' ? 'Submit Vote' : 'Submit Form')}
        </BusyButton>
      </div>
    </form>
  );
}

interface ActiveFormPanelProps extends ResponseFormProps {
  headingRef: RefObject<HTMLHeadingElement | null>;
  submitted: boolean;
  onAnother: () => void;
  onClose: () => void;
}

function ActiveFormPanel({ headingRef, submitted, onAnother, onClose, ...formProps }: ActiveFormPanelProps) {
  const { form, msg } = formProps;
  return (
    <div className="card">
      <div className="between gap-below">
        <h2 ref={headingRef} id="pub-active-form-title" tabIndex={-1} className="flush">{form.title}</h2>
        <button type="button" className="btn sm" onClick={onClose}>Close</button>
      </div>
      {form.description && <p className="muted flush-top">{form.description}</p>}

      {submitted ? (
        <div>
          {/* The submit button is gone, so take focus. */}
          <div className="ok-msg" tabIndex={-1} ref={focusOnce}>{msg.text}</div>
          {form.form_kind !== 'poll' && (
            <button type="button" className="btn sm" onClick={onAnother}>
              Submit Another Response
            </button>
          )}
        </div>
      ) : (
        <ResponseForm {...formProps} />
      )}

      {form.form_kind === 'poll' && form.show_poll_results && form.poll_results && (
        <PollResultsPanel form={form} results={form.poll_results} />
      )}
    </div>
  );
}

export function FormsPublicTab({ me = null, initialItemId = '', onItemChange }: TabProps) {
  const initialContact = loadKnownContact(me);
  const [forms, setForms] = useState<PublicForm[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeFormId, setActiveFormId] = useState<number | null>(() => (initialItemId ? Number(initialItemId) || null : null));
  const [subName, setSubName] = useState(initialContact.name);
  const [subEmail, setSubEmail] = useState(initialContact.email);
  const [subPhone, setSubPhone] = useState(initialContact.phone);
  useEffect(() => {
    const email = me?.email;
    if (email) setSubEmail((prev) => prev || email.trim());
  }, [me?.email]);
  const [responses, setResponses] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Message>({ text: '', isError: false });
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
  const fillKnown = useCallback((typed: Record<string, unknown>) => ({
    ...answersFromContact(formFields, loadKnownContact({ email: myEmail, first_name: myFirstName, last_name: myLastName })),
    ...typed,
  }), [formFields, myEmail, myFirstName, myLastName]);
  useEffect(() => { setResponses((typed) => fillKnown(typed)); }, [fillKnown, activeFormId]);
  const needsSignIn = activeForm?.form_kind === 'poll' && !activeForm.allow_anonymous && !me;
  const formHeadingRef = useViewFocus(activeFormId, { ready: Boolean(activeForm) });
  usePageTitle(activeForm?.title);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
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
          submitter_phone: activeForm.form_kind === 'poll' ? '' : subPhone.trim(),
          responses,
        }),
      }, 'Submission failed');
      const done = activeForm.form_kind === 'poll' ? 'Your vote has been recorded.' : 'Your form has been submitted.';
      const thanks = `Thank you! ${done} Your confirmation number is #${data.id}. ${receiptNote(data.receipt_held_back, subEmail)}`.trim();
      setMsg({ text: thanks, isError: false });
      announce(thanks);
      saveKnownContact(contactFromAnswers(formFields, responses));
      saveKnownContact({ name: subName, email: subEmail, phone: subPhone });
      setResponses(fillKnown({}));
      setSubmitted(true);
      if (data.poll_results) {
        setForms((prev) => prev.map((f) => (f.id === activeForm.id ? { ...f, poll_results: data.poll_results } : f)));
      }
    } catch (err) {
      // publicJson throws an Error.
      setMsg({ text: (err as Error).message, isError: true, error: err });
    } finally {
      submittingRef.current = false;
      setBusy(false);
    }
  };

  const openForm = (id: number) => {
    // Pressed again, it takes the person back to the form they are filling in.
    if (id === activeFormId) {
      formHeadingRef.current?.focus();
      return;
    }
    setActiveFormId(id);
    onItemChange?.(String(id));
  };

  return (
    <div className="stack-lg">
      <div className="card">
        <p className="muted gap-below flush-top">
          Submit city applications, data requests, and vote in community polls.
        </p>
        <FormList loading={loading} loadError={loadError} forms={forms} activeFormId={activeFormId} onRetry={loadForms} onOpen={openForm} />
      </div>

      {activeForm && (
        <ActiveFormPanel
          form={activeForm}
          signedIn={Boolean(me)}
          needsSignIn={needsSignIn}
          draft={{ subName, setSubName, subEmail, setSubEmail, subPhone, setSubPhone, responses, setResponses }}
          msg={msg}
          busy={busy}
          onSubmit={handleSubmit}
          headingRef={formHeadingRef}
          submitted={submitted}
          onAnother={() => { setSubmitted(false); setMsg({ text: '', isError: false }); }}
          onClose={() => { setActiveFormId(null); onItemChange?.(''); }}
        />
      )}
    </div>
  );
}
