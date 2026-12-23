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
import { createPortal } from 'react-dom';
import ServiceIcon from './ServiceIcon.jsx';
import { scrollBehavior } from './a11y.js';
import { aiHistoryPayload } from './aiHistory.js';
import { api, apiFetch, formatApiError } from './api.js';
import { useToast } from './toast.jsx';
import { MarkdownMessage } from './MarkdownMessage.jsx';
import BusyButton from './BusyButton.jsx';
import { announce } from './announce.js';

export { MarkdownMessage };

const DEFAULT_MODELS = [
  'gemini-3.5-flash-lite',
  'gemini-3.1-flash-lite',
  'gemini-3.8-flash',
  'gemini-3.8-pro',
  'muse-ember-1.1',
];

/** One change the assistant proposes: what it does, who will see it, and every value in full. */
export function ProposedAction({ action }) {
  const details = Array.isArray(action.details) ? action.details : [];
  return (
    <>
      <div className="u-white-space-pre-wrap u-overflow-wrap-anywhere">
        {(details.length > 0 && action.title) || action.summary}
      </div>
      {action.visibility && <div className="u-font-weight-700">{action.visibility}</div>}
      {details.length > 0 && (
        <details>
          <summary className="u-cursor-pointer">Show all details</summary>
          <dl className="u-margin-0p25rem-0-0">
            {details.map((d) => (
              <React.Fragment key={d.label}>
                <dt className="u-font-weight-600">{d.label}</dt>
                <dd className="u-margin-0-0-0p25rem u-white-space-pre-wrap u-overflow-wrap-anywhere">{d.value}</dd>
              </React.Fragment>
            ))}
          </dl>
        </details>
      )}
    </>
  );
}

