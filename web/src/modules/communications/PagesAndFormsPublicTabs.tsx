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
import { publicFetch } from '../../core/publicFetch.js';
import LoadError from '../../core/LoadError.jsx';
import Tag from '../../core/Tag.jsx';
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
import NotFoundNote from '../../core/NotFoundNote.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../core/contactPrefill.js';
import RichTextContent from '../../core/RichTextContent.jsx';
import { usePublicResource } from '../../core/usePublicResource.js';
import { formatDateOnly } from '../../core/format.js';
import QuickLinks from './pages/QuickLinks.jsx';
import AccessibilityResults from './pages/AccessibilityResults.jsx';
import type { Dispatch, FormEvent, RefObject, SetStateAction } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { PollResults, PublicForm, PublicPage, QuickLink } from './types.js';
import SentConfirmation from '../../core/SentConfirmation.jsx';
import { receiptNote } from '../../core/receiptNote.js';
import ContactHint from '../../core/ContactHint.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import { counted } from '../../core/words.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import type { ClosedFormOut, FormReceiptOut, PublicFormOut, PublicPagesOut } from '../../core/apiTypes/index.js';

interface TabProps {
  me?: Partial<UserPayload> | null;
  initialItemId?: string;
  onItemChange?: (itemId: string) => void;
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
          <Tag>{p.category}</Tag>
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
      <LoadError what="City information" message={loadError} onRetry={onRetry} />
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
    publicFetch<PublicPagesOut>(`/api/pages/public${qs}`, { signal: ctrl.signal })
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
            maxLength={SEARCH_LENGTH}
            aria-label="Search city info pages"
            placeholder="Search city info…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="min-lg"
          />
        </div>

        {!loading && !loadError && !q.trim() && initialItemId
          && !data.pages.some((p) => p.slug === initialItemId || String(p.id) === String(initialItemId)) && (
          initialItemId === 'accessibility-statement' ? (
            <p role="status">
              The city has not published its accessibility statement yet. If you need help using this site, or a document in another format, please contact City Hall.
            </p>
          ) : <NotFoundNote what="page" />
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
          <Tag>
            {frm.form_kind === 'poll' ? 'Opinion Poll' : 'Online Form'}
          </Tag>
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
      <LoadError what="Forms" message={loadError} onRetry={onRetry} />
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
        Current Poll Results ({counted(results.total_votes, 'vote')})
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
  error: unknown;
  busy: boolean;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
}

function ResponseForm({ form, signedIn, needsSignIn, draft, error, busy, onSubmit }: ResponseFormProps) {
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
            <input name="submitter_email" type="email" autoComplete="email" maxLength={EMAIL_LENGTH} value={subEmail} onChange={(e) => setSubEmail(e.target.value)} />
          </Field>
          <Field label={form.allow_anonymous ? 'Phone (optional)' : 'Phone'}>
            <input name="submitter_phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} value={subPhone} onChange={(e) => setSubPhone(e.target.value)} />
          </Field>
        </div>
      )}
      {form.form_kind !== 'poll' && noReply && (
        <ContactHint />
      )}

      <CustomFieldsRenderer fields={form.fields || []} value={responses} onChange={setResponses} />

      <FormError error={error} />

      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy} disabled={needsSignIn}>
          {busy ? 'Submitting…' : (form.form_kind === 'poll' ? 'Submit Vote' : 'Submit Form')}
        </BusyButton>
      </div>
    </form>
  );
}

/** The address names a form that is not open: it has closed, or there is none. */
function MissingForm({ id }: { id: string }) {
  const { data: closed, loading } = usePublicResource<ClosedFormOut>(`/api/forms/public/${encodeURIComponent(id)}/closed`);
  if (loading) return null;
  if (!closed) return <NotFoundNote what="form" />;
  return (
    <p className="box-info box-pad" role="status">
      <strong>{closed.title} is closed.</strong> It took answers until {formatDateOnly(closed.closed_on)}.
    </p>
  );
}

