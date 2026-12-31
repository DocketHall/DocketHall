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

import { openedHeader } from './openedText.js';
import { clearClientSessionCaches } from './session.js';

/** fetch's options, where a plain object `body` is sent as JSON. */
export type ApiOptions = Omit<RequestInit, 'body'> & {
  body?: unknown;
  skipAuthRedirect?: boolean;
  skipReauth?: boolean;
  /** The answers given so far. Requests that are parts of one action share it, so that a question is asked once. */
  answers?: Answers;
  /** For a change to a saved record: the record as the form was opened with it. See `openedText.ts`. */
  opened?: object | null;
};

/** What the person answered to the server's questions, by the key of the question. */
export type Answers = Record<string, { seen: string; reason: string }>;

/** Error raised for a failed API response; `message` is always safe to show. */
export class ApiError extends Error {
  status: number;
  detail: unknown;
  /** The server wants the code from the person's authenticator app as well. */
  needsCode = false;

  constructor(message: string, status = 0, detail: unknown = undefined) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

const STOCK_MESSAGES: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/^Field required$/i, () => 'This is required'],
  [/^String should have at most (\d+) characters?$/i, (m) => `Use ${m[1]} characters or fewer`],
  [/^String should have at least (\d+) characters?$/i, (m) => (m[1] === '1' ? 'This is required' : `Enter at least ${m[1]} characters`)],
  [/^Input should be less than or equal to (.+)$/i, (m) => `Must be ${m[1]} or less`],
  [/^Input should be greater than or equal to (.+)$/i, (m) => `Must be ${m[1]} or more`],
  [/^Input should be less than (.+)$/i, (m) => `Must be less than ${m[1]}`],
  [/^Input should be greater than (.+)$/i, (m) => `Must be more than ${m[1]}`],
  [/^Input should be a valid integer/i, () => 'Enter a whole number'],
  [/^Input should be a valid (number|decimal)/i, () => 'Enter a number'],
  [/^Input should be a valid (date|datetime)/i, () => 'Enter a valid date'],
  [/^Input should be a valid time/i, () => 'Enter a valid time'],
  [/^Input should be a valid (string|boolean|list|dictionary)/i, () => 'This value is not valid'],
];

/**
 * Reword the validation library's stock English ("Input should be less than or equal to 180")
 * in plain terms. Messages the server wrote itself pass through unchanged.
 * `stock` is true when the text does not say which field it means.
 */
export function plainValidationMessage(msg: string): { text: string; stock: boolean } {
  const text = String(msg || '').replace(/^Value error,\s*/i, '');
  for (const [pattern, reword] of STOCK_MESSAGES) {
    const m = text.match(pattern);
    if (m) return { text: reword(m), stock: true };
  }
  return { text, stock: false };
}

/**
 * The key of the field a validation error is about, from its `loc` path, or "". The path starts with where the value
 * was sent, so in `['body', 'body']` the second is a field, such as the text of a message.
 */
export function fieldFromLoc(loc: unknown): string {
  const parts = (Array.isArray(loc) ? loc : []).filter((part): part is string => typeof part === 'string');
  const named = parts[0] === 'body' || parts[0] === 'query' ? parts.slice(1) : parts;
  return named[named.length - 1] || '';
}

/** That field in words: `['body', 'date_observed']` gives "Date observed". */
export function fieldNameFromLoc(loc: unknown) {
  const last = fieldFromLoc(loc);
  const words = last.replace(/_/g, ' ').replace(/\bpct\b/, 'percent').trim();
  return words ? words[0].toUpperCase() + words.slice(1) : '';
}

/**
 * Turn an API error body into readable text. FastAPI validation errors carry a list
 * of objects in `detail`, which must never reach React or `new Error()` directly.
 * A stock message is given the name of its field, so a banner or toast still says what to fix.
 * @param data Parsed response body (or a bare `detail` value)
 */
