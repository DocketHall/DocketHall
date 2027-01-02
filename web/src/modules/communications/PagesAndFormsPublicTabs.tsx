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


import React, { useEffect, useRef, useState } from 'react';
import { useWatch } from 'react-hook-form';
import { publicFetch } from '../../core/publicFetch.js';
import LoadError from '../../core/LoadError.jsx';
import Tag from '../../core/Tag.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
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
import { usePublicApi } from '../../core/usePublicApi.js';
import { listOf, useSettled } from '../../core/loaded.js';
import { formatDateOnly } from '../../core/format.js';
import QuickLinks from './pages/QuickLinks.jsx';
import AccessibilityResults from './pages/AccessibilityResults.jsx';
import type { RefObject } from 'react';
import type { UserPayload } from '../../core/types.js';
import type { PollResults, PublicForm, PublicPage } from './types.js';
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
  onRetry: () => unknown;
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

/** The pages that match a search, and the quick links, which are the same for every search. */
function usePublicPageList(q: string) {
  const search = useSettled(q.trim(), 150);
  const all = usePublicApi<PublicPagesOut>('/api/pages/public');
  const found = usePublicApi<PublicPagesOut>(`/api/pages/public${search ? `?q=${encodeURIComponent(search)}` : ''}`, { keep: true });
  return {
    pages: listOf(found.data?.pages), quickLinks: listOf(all.data?.quick_links),
    loading: found.loading || found.stale || search !== q.trim(), loadError: found.error, reload: found.reload,
  };
}

export function PagesPublicTab({ me = null, initialItemId = '', onItemChange }: TabProps) {
  const [q, setQ] = useState('');
  const { pages, quickLinks, loading, loadError, reload } = usePublicPageList(q);
  const [openId, setOpenId] = useOpenPage(initialItemId, pages);
  usePageTitle(pages.find((p) => p.id === openId)?.title
    || (initialItemId === 'accessibility-statement' ? 'Accessibility Statement' : ''));
  useResultAnnouncement(q, loading ? null : countFound(pages.length, 'page'));

  function toggle(p: PublicPage) {
    const nextOpen = openId === p.id ? null : p.id;
    setOpenId(nextOpen);
    onItemChange?.(nextOpen ? (p.slug || String(p.id)) : '');
  }

  return (
    <div className="stack-lg">
      {quickLinks.length > 0 && <QuickLinks links={quickLinks} />}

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
          && !pages.some((p) => p.slug === initialItemId || String(p.id) === String(initialItemId)) && (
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

        <PageList loading={loading} loadError={loadError} pages={pages} q={q} openId={openId} onRetry={reload} onToggle={toggle} />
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
  onRetry: () => unknown;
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

/** An answer that was sent: its number, and whether the email about it was held back. */
interface Submitted {
  id: number;
  note: string;
}

interface ResponseFormProps {
  form: PublicForm;
  me: TabProps['me'];
  onSent: (submitted: Submitted, results: PublicForm['poll_results']) => void;
}

function ResponseForm({ form, me, onSent }: ResponseFormProps) {
  const isPoll = form.form_kind === 'poll';
  const needsSignIn = isPoll && !form.allow_anonymous && !me;
  const [values] = useState(() => {
    const known = loadKnownContact(me);
    return { submitter_name: known.name, submitter_email: known.email, submitter_phone: known.phone, responses: {} };
  });
  // Questions about the sender start with what is known; anything already typed or cleared stays.
  const answers = (typed: Record<string, unknown>) => ({ ...answersFromContact(form.fields, loadKnownContact(me)), ...typed });
  const draft = useAppForm({
    values,
    send: async (typed) => {
      if (needsSignIn) return NOT_SENT;
      const responses = answers(typed.responses);
      const receipt = await publicFetch<FormReceiptOut>(`/api/forms/public/${form.id}/submit`, {
        body: {
          submitter_name: typed.submitter_name.trim(),
          submitter_email: typed.submitter_email.trim(),
          submitter_phone: isPoll ? '' : typed.submitter_phone.trim(),
          responses,
        },
        fallback: 'Submission failed',
      });
      saveKnownContact(contactFromAnswers(form.fields, responses));
      saveKnownContact({ name: typed.submitter_name, email: typed.submitter_email, phone: typed.submitter_phone });
      return receipt;
    },
    done: (receipt, typed) => onSent({ id: receipt.id, note: receiptNote(receipt.receipt_held_back, typed.submitter_email) }, receipt.poll_results),
  });
  useLateContact(me, (known) => draft.prefill({ submitter_name: known.name, submitter_email: known.email, submitter_phone: known.phone }));
  const [email, phone, typed] = useWatch({ control: draft.control, name: ['submitter_email', 'submitter_phone', 'responses'] });
  const noReply = !form.allow_anonymous && !email.trim() && !phone.trim();
  return (
    <Form of={draft} className="form-stack">
      {form.form_kind === 'poll' && (
        <p className="flush">
          {form.allow_anonymous
            ? 'This is an informal poll. Anyone can vote without signing in, so the results are not an official count.'
            : `Each person can vote once.${me ? '' : ' Sign in to your account to vote.'}`}
        </p>
      )}
      {form.form_kind !== 'poll' && (
        <div className="field-row">
          <Field label={form.allow_anonymous ? 'Your Name (optional)' : 'Your Name'} required={!form.allow_anonymous}>
            <input autoComplete="name" maxLength={160} {...draft.register('submitter_name')} />
          </Field>
          <Field label={form.allow_anonymous ? 'Email (optional)' : 'Email'}>
            <input type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...draft.register('submitter_email')} />
          </Field>
          <Field label={form.allow_anonymous ? 'Phone (optional)' : 'Phone'}>
            <input type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...draft.register('submitter_phone')} />
          </Field>
        </div>
      )}
      {form.form_kind !== 'poll' && noReply && (
        <ContactHint />
      )}

      <CustomFieldsRenderer fields={form.fields || []} value={answers(typed)} onChange={(next) => draft.set('responses', next)} />

      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={draft.busy} disabled={needsSignIn}>
          {draft.busy ? 'Submitting…' : (form.form_kind === 'poll' ? 'Submit Vote' : 'Submit Form')}
        </BusyButton>
      </div>
    </Form>
  );
}

/** The address names a form that is not open: it has closed, or there is none. */
function MissingForm({ id }: { id: string }) {
  const { data: closed, loading } = usePublicApi<ClosedFormOut>(`/api/forms/public/${encodeURIComponent(id)}/closed`);
  if (loading) return null;
  if (!closed) return <NotFoundNote what="form" />;
  return (
    <p className="box-info box-pad" role="status">
      <strong>{closed.title} is closed.</strong> It took answers until {formatDateOnly(closed.closed_on)}.
    </p>
  );
}

interface ActiveFormPanelProps {
  form: PublicForm;
  me: TabProps['me'];
  headingRef: RefObject<HTMLHeadingElement | null>;
  onResults: (results: PollResults) => void;
  onClose: () => void;
}

/** Give it the number of the form as its `key`: answers and thanks belong to one form only. */
function ActiveFormPanel({ form, me, headingRef, onResults, onClose }: ActiveFormPanelProps) {
  const [submitted, setSubmitted] = useState<Submitted | null>(null);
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
            <button type="button" className="btn sm" onClick={() => setSubmitted(null)}>
              Submit Another Response
            </button>
          )}
        </SentConfirmation>
      ) : (
        <ResponseForm
          form={form}
          me={me}
          onSent={(sent, results) => {
            setSubmitted(sent);
            if (results) onResults(results);
          }}
        />
      )}

      {form.form_kind === 'poll' && form.show_poll_results && form.poll_results && (
        <PollResultsPanel form={form} results={form.poll_results} />
      )}
    </div>
  );
}