interface ActiveFormPanelProps extends ResponseFormProps {
  headingRef: RefObject<HTMLHeadingElement | null>;
  /** The answer just sent: its number, and whether the email about it was held back. */
  submitted: { id: number; note: string } | null;
  onAnother: () => void;
  onClose: () => void;
}

function ActiveFormPanel({ headingRef, submitted, onAnother, onClose, ...formProps }: ActiveFormPanelProps) {
  const { form } = formProps;
  return (
    <div className="card">
      <div className="between gap-below">
        <h2 ref={headingRef} id="pub-active-form-title" tabIndex={-1} className="flush">{form.title}</h2>
        <button type="button" className="btn sm" onClick={onClose}>Close</button>
      </div>
      {form.description && <p className="muted flush-top">{form.description}</p>}

      {submitted ? (
        <SentConfirmation
          key={submitted.id}
          heading={(
            <>
              Thank you! {form.form_kind === 'poll' ? 'Your vote has been recorded.' : 'Your form has been submitted.'}
              {' '}Your confirmation number is <span className="reference">#{submitted.id}</span>
            </>
          )}
        >
          {submitted.note && <p>{submitted.note}</p>}
          {form.form_kind !== 'poll' && (
            <button type="button" className="btn sm" onClick={onAnother}>
              Submit Another Response
            </button>
          )}
        </SentConfirmation>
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
  useLateContact(me, (known) => {
    setSubName((typed) => typed || known.name);
    setSubEmail((typed) => typed || known.email);
    setSubPhone((typed) => typed || known.phone);
  });
  const [responses, setResponses] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [loadError, setLoadError] = useState('');
  const [submitted, setSubmitted] = useState<ActiveFormPanelProps['submitted']>(null);
  // State updates too late to stop a second click in the same moment.
  const submittingRef = useRef(false);

  const loadForms = useCallback(() => {
    setLoading(true);
    setLoadError('');
    publicFetch<PublicFormOut[]>('/api/forms/public')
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
    setSubmitted(null);
    setResponses({});
    setError(null);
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
    setError(null);
    try {
      const data = await publicFetch<FormReceiptOut>(`/api/forms/public/${activeForm.id}/submit`, {
        body: {
          submitter_name: subName.trim(),
          submitter_email: subEmail.trim(),
          submitter_phone: activeForm.form_kind === 'poll' ? '' : subPhone.trim(),
          responses,
        },
        fallback: 'Submission failed',
      });
      saveKnownContact(contactFromAnswers(formFields, responses));
      saveKnownContact({ name: subName, email: subEmail, phone: subPhone });
      setResponses(fillKnown({}));
      setSubmitted({ id: data.id, note: receiptNote(data.receipt_held_back, subEmail) });
      if (data.poll_results) {
        setForms((prev) => prev.map((f) => (f.id === activeForm.id ? { ...f, poll_results: data.poll_results } : f)));
      }
    } catch (err) {
      setError(err);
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
        {initialItemId && !loading && !loadError && !forms.some((f) => String(f.id) === initialItemId) && (
          <MissingForm id={initialItemId} />
        )}
        <FormList loading={loading} loadError={loadError} forms={forms} activeFormId={activeFormId} onRetry={loadForms} onOpen={openForm} />
      </div>

      {activeForm && (
        <ActiveFormPanel
          form={activeForm}
          signedIn={Boolean(me)}
          needsSignIn={needsSignIn}
          draft={{ subName, setSubName, subEmail, setSubEmail, subPhone, setSubPhone, responses, setResponses }}
          error={error}
          busy={busy}
          onSubmit={handleSubmit}
          headingRef={formHeadingRef}
          submitted={submitted}
          onAnother={() => { setSubmitted(null); setError(null); }}
          onClose={() => { setActiveFormId(null); onItemChange?.(''); }}
        />
      )}
    </div>
  );
}
