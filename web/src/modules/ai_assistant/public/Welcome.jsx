import React from 'react';

const STARTER_PROMPTS = [
  'What are the rules for fence or setback permits?',
  'When is the next City Council meeting?',
  'Show recent public notices and announcements',
  'How do I contact city staff?',
];

/** What can be asked, shown until the first question. */
export default function Welcome({ onAsk: sendPrompt }) {
  return (
    <div className="u-display-flex u-dir-column u-gap-75">
      <div
        className="u-bg-white u-border-1px-solid-slate-200 u-radius-10px u-p-p75rem-p75rem u-fs-80 u-text-slate-600 u-leading-1p45"
      >
        Ask about published municipal code, upcoming public meetings, city notices, calendar events, forms, or staff directory info.
      </div>
      <div className="u-fs-75 u-fw-600 u-text-transform-uppercase u-tracking-p04em u-text-slate-600">
        Try asking
      </div>
      <div className="u-display-flex u-dir-column u-gap-50">
        {STARTER_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => sendPrompt(q)}
            className="u-text-align-left u-bg-white u-border-1px-solid-slate-500 u-radius-8px u-p-p5rem-p75rem u-fs-80 u-text-slate-800 u-cursor-pointer"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