export function formatApiError(data: unknown, fallback = 'Request failed'): string {
  const detail = data && typeof data === 'object' && !Array.isArray(data) && 'detail' in data ? data.detail : data;
  const one = (d: unknown) => {
    if (typeof d === 'string') return d;
    const given = (d ?? {}) as { msg?: unknown; message?: unknown; loc?: unknown };
    const msg = typeof given.msg === 'string' ? given.msg : (typeof given.message === 'string' ? given.message : '');
    const { text, stock } = plainValidationMessage(msg);
    const field = stock ? fieldNameFromLoc(given.loc) : '';
    return field ? `${field}: ${text[0].toLowerCase()}${text.slice(1)}` : text;
  };
  const text = Array.isArray(detail) ? [...new Set(detail.map(one).filter(Boolean))].join('; ') : one(detail);
  return text || fallback;
}

/** What to say when a refusal has no words of its own, as when the web server turns an upload away before the app sees it. */
export function refusalFallback(status: number) {
  return status === 413 ? 'The file is too large.' : undefined;
}

/**
 * An error for checks a form makes itself, in the shape the server uses, so FormError shows
 * and marks them the same way: `validationError([{ loc: ['body', 'latitude'], msg: '…' }])`.
 */
export function validationError(detail: { loc: string[]; msg: string }[]) {
  return new ApiError(formatApiError({ detail }), 0, detail);
}

/** What the server says when a field is empty, for what is only added to a form and not sent yet. */
export const missingError = (field: string) => validationError([{ loc: ['body', field], msg: 'This is required' }]);

const REAUTH_DETAIL = /^Recent password confirmation required/i;
let _afterWrite: (() => unknown) | null = null;

/** Call `fn` after every write the server accepts (see useUnsavedWarning). */
export function setAfterWrite(fn: (() => unknown) | null) {
  _afterWrite = fn;
}

/** For whatever sends requests: what was typed is saved once a write is accepted. */
export function noteWrite(answer: Response, method = 'GET') {
  if (answer.ok && !['GET', 'HEAD'].includes(method.toUpperCase())) _afterWrite?.();
}

let _reauthHandler: (() => unknown) | null = null;
let _reauthInFlight: Promise<unknown> | null = null;

/** Register the dialog that asks for the password again. Returns an unregister function. */
export function setReauthHandler(handler: () => unknown) {
  _reauthHandler = handler;
  return () => {
    if (_reauthHandler === handler) _reauthHandler = null;
  };
}

function _requestReauth() {
  if (!_reauthInFlight) {
    // _needsReauth has just found a handler.
    _reauthInFlight = Promise.resolve(_reauthHandler!()).finally(() => { _reauthInFlight = null; });
  }
  return _reauthInFlight;
}

async function _needsReauth(r: Response) {
  if (r.status !== 403 || !_reauthHandler || typeof r.clone !== 'function') return false;
  const data = await r.clone().json().catch(() => null);
  return REAUTH_DETAIL.test(typeof data?.detail === 'string' ? data.detail : '');
}

