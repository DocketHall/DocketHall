import '@testing-library/jest-dom/vitest';
import { configure } from '@testing-library/dom';
import { afterEach } from 'vitest';
import { cancelWaitingMessages } from '../core/announce.js';
import { dropHeldFocus } from '../core/holdFocus.js';
import { forgetLoaded } from '../core/loaded.js';
import { failOnWrongAnswers } from './checkAnswer.js';

// A spoken message waits over a second after the focus moves (core/announce.js).
configure({ asyncUtilTimeout: 3000 });

if (!globalThis.localStorage || typeof globalThis.localStorage.getItem !== 'function') {
  const store = new Map();
  globalThis.localStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => { store.set(String(k), String(v)); },
    removeItem: (k) => { store.delete(String(k)); },
    clear: () => { store.clear(); },
  };
}

// library.jsx clears the page before this. It is not imported here: what it imports could not be mocked in a test.
afterEach(() => {
  forgetLoaded();
  cancelWaitingMessages();
  dropHeldFocus();
  // Spoken lines stay on the page for a few seconds, outside what cleanup() removes.
  document.querySelectorAll('[id^="cd-announcer-"]').forEach((region) => region.replaceChildren());
  // Last: it may throw, and the page must be empty for the next test all the same.
  failOnWrongAnswers();
});