export default function AiAssistantBar({ onNavigate, currentRoute = '' }) {
  const [status, setStatus] = useState({
    configured: false,
    can_configure: false,
    model: 'gemini-3.8-flash',
    available_models: DEFAULT_MODELS,
    loading: true,
  });
  const streamAbortRef = useRef(null);
  useEffect(() => () => streamAbortRef.current?.abort(), []);
  const [minimized, setMinimized] = useState(true);
  const [pos, setPos] = useState(null);
  const [dockSide, setDockSide] = useState('right');
  const [dragging, setDragging] = useState(false);
  const asideRef = useRef(null);
  const restoreBtnRef = useRef(null);
  const minimizeBtnRef = useRef(null);
  const [prompt, setPrompt] = useState('');
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState([]);
  const chatEndRef = useRef(null);
  const showToast = useToast();
  const inputRef = useRef(null);

  useEffect(() => {
    const loadStatus = () => {
      api('/api/ai/status')
        .then((d) => {
          setStatus({
            configured: !!d?.configured,
            can_configure: !!d?.can_configure,
            model: d?.model || 'gemini-3.8-flash',
            available_models: Array.isArray(d?.available_models) && d.available_models.length ? d.available_models : DEFAULT_MODELS,
            loading: false,
          });
        })
        .catch(() => setStatus((s) => ({ ...s, loading: false })));
    };
    loadStatus();
    window.addEventListener('dockethall:ai-config-changed', loadStatus);
    return () => window.removeEventListener('dockethall:ai-config-changed', loadStatus);
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView?.({ behavior: busy ? 'auto' : scrollBehavior() });
  }, [messages, busy, minimized]);

  // Floating assistant is non-modal: allow Escape inside panel to minimize and restore launcher focus.
  const minimizePanel = () => {
    setMinimized(true);
    requestAnimationFrame(() => restoreBtnRef.current?.focus?.());
  };

  const messagesRef = useRef([]);
  const busyRef = useRef(false);
  const listRef = useRef(null);

  useEffect(() => {
    messagesRef.current = messages;
    busyRef.current = busy;
  }, [messages, busy]);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages]);

  async function runPrompt(rawText) {
    const text = String(rawText || '').trim();
    if (!text || busyRef.current) return;
    const historyPayload = aiHistoryPayload(messagesRef.current);
    setMessages((prev) => [
      ...prev,
      { role: 'user', text },
      { role: 'assistant', text: '', statusText: 'Thinking…', streaming: true, actions: [], pendingActions: [] },
    ]);
    setPrompt('');
    setBusy(true);
    announce('Thinking…');
    const updateLastAssistant = (updater) => {
      setMessages((prev) => {
        const next = [...prev];
        const idx = next.length - 1;
        if (idx >= 0 && next[idx]?.role === 'assistant') {
          next[idx] = updater(next[idx]);
        }
        return next;
      });
    };
    try {
      streamAbortRef.current?.abort();
      const ctrl = new AbortController();
      streamAbortRef.current = ctrl;
      const heading = (document.querySelector('main h1')?.textContent || '').trim().slice(0, 160);
      const routePath = String(currentRoute || window.location.pathname + window.location.search).slice(0, 200);
      const resp = await apiFetch('/api/ai/command/stream', {
        method: 'POST',
        signal: ctrl.signal,
        body: JSON.stringify({
          prompt: text,
          history: historyPayload,
          page_context: { route: routePath, title: heading },
        }),
      });
      if (!resp.ok || !resp.body) {
        const errJson = await resp.json().catch(() => null);
        throw new Error(formatApiError(errJson, `HTTP ${resp.status}`));
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = '';
      let finalPayload = null;
      let streamErr = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const blocks = buf.split('\n\n');
        buf = blocks.pop() || '';
        for (const block of blocks) {
          let evName = 'message';
          const dataLines = [];
          for (const line of block.split('\n')) {
            if (line.startsWith('event:')) evName = line.slice(6).trim();
            else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) continue;
          let payload = {};
          try {
            payload = JSON.parse(dataLines.join('\n'));
          } catch {
            continue;
          }
          if (evName === 'status') {
            updateLastAssistant((m) => ({ ...m, statusText: payload.text || 'Working…' }));
          } else if (evName === 'reset') {
            updateLastAssistant((m) => ({ ...m, text: '' }));
          } else if (evName === 'delta') {
            const chunk = payload.text || '';
            if (chunk) {
              updateLastAssistant((m) => ({ ...m, text: (m.text || '') + chunk, statusText: '' }));
            }
          } else if (evName === 'done') {
            finalPayload = payload;
          } else if (evName === 'error') {
            streamErr = payload.detail || 'AI request failed';
          }
        }
      }

      if (streamErr) {
        throw new Error(streamErr);
      }
      const res = finalPayload || {};
      const actions = Array.isArray(res?.actions) ? res.actions : [];
      const pendingActions = Array.isArray(res?.pending_actions) ? res.pending_actions : [];
      // Announced once, whole, instead of chunk by chunk as it streams in.
      announce(`Assistant said: ${res?.reply || 'Done.'}${pendingActions.length ? ' Proposed changes are waiting for you to confirm.' : ''}`);
      updateLastAssistant((m) => ({
        ...m,
        text: res?.reply || m.text || 'Done.',
        statusText: '',
        streaming: false,
        actions,
        pendingActions,
      }));
      if (actions.length > 0) {
        showToast(actions[0].summary, 'ok');
        window.dispatchEvent(new CustomEvent('dockethall:ai-action', { detail: actions }));
        if (actions[0].route) {
          onNavigate?.(actions[0].route);
        }
      }
    } catch (err) {
      if (err?.name === 'AbortError' || streamAbortRef.current?.signal?.aborted) return;
      const msg = err.message || 'AI request failed';
      updateLastAssistant(() => ({ role: 'assistant', text: `Error: ${msg}`, isError: true, streaming: false }));
      showToast(msg, 'error');
    } finally {
      setBusy(false);
    }
  }

  const runPromptRef = useRef(runPrompt);

  useEffect(() => {
    runPromptRef.current = runPrompt;
  });

  useEffect(() => {
    const onAiAsk = (ev) => {
      const p = ev?.detail?.prompt;
      if (!p) return;
      setMinimized(false);
      runPromptRef.current(p);
    };
    window.addEventListener('dockethall:ai-ask', onAiAsk);
    return () => window.removeEventListener('dockethall:ai-ask', onAiAsk);
  }, []);

  async function handleRun(e) {
    e.preventDefault();
    await runPrompt(prompt);
  }

  async function handleConfirm(msgIndex, pendingActions) {
    if (busy || !Array.isArray(pendingActions) || pendingActions.length === 0) return;
    setBusy(true);
    // Confirm and Cancel are replaced by a status line, so focus moves to the input.
    inputRef.current?.focus();
    try {
      const res = await api('/api/ai/confirm', {
        method: 'POST',
        body: JSON.stringify({
          pending_actions: pendingActions.map((p) => ({
            tool: p.tool,
            args: p.args || {},
            confirm_token: p.confirm_token || '',
          })),
        }),
      });
      const actions = Array.isArray(res?.actions) ? res.actions : [];
      setMessages((prev) => [
        ...prev.map((m, idx) => (idx === msgIndex ? { ...m, resolvedState: 'confirmed' } : m)),
        { role: 'assistant', text: res?.reply || 'Done.', actions },
      ]);
      announce(`Assistant said: ${res?.reply || 'Done.'}`);
      if (actions.length > 0) {
        showToast(actions[0].summary, 'ok');
        window.dispatchEvent(new CustomEvent('dockethall:ai-action', { detail: actions }));
        if (actions[0].route) {
          onNavigate?.(actions[0].route);
        }
      }
    } catch (err) {
      const msg = err.message || 'Failed to apply proposed changes';
      setMessages((prev) => [...prev, { role: 'assistant', text: `Error: ${msg}`, isError: true }]);
      showToast(msg, 'error');
    } finally {
      setBusy(false);
    }
  }

  function handleCancel(msgIndex) {
    if (busy) return;
    inputRef.current?.focus();
    announce('Cancelled. No changes were made.');
    setMessages((prev) => [
      ...prev.map((m, idx) => (idx === msgIndex ? { ...m, resolvedState: 'cancelled' } : m)),
      { role: 'assistant', text: 'Cancelled — no changes were made.' },
    ]);
  }

  function handleTitleBarPointerDown(e) {
    if (e.button !== 0 || e.target.closest('button')) return;
    const box = asideRef.current?.getBoundingClientRect();
    if (!box) return;
    e.preventDefault();
    const startX = e.clientX;
    const startY = e.clientY;
    const origX = box.left;
    const origY = box.top;
    setDragging(true);

    const onMove = (ev) => {
      const maxX = Math.max(8, window.innerWidth - box.width - 8);
      const maxY = Math.max(8, window.innerHeight - box.height - 8);
      const nx = Math.min(Math.max(8, origX + (ev.clientX - startX)), maxX);
      const ny = Math.min(Math.max(8, origY + (ev.clientY - startY)), maxY);
      setPos({ x: nx, y: ny });
    };

    const onUp = () => {
      setDragging(false);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  if (status.loading) return null;

  if (minimized) {
    return (
      <button
        ref={restoreBtnRef}
        type="button"
        className="btn sm staff-assistant-btn"
        aria-haspopup="dialog"
        aria-expanded={false}
        aria-label="Open Staff Assistant"
        onClick={() => {
          setMinimized(false);
          requestAnimationFrame(() => minimizeBtnRef.current?.focus?.());
        }}
      >
        <ServiceIcon id="assistant" size={15} inheritColor />
        <span className="hdr-label">Staff Assistant{messages.length > 0 ? ` (${messages.length})` : ''}</span>
      </button>
    );
  }

  // The header's blur would trap a fixed panel inside it, so the panel lives on <body>.
  return createPortal(
    <aside
      ref={asideRef}
      role="region"
      aria-label="Staff Assistant"
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          e.stopPropagation();
          minimizePanel();
        }
      }}
      style={{
        position: 'fixed',
        ...(pos
          ? { left: `${pos.x}px`, top: `${pos.y}px` }
          : dockSide === 'left'
            ? { left: '1rem', top: '4.5rem' }
            : { right: '1rem', top: '4.5rem' }),
        width: 'min(420px, calc(100vw - 1.5rem))',
        maxHeight: 'min(560px, calc(100vh - 6rem))',
        zIndex: 950,
        display: 'flex',
        flexDirection: 'column',
        background: 'var(--c-white)',
        border: '1px solid var(--c-slate-300)',
        borderRadius: '10px',
        boxShadow: '0 14px 36px rgba(15, 23, 42, 0.22)',
        overflow: 'hidden',
      }}
    >
      <div
        onPointerDown={handleTitleBarPointerDown}
        className="u-display-flex u-align-items-center u-justify-content-space-between u-gap-0p5rem u-padding-0p55rem-0p8rem u-background-0f2942 u-color-white u-user-select-none u-touch-action-none" style={{ cursor: dragging ? 'grabbing' : 'grab' }}
      >
        <div className="u-min-width-0">
          <strong className="u-font-size-0p9rem u-display-block">Staff Assistant</strong>
        </div>
        <div className="u-display-flex u-align-items-center u-gap-0p3rem u-flex-shrink-0">
          <button
            type="button"
            className="btn sm u-font-size-0p74rem"
            onClick={() => {
              setPos(null);
              setDockSide((s) => (s === 'right' ? 'left' : 'right'));
            }}
            title={dockSide === 'right' ? 'Dock window on left' : 'Dock window on right'}
            aria-label={dockSide === 'right' ? 'Dock Left: Staff Assistant' : 'Dock Right: Staff Assistant'}
          >
            {dockSide === 'right' ? 'Dock Left' : 'Dock Right'}
          </button>
          {pos && (
            <button
              type="button"
              className="btn sm u-font-size-0p74rem"
              onClick={() => { setPos(null); inputRef.current?.focus(); }}
              title="Reset window position"
              aria-label="Reset Staff Assistant window position"
            >
              Reset
            </button>
          )}
          {messages.length > 0 && (
            <button
              type="button"
              className="btn sm u-font-size-0p74rem"
              onClick={() => { setMessages([]); inputRef.current?.focus(); }}
              title="Clear chat"
            >
              Clear
            </button>
          )}
          <button
            ref={minimizeBtnRef}
            type="button"
            className="btn sm u-font-size-0p78rem u-font-weight-700"
            onClick={() => {
              setMinimized(true);
              requestAnimationFrame(() => restoreBtnRef.current?.focus?.());
            }}
            aria-label="Minimize Staff Assistant window"
            title="Minimize"
          >
            &minus;
          </button>
        </div>
      </div>

      {!status.configured && (
        <div
          className="u-padding-0p6rem-0p75rem u-background-amber-50 u-border-bottom-1px-solid-amber-200 u-font-size-0p8rem u-color-amber-800 u-display-flex u-align-items-center u-justify-content-space-between u-gap-0p5rem u-flex-wrap-wrap"
        >
          <span>AI API key is not configured.</span>
          {status.can_configure && (
            <button
              type="button"
              className="btn sm u-font-size-0p74rem"
              onClick={() => onNavigate?.('/app/integrations')}
            >
              Email &amp; Integrations &rarr;
            </button>
          )}
        </div>
      )}

      <div
        ref={listRef}
        className="u-flex-1 u-min-height-170px u-max-height-320px u-overflow-y-auto u-padding-0p75rem u-display-flex u-flex-direction-column u-gap-0p55rem u-background-slate-50"
      >
        {messages.length === 0 ? (
          <div className="muted u-font-size-0p82rem u-line-height-1p45">
            Ask me to perform admin tasks, such as:
            <ul className="u-margin-0p35rem-0-0-1p1rem u-padding-0">
              <li>&ldquo;Create an agenda entitled Special Meeting for December 1 at 6pm&rdquo;</li>
              <li>&ldquo;Post a notice about leaf pickup next Monday&rdquo;</li>
              <li>&ldquo;Add a backlog todo to review snowplowing contract&rdquo;</li>
            </ul>
          </div>
        ) : (
          messages.map((m, i) => (
            <div
              key={i}
              style={{
                alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
                maxWidth: '88%',
                padding: '.48rem .7rem',
                borderRadius: '8px',
                fontSize: '.84rem',
                lineHeight: 1.4,
                background: m.role === 'user' ? 'var(--c-0f2942)' : (m.isError ? 'var(--c-red-50)' : 'var(--c-white)'),
                color: m.role === 'user' ? 'var(--c-white)' : (m.isError ? 'var(--c-red-800)' : 'var(--c-slate-900)'),
                border: m.role === 'user' ? 'none' : `1px solid ${m.isError ? 'var(--c-red-200)' : 'var(--c-slate-200)'}`,
              }}
            >
              <span className="sr-only">{m.role === 'user' ? 'You said: ' : 'Assistant said: '}</span>
              {m.role === 'user' || m.isError ? (
                <div className="u-white-space-pre-wrap">{m.text}</div>
              ) : m.streaming && !m.text ? (
                <div className="muted u-font-style-italic">{m.statusText || 'Thinking…'}</div>
              ) : (
                <MarkdownMessage text={m.text} allowStaffLinks />
              )}
              {Array.isArray(m.pendingActions) && m.pendingActions.length > 0 && (
                <div
                  className="u-margin-top-0p45rem u-padding-0p45rem-0p55rem u-background-slate-50 u-border-1px-solid-slate-300 u-border-radius-6px"
                >
                  <div className="u-font-size-0p75rem u-font-weight-700 u-color-slate-700 u-margin-bottom-0p25rem">
                    Proposed Changes:
                  </div>
                  <ul className="u-margin-0-0-0p45rem-1p05rem u-padding-0 u-font-size-0p78rem u-color-slate-800">
                    {m.pendingActions.map((pa, j) => (
                      <li key={j} className="u-margin-bottom-0p35rem">
                        <ProposedAction action={pa} />
                      </li>
                    ))}
                  </ul>
                  {!m.resolvedState ? (
                    <div className="u-display-flex u-gap-0p4rem">
                      <BusyButton
                        type="button"
                        className="btn sm primary"
                        busy={busy}
                        onClick={() => handleConfirm(i, m.pendingActions)}
                        style={{ fontSize: '.75rem' }}
                      >
                        Confirm
                      </BusyButton>
                      <BusyButton
                        type="button"
                        className="btn sm"
                        busy={busy}
                        onClick={() => handleCancel(i)}
                        style={{ fontSize: '.75rem' }}
                      >
                        Cancel
                      </BusyButton>
                    </div>
                  ) : (
                    <span className="muted u-font-size-0p74rem u-font-weight-600">
                      {m.resolvedState === 'confirmed' ? '✓ Confirmed' : '✕ Cancelled'}
                    </span>
                  )}
                </div>
              )}
              {Array.isArray(m.actions) && m.actions.length > 0 && (
                <div className="u-display-flex u-gap-0p35rem u-flex-wrap-wrap u-margin-top-0p4rem">
                  {m.actions.map((act, j) => (
                    act.route ? (
                      <button
                        key={j}
                        type="button"
                        className="btn sm u-font-size-0p75rem"
                        onClick={() => onNavigate?.(act.route)}
                      >
                        Open &rarr;
                      </button>
                    ) : null
                  ))}
                </div>
              )}
            </div>
          ))
        )}
        {busy && (
          <div className="ai-thinking-bubble">
            <span className="ai-thinking-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            <span>Thinking…</span>
          </div>
        )}
        <div ref={chatEndRef} />
      </div>

      <form
        onSubmit={handleRun}
        className="u-display-flex u-gap-0p45rem u-padding-0p6rem-0p75rem u-border-top-1px-solid-slate-200 u-background-white"
      >
        <input
          ref={inputRef}
          type="text"
          aria-label="AI Admin Command"
          placeholder={status.configured ? 'Type a command…' : 'Configure Gemini key in Email & Integrations…'}
          value={prompt}
          maxLength={2000}
          disabled={!status.configured}
          readOnly={busy}
          onChange={(e) => setPrompt(e.target.value)}
          className="u-flex-1 u-min-width-0"
        />
        <BusyButton type="submit" className="btn sm primary" busy={!status.configured || busy || !prompt.trim()}>
          Send
        </BusyButton>
      </form>
    </aside>,
    document.body,
  );
}
