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

import { useEffect, useRef, useState } from 'react';
import { aiHistoryPayload } from '../aiHistory.js';
import { announce } from '../../../core/announce.js';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { readCommandStream } from './readCommandStream.js';
import { reportActions } from './reportActions.js';
import { sendCommand } from './sendCommand.js';

/** How a progress event changes the reply that is being written. */
const applyProgress = (evName, payload, update) => {
  if (evName === 'status') {
    update((m) => ({ ...m, statusText: payload.text || 'Working…' }));
  } else if (evName === 'reset') {
    update((m) => ({ ...m, text: '' }));
  } else if (evName === 'delta') {
    const chunk = payload.text || '';
    if (chunk) {
      update((m) => ({ ...m, text: (m.text || '') + chunk, statusText: '' }));
    }
  }
};

/** The finished answer: its text, what it did, and what it wants confirmed. */
const readReply = (finalPayload) => {
  const res = finalPayload || {};
  const actions = Array.isArray(res?.actions) ? res.actions : [];
  const pendingActions = Array.isArray(res?.pending_actions) ? res.pending_actions : [];
  return { res, actions, pendingActions };
};

/**
 * The conversation: sending a command, and confirming or cancelling what it proposes.
 * @param {object} options
 * @param {(route: string) => void} [options.onNavigate]
 * @param {string} options.currentRoute
 * @param {{current: HTMLInputElement | null}} options.inputRef
 */
export function useAssistantChat({ onNavigate, currentRoute, inputRef }) {
  const streamAbortRef = useRef(null);
  useEffect(() => () => streamAbortRef.current?.abort(), []);
  const [prompt, setPrompt] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [messages, setMessages] = useState([]);
  const showToast = useToast();
  const messagesRef = useRef([]);
  const busyRef = useRef(false);

  useEffect(() => {
    messagesRef.current = messages;
    busyRef.current = busy || confirming;
  }, [messages, busy, confirming]);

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
      const resp = await sendCommand({ text, history: historyPayload, currentRoute, signal: ctrl.signal });

      const { finalPayload, streamErr } = await readCommandStream(resp, (evName, payload) => {
        applyProgress(evName, payload, updateLastAssistant);
      });

      if (streamErr) {
        throw new Error(streamErr);
      }
      const { res, actions, pendingActions } = readReply(finalPayload);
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
      reportActions(actions, { showToast, onNavigate });
    } catch (err) {
      if (err?.name === 'AbortError' || streamAbortRef.current?.signal?.aborted) return;
      const msg = err.message || 'AI request failed';
      updateLastAssistant(() => ({ role: 'assistant', text: `Error: ${msg}`, isError: true, streaming: false }));
      showToast(msg, 'error');
    } finally {
      setBusy(false);
    }
  }

  const updateAction = (msgIndex, actionIndex, change) => {
    setMessages((prev) => prev.map((m, i) => (i !== msgIndex ? m : {
      ...m, pendingActions: m.pendingActions.map((pa, j) => (j === actionIndex ? { ...pa, ...change } : pa)),
    })));
  };

  async function handleConfirm(msgIndex, actionIndex, othersWait) {
    const proposed = messages[msgIndex]?.pendingActions?.[actionIndex];
    if (busy || confirming || !proposed || proposed.state) return;
    setConfirming(true);
    // Confirm and Cancel are replaced by a status line, so focus moves to the input.
    if (!othersWait) inputRef.current?.focus();
    try {
      const res = await api('/api/ai/confirm', {
        method: 'POST',
        body: JSON.stringify({
          pending_actions: [{ tool: proposed.tool, args: proposed.args || {}, confirm_token: proposed.confirm_token || '' }],
        }),
      });
      const actions = Array.isArray(res?.actions) ? res.actions : [];
      const outcome = res?.reply || 'Done.';
      updateAction(msgIndex, actionIndex, {
        state: actions.length ? 'confirmed' : 'failed', outcome, route: actions[0]?.route, error: '',
      });
      announce(`Assistant said: ${outcome}`);
      // Opening the changed screen waits until nothing is left to confirm.
      reportActions(actions, { showToast, onNavigate: othersWait ? undefined : onNavigate });
    } catch (err) {
      const msg = err.message || 'Failed to apply proposed changes';
      updateAction(msgIndex, actionIndex, { error: `Error: ${msg}` });
      showToast(msg, 'error');
    } finally {
      setConfirming(false);
    }
  }

  function handleCancel(msgIndex, actionIndex, othersWait) {
    if (busy || confirming) return;
    if (!othersWait) inputRef.current?.focus();
    announce('Cancelled. No changes were made.');
    updateAction(msgIndex, actionIndex, { state: 'cancelled', error: '' });
  }

  return { prompt, setPrompt, busy: busy || confirming, thinking: busy, messages, setMessages, runPrompt, handleConfirm, handleCancel };
}