export function FormsPublicTab({ me = null, initialItemId = '', onItemChange }: TabProps) {
  const { data, loading, error: loadError, reload, change } = usePublicApi<PublicFormOut[]>('/api/forms/public');
  const forms = listOf(data);
  // The number of the open form, or its name in the address.
  const [opened, setOpened] = useState(initialItemId);
  useEffect(() => { setOpened(initialItemId); }, [initialItemId]);

  const activeForm = forms.find((f) => String(f.id) === opened) || forms.find((f) => f.slug === opened) || null;
  const activeFormId = activeForm?.id ?? (Number(opened) || null);
  const formHeadingRef = useViewFocus(activeFormId, { ready: Boolean(activeForm) });
  usePageTitle(activeForm?.title);

  /** The page follows the address, which stays as it is when somebody keeps what they were typing. */
  const show = (id: number | null) => {
    if (onItemChange) onItemChange(id ? String(id) : '');
    else setOpened(id ? String(id) : '');
  };

  const openForm = (id: number) => {
    // Pressed again, it takes the person back to the form they are filling in.
    if (id === activeFormId) formHeadingRef.current?.focus();
    else show(id);
  };

  return (
    <div className="stack-lg">
      <div className="card">
        <p className="muted gap-below flush-top">
          Submit city applications, data requests, and vote in community polls.
        </p>
        {initialItemId && !loading && !loadError && !forms.some((f) => String(f.id) === initialItemId || f.slug === initialItemId) && (
          <MissingForm id={initialItemId} />
        )}
        <FormList loading={loading} loadError={loadError} forms={forms} activeFormId={activeFormId} onRetry={reload} onOpen={openForm} />
      </div>

      {activeForm && (
        <ActiveFormPanel
          key={activeForm.id}
          form={activeForm}
          me={me}
          headingRef={formHeadingRef}
          onResults={(results) => change((rows) => rows.map((f) => (f.id === activeForm.id ? { ...f, poll_results: results } : f)))}
          onClose={() => show(null)}
        />
      )}
    </div>
  );
}
