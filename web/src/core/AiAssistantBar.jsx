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
import { scrollBehavior } from './a11y.js';
import { aiHistoryPayload } from './aiHistory.js';
import { api, apiFetch, formatApiError } from './api.js';
import { useToast } from './toast.jsx';
import { MarkdownMessage } from './MarkdownMessage.jsx';
import ServiceIcon from './ServiceIcon.jsx';
import BusyButton from './BusyButton.jsx';
import { announce } from './announce.js';
import { useMediaQuery } from './useMediaQuery.js';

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
      <div style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
        {(details.length > 0 && action.title) || action.summary}
      </div>
      {action.visibility && <div style={{ fontWeight: 700 }}>{action.visibility}</div>}
      {details.length > 0 && (
        <details>
          <summary style={{ cursor: 'pointer' }}>Show all details</summary>
          <dl style={{ margin: '.25rem 0 0' }}>
            {details.map((d) => (
              <React.Fragment key={d.label}>
                <dt style={{ fontWeight: 600 }}>{d.label}</dt>
                <dd style={{ margin: '0 0 .25rem', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{d.value}</dd>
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
  const phone = useMediaQuery('(max-width: 820px)');
  const [typingElsewhere, setTypingElsewhere] = useState(false);

  // On phones the launcher floats over form fields, so it steps aside while one has focus.
  useEffect(() => {
    if (!phone) {
      setTypingElsewhere(false);
      return undefined;
    }
    const check = () => setTypingElsewhere(Boolean(
      document.activeElement?.matches?.('input, textarea, select, [contenteditable="true"], canvas'),
    ));
    const onFocusOut = () => setTimeout(check, 0);
    document.addEventListener('focusin', check);
    document.addEventListener('focusout', onFocusOut);
    return () => {
      document.removeEventListener('focusin', check);
      document.removeEventListener('focusout', onFocusOut);
    };
  }, [phone]);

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
      <div
        style={{
          position: 'fixed',
          ...(dockSide === 'left' ? { left: '1rem' } : { right: '1rem' }),
          bottom: '1rem',
          zIndex: 950,
        }}
      >
        <button
          ref={restoreBtnRef}
          type="button"
          className="btn primary ai-launcher"
          aria-haspopup="dialog"
          aria-expanded={false}
          onClick={() => {
            setMinimized(false);
            requestAnimationFrame(() => minimizeBtnRef.current?.focus?.());
          }}
          aria-label="Ask City Hall: restore window"
          title="Ask City Hall"
          style={{
            borderRadius: '999px',
            padding: phone ? 0 : '.55rem 1rem',
            fontWeight: 600,
            ...(phone ? { width: 44, height: 44 } : null),
            ...(typingElsewhere ? { visibility: 'hidden' } : null),
          }}
        >
          {phone
            ? <ServiceIcon id="ai_assistant" size={20} inheritColor />
            : <>Ask City Hall{messages.length > 0 ? ` (${messages.length})` : ''} <span aria-hidden="true">&#9650;</span></>}
        </button>
      </div>
    );
  }

  return (
    <aside
      ref={asideRef}
      role="region"
      aria-label="AI Admin Assistant"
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
            ? { left: '1rem', bottom: '1rem' }
            : { right: '1rem', bottom: '1rem' }),
        width: 'min(420px, calc(100vw - 1.5rem))',
        maxHeight: 'min(560px, calc(100vh - 2rem))',
        zIndex: 950,
        display: 'flex',
        flexDirection: 'column',
        background: '#ffffff',
        border: '1px solid #cbd5e1',
        borderRadius: '10px',
        boxShadow: '0 14px 36px rgba(15, 23, 42, 0.22)',
        overflow: 'hidden',
      }}
    >
      <div
        onPointerDown={handleTitleBarPointerDown}
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '.5rem',
          padding: '.55rem .8rem',
          background: '#0f2942',
          color: '#ffffff',
          cursor: dragging ? 'grabbing' : 'grab',
          userSelect: 'none',
          touchAction: 'none',
        }}
      >
        <div style={{ minWidth: 0 }}>
          <strong style={{ fontSize: '.9rem', display: 'block' }}>AI Admin Assistant</strong>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.3rem', flexShrink: 0 }}>
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              setPos(null);
              setDockSide((s) => (s === 'right' ? 'left' : 'right'));
            }}
            title={dockSide === 'right' ? 'Dock window on left' : 'Dock window on right'}
            aria-label={dockSide === 'right' ? 'Dock Left: AI Assistant' : 'Dock Right: AI Assistant'}
            style={{ fontSize: '.74rem' }}
          >
            {dockSide === 'right' ? 'Dock Left' : 'Dock Right'}
          </button>
          {pos && (
            <button
              type="button"
              className="btn sm"
              onClick={() => { setPos(null); inputRef.current?.focus(); }}
              title="Reset window position"
              aria-label="Reset AI Assistant window position"
              style={{ fontSize: '.74rem' }}
            >
              Reset
            </button>
          )}
          {messages.length > 0 && (
            <button
              type="button"
              className="btn sm"
              onClick={() => { setMessages([]); inputRef.current?.focus(); }}
              title="Clear chat"
              style={{ fontSize: '.74rem' }}
            >
              Clear
            </button>
          )}
          <button
            ref={minimizeBtnRef}
            type="button"
            className="btn sm"
            onClick={() => {
              setMinimized(true);
              requestAnimationFrame(() => restoreBtnRef.current?.focus?.());
            }}
            aria-label="Minimize AI Assistant window"
            title="Minimize"
            style={{ fontSize: '.78rem', fontWeight: 700 }}
          >
            &minus;
          </button>
        </div>
      </div>

      {!status.configured && (
        <div
          style={{
            padding: '.6rem .75rem',
            background: '#fffbeb',
            borderBottom: '1px solid #fde68a',
            fontSize: '.8rem',
            color: '#92400e',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '.5rem',
            flexWrap: 'wrap',
          }}
        >
          <span>AI API key is not configured.</span>
          {status.can_configure && (
            <button
              type="button"
              className="btn sm"
              onClick={() => onNavigate?.('/app/integrations')}
              style={{ fontSize: '.74rem' }}
            >
              Email &amp; Integrations &rarr;
            </button>
          )}
        </div>
      )}

      <div
        ref={listRef}
        style={{
          flex: 1,
          minHeight: '170px',
          maxHeight: '320px',
          overflowY: 'auto',
          padding: '.75rem',
          display: 'flex',
          flexDirection: 'column',
          gap: '.55rem',
          background: '#f8fafc',
        }}
      >
        {messages.length === 0 ? (
          <div className="muted" style={{ fontSize: '.82rem', lineHeight: 1.45 }}>
            Ask me to perform admin tasks, such as:
            <ul style={{ margin: '.35rem 0 0 1.1rem', padding: 0 }}>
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
                background: m.role === 'user' ? '#0f2942' : (m.isError ? '#fef2f2' : '#ffffff'),
                color: m.role === 'user' ? '#ffffff' : (m.isError ? '#991b1b' : '#0f172a'),
                border: m.role === 'user' ? 'none' : `1px solid ${m.isError ? '#fecaca' : '#e2e8f0'}`,
              }}
            >
              <span className="sr-only">{m.role === 'user' ? 'You said: ' : 'Assistant said: '}</span>
              {m.role === 'user' || m.isError ? (
                <div style={{ whiteSpace: 'pre-wrap' }}>{m.text}</div>
              ) : m.streaming && !m.text ? (
                <div className="muted" style={{ fontStyle: 'italic' }}>{m.statusText || 'Thinking…'}</div>
              ) : (
                <MarkdownMessage text={m.text} allowStaffLinks />
              )}
              {Array.isArray(m.pendingActions) && m.pendingActions.length > 0 && (
                <div
                  style={{
                    marginTop: '.45rem',
                    padding: '.45rem .55rem',
                    background: '#f8fafc',
                    border: '1px solid #cbd5e1',
                    borderRadius: '6px',
                  }}
                >
                  <div style={{ fontSize: '.75rem', fontWeight: 700, color: '#334155', marginBottom: '.25rem' }}>
                    Proposed Changes:
                  </div>
                  <ul style={{ margin: '0 0 .45rem 1.05rem', padding: 0, fontSize: '.78rem', color: '#1e293b' }}>
                    {m.pendingActions.map((pa, j) => (
                      <li key={j} style={{ marginBottom: '.35rem' }}>
                        <ProposedAction action={pa} />
                      </li>
                    ))}
                  </ul>
                  {!m.resolvedState ? (
                    <div style={{ display: 'flex', gap: '.4rem' }}>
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
                    <span className="muted" style={{ fontSize: '.74rem', fontWeight: 600 }}>
                      {m.resolvedState === 'confirmed' ? '✓ Confirmed' : '✕ Cancelled'}
                    </span>
                  )}
                </div>
              )}
              {Array.isArray(m.actions) && m.actions.length > 0 && (
                <div style={{ display: 'flex', gap: '.35rem', flexWrap: 'wrap', marginTop: '.4rem' }}>
                  {m.actions.map((act, j) => (
                    act.route ? (
                      <button
                        key={j}
                        type="button"
                        className="btn sm"
                        style={{ fontSize: '.75rem' }}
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
        style={{
          display: 'flex',
          gap: '.45rem',
          padding: '.6rem .75rem',
          borderTop: '1px solid #e2e8f0',
          background: '#ffffff',
        }}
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
          style={{ flex: 1, minWidth: 0 }}
        />
        <BusyButton type="submit" className="btn sm primary" busy={!status.configured || busy || !prompt.trim()}>
          Send
        </BusyButton>
      </form>
    </aside>
  );
}
