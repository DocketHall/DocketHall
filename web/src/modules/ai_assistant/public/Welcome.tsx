import React from 'react';

const STARTER_PROMPTS = [
  'What are the rules for fence or setback permits?',
  'When is the next City Council meeting?',
  'Show recent public notices and announcements',
  'How do I contact city staff?',
];

/** What can be asked, shown until the first question. */
export default function Welcome({ onAsk: sendPrompt }: { onAsk: (question: string) => void }) {
  return (
    <div className="stack">
      <div
        className="panel box-pad muted-small"
      >
        Ask about published municipal code, upcoming public meetings, city notices, calendar events, forms, or staff directory info.
      </div>
      <div className="kicker">
        Try asking
      </div>
      <div className="stack-md">
        {STARTER_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => sendPrompt(q)}
            className="btn sm"
          >
            {q}
          </button>
        ))}
      </div>
    </div>
  );
}
