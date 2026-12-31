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

import React, { useEffect, useRef, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { scrollBehavior } from '../../core/a11y.js';
import { MarkdownMessage } from '../../core/MarkdownMessage.jsx';
import AssistantLauncher from './staff/AssistantLauncher.jsx';
import ChatLog from './staff/ChatLog.jsx';
import PanelHeader from './staff/PanelHeader.jsx';
import PromptForm from './staff/PromptForm.jsx';
import SetupNotice from './staff/SetupNotice.jsx';
import { useAiStatus } from './staff/useAiStatus.js';
import { useAssistantChat } from './staff/useAssistantChat.js';
import { usePanelPosition } from './staff/usePanelPosition.js';

export { MarkdownMessage };
export { ProposedAction } from './staff/ProposedAction.jsx';

interface AiAssistantBarProps {
  onNavigate?: (route: string) => void;
  currentRoute?: string;
}

export default function AiAssistantBar({ onNavigate, currentRoute = '' }: AiAssistantBarProps) {
  const status = useAiStatus();
  const [minimized, setMinimized] = useState(true);
  const asideRef = useRef<HTMLElement>(null);
  const restoreBtnRef = useRef<HTMLButtonElement>(null);
  const minimizeBtnRef = useRef<HTMLButtonElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const position = usePanelPosition(asideRef);
  const { pos, dockSide } = position;
  const { prompt, setPrompt, busy, thinking, messages, setMessages, runPrompt, handleConfirm, handleCancel } =
    useAssistantChat({ onNavigate, currentRoute, inputRef });

  // Deciding on a proposed change adds no text, so the list stays where the person is reading.
  const lastText = messages.at(-1)?.text;

  useEffect(() => {
    chatEndRef.current?.scrollIntoView?.({ behavior: thinking ? 'auto' : scrollBehavior() });
  }, [messages.length, lastText, thinking, minimized]);

  // Floating assistant is non-modal: allow Escape inside panel to minimize and restore launcher focus.
  const minimizePanel = () => {
    setMinimized(true);
    requestAnimationFrame(() => restoreBtnRef.current?.focus?.());
  };


  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages.length, lastText]);

  const runPromptRef = useRef(runPrompt);

  useEffect(() => {
    runPromptRef.current = runPrompt;
  });

  useEffect(() => {
    const onAiAsk = (ev: Event) => {
      // Other screens raise this event to put a question to the assistant.
      const asked = ev as CustomEvent<{ prompt?: string } | null>;
      const p = asked?.detail?.prompt;
      if (!p) return;
      setMinimized(false);
      void runPromptRef.current(p);
    };
    window.addEventListener('dockethall:ai-ask', onAiAsk);
    return () => window.removeEventListener('dockethall:ai-ask', onAiAsk);
  }, []);

  async function handleRun(e: FormEvent) {
    e.preventDefault();
    await runPrompt(prompt);
  }

  if (status.loading) return null;

  if (minimized) {
    return (
      <AssistantLauncher
        buttonRef={restoreBtnRef}
        messageCount={messages.length}
        onOpen={() => {
          setMinimized(false);
          requestAnimationFrame(() => minimizeBtnRef.current?.focus?.());
        }}
      />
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
        background: 'var(--cd-white)',
        border: '1px solid var(--cd-slate-300)',
        borderRadius: '10px',
        boxShadow: '0 14px 36px var(--cd-shade-strong)',
        overflow: 'hidden',
      }}
    >
      <PanelHeader
        position={position}
        inputRef={inputRef}
        minimizeBtnRef={minimizeBtnRef}
        hasMessages={messages.length > 0}
        onClear={() => setMessages([])}
        onMinimize={minimizePanel}
      />

      {!status.configured && <SetupNotice canConfigure={status.can_configure} onNavigate={onNavigate} />}

      <ChatLog
        listRef={listRef}
        chatEndRef={chatEndRef}
        messages={messages}
        busy={busy}
        thinking={thinking}
        outsideSites={status.external_search_urls}
        handleConfirm={handleConfirm}
        handleCancel={handleCancel}
        onNavigate={onNavigate}
      />

      <PromptForm
        configured={status.configured}
        inputRef={inputRef}
        prompt={prompt}
        setPrompt={setPrompt}
        busy={busy}
        onSubmit={handleRun}
      />
    </aside>,
    document.body,
  );
}