/** Headers and body to send: a plain object goes as JSON; forms and blobs go as they are. */
function _encodeRequest(rawBody: unknown, optHeaders: HeadersInit | undefined) {
  const isForm = rawBody instanceof FormData;
  const headers = isForm
    ? { 'X-Requested-With': 'fetch', ...(optHeaders || {}) }
    : { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch', ...(optHeaders || {}) };
  const body = (!isForm && rawBody !== undefined && rawBody !== null && typeof rawBody === 'object' && !(rawBody instanceof Blob))
    ? JSON.stringify(rawBody)
    : rawBody;
  return { headers, body: body as BodyInit | null | undefined };  // whatever else was given, fetch gets as it is
}

let _signInHolds = 0;

/**
 * Stop a 401 from leaving the page until the returned function is called. A restore signs everyone
 * out, so any other request made while it runs is refused, and leaving then would cut off its answer.
 */
export function holdSignInRedirect() {
  _signInHolds += 1;
  let held = true;
  return () => {
    if (held) _signInHolds -= 1;
    held = false;
  };
}

/** The session is over: forget what was cached and go to sign in, then back here. */
function _leaveForSignIn() {
  clearClientSessionCaches();
  const dest = `${location.pathname || '/app'}${location.search || ''}${location.hash || ''}`;
  location.replace(`/?next=${encodeURIComponent(dest)}`);
  throw new Error('Session expired');
}

/** What the server asks before it goes on. See `ask_first.py`. */
export interface ServerQuestion {
  key: string;
  /** Which wording was shown: the server asks again when it has changed. */
  seen: string;
  title: string;
  because: string[];
  button: string;
  danger: boolean;
  /** The label of the box for a reason, or "" when none is needed. */
  reason: string;
  min_reason: number;
  max_reason: number;
}

/** Shows a question. Gives the reason ("" when none was asked for), or null when the person decides not to go on. */
type QuestionHandler = (question: ServerQuestion) => Promise<string | null>;

let _questionHandler: QuestionHandler | null = null;

/** Register the dialog that shows the server's questions. Returns an unregister function. */
export function setQuestionHandler(handler: QuestionHandler) {
  _questionHandler = handler;
  return () => {
    if (_questionHandler === handler) _questionHandler = null;
  };
}

/** What a request that nobody agreed to says. Error boxes and toasts leave it out: the person has just chosen it. */
export const NOT_CONFIRMED = 'Cancelled. Nothing was changed.';

/** The person was asked and chose not to go on. Nothing was saved, and there is nothing to report. */
export class NotConfirmed extends ApiError {
  constructor() {
    super(NOT_CONFIRMED);  // no status: screens take a 409 to mean that somebody else changed the record
    this.name = 'NotConfirmed';
  }
}

async function _questionIn(r: Response): Promise<ServerQuestion | null> {
  if (r.status !== 409 || !_questionHandler || typeof r.clone !== 'function') return null;
  const data = await r.clone().json().catch(() => null);
  return data?.question ?? null;
}

// Enough for every question one action can raise. A server that keeps asking must not hold the person for ever.
const MAX_QUESTIONS = 5;

/** Send, and as long as the server has a question, ask it and send again with every answer so far. */
async function _sendWithAnswers(send: (extra: HeadersInit) => Promise<Response>, answers: Answers): Promise<Response> {
  const given = (): HeadersInit => (Object.keys(answers).length ? { 'X-Confirmed': encodeURIComponent(JSON.stringify(answers)) } : {});
  let r = await send(given());
  for (let asked = 0; asked < MAX_QUESTIONS; asked += 1) {
    const question = await _questionIn(r);
    if (!question) return r;
    const reason = await _questionHandler!(question);  // _questionIn found it
    if (reason === null) throw new NotConfirmed();
    answers[question.key] = { seen: question.seen, reason };
    r = await send(given());
  }
  return r;
}

/**
 * Perform an authenticated raw fetch request with CSRF header, 401 session handling,
 * a password re-confirmation prompt (then one retry) for sensitive actions, and the server's own questions.
 * Throws `NotConfirmed` when the person decides not to go on.
 */
export async function apiFetch(path: string, opts: ApiOptions = {}): Promise<Response> {
  const { headers: optHeaders, skipAuthRedirect, skipReauth, answers = {}, opened, ...restOpts } = opts;
  const { headers, body } = _encodeRequest(restOpts.body, { ...optHeaders, ...openedHeader(opened ?? {}) });
  const sendOnce = (extra: HeadersInit) => fetch(path, { credentials: 'same-origin', ...restOpts, headers: { ...headers, ...extra }, body });
  const r = await _sendWithAnswers(async (extra) => {
    const first = await sendOnce(extra);
    return !skipReauth && await _needsReauth(first) && await _requestReauth() ? sendOnce(extra) : first;
  }, answers);
  if (r.status === 401 && !skipAuthRedirect && !_signInHolds) {
    _leaveForSignIn();
  }
  noteWrite(r, restOpts.method);
  return r;
}

/**
 * Perform an authenticated JSON or FormData API request.
 */
export async function api<T = unknown>(path: string, opts: ApiOptions = {}): Promise<T> {
  const r = await apiFetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    throw new ApiError(formatApiError(data, refusalFallback(r.status)), r.status, data?.detail);
  }
  return data;
}
