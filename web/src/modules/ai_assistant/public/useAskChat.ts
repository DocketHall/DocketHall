import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { useEffect, useRef, useState, type RefObject } from 'react';
import { publicStream } from '../../../core/publicFetch.js';
import { aiHistoryPayload } from '../aiHistory.js';
import { readCommandStream } from '../staff/readCommandStream.js';
import type { ChatTurn, CommandReply } from '../types.js';

/** The answer as it should be read aloud: no Markdown punctuation or link addresses. */
function speakable(markdown: string) {
  return String(markdown || '')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_`#>|]+/g, ' ')
    .replace(/[ \t]+/g, ' ')
    .trim();
}

const UNREACHABLE = 'Unable to reach the assistant right now.';

interface Question {
  text: string;
  history: ReturnType<typeof aiHistoryPayload>;
  embedded: boolean;
  activeTab: string;
  signal: AbortSignal;
}

type UpdateReply = (change: (m: ChatTurn) => ChatTurn) => void;

/** Post the question and read the answer as it streams in; resolves to the whole answer. */
async function streamAnswer({ text, history, embedded, activeTab, signal }: Question, update: UpdateReply) {
    const res = await publicStream('/api/ai/public/command/stream', {
      signal,
      body: {
        prompt: text,
        history,
        page_context: { route: embedded ? '/assistant' : '/', title: activeTab || 'home' },
      },
    });
    if (!res.body) throw new Error(UNREACHABLE);

  let streamed = '';
  const { finalPayload, streamErr } = await readCommandStream(res, (evName, payload) => {
    if (evName === 'status') {
      update((m) => ({ ...m, statusText: payload.text || 'Searching public records…' }));
    } else if (evName === 'reset') {
      streamed = '';
      update((m) => ({ ...m, text: '' }));
    } else if (evName === 'delta') {
      const chunk = payload.text || '';
      if (chunk) {
        streamed += chunk;
        update((m) => ({ ...m, text: (m.text || '') + chunk, statusText: '' }));
      }
    }
  }, UNREACHABLE);

    if (streamErr) {
      throw new Error(streamErr);
    }
    const data: Partial<CommandReply> = finalPayload || {};
    const answer = data.reply || streamed || 'No response returned.';
  return answer;
}

/** The visitor's conversation. */
export function useAskChat({ activeTab, embedded, inputRef }: {
  activeTab: string;
  embedded: boolean;
  inputRef: RefObject<HTMLInputElement | null>;
}) {
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  // Spoken status: each answer is read once, when it has finished arriving.
  const [spoken, setSpoken] = useState('');
  const streamAbortRef = useRef<AbortController | null>(null);
  useEffect(() => () => streamAbortRef.current?.abort(), []);

  const form = useAppForm({
    values: { prompt: '' },
    blankAfter: true,
    // The floating panel stays open from page to page.
    guarded: embedded,
    // The box is empty at once, for the next question. The conversation says how this one went.
    send: async ({ prompt }) => {
      if (!prompt.trim() || loading) return NOT_SENT;
      void ask(prompt);
    },
  });

  async function ask(question: string) {
    const text = question.trim();
    if (!text || loading) return;

    const history = aiHistoryPayload(messages);

    setMessages((prev) => [
      ...prev,
      { role: 'user', text },
      { role: 'assistant', text: '', statusText: 'Searching public records…', streaming: true },
    ]);
    form.startOver();
    setError('');
    setLoading(true);
    setSpoken('Searching public records…');
    // Starter questions disappear once used; keep focus in the conversation.
    inputRef.current?.focus();

    const updateLastAssistant: UpdateReply = (updater) => {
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
      const answer = await streamAnswer({ text, history, embedded, activeTab, signal: ctrl.signal }, updateLastAssistant);
      updateLastAssistant((m) => ({ ...m, text: answer, statusText: '', streaming: false }));
      setSpoken(speakable(answer));
    } catch (thrown) {
      // Anything can be thrown. Only these two are read, and only if they are there.
      const err = thrown as { name?: string; message?: string };
      if (err?.name === 'AbortError' || streamAbortRef.current?.signal?.aborted) return;
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        // Nothing was answered: the question goes back to the box below, to send again.
        if (last?.role === 'assistant' && !last.text) {
          return prev.slice(0, -2);
        }
        return prev.map((m, i) => (i === prev.length - 1 ? { ...m, streaming: false, statusText: '' } : m));
      });
      setSpoken('');
      if (!form.getValues('prompt')) form.set('prompt', text);
      setError(err.message || UNREACHABLE);
    } finally {
      setLoading(false);
    }
  }

  const clear = () => {
      setMessages([]);
      setError('');
      setSpoken('');
  };

  return { messages, form, loading, error, spoken, ask, clear };
}
