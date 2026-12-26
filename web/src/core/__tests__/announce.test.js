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

import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { announce } from '../announce.js';

const lines = (kind = 'polite') => [...document.getElementById(`cd-announcer-${kind}`).children].map((line) => line.textContent);

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => {
  vi.runAllTimers();
  vi.useRealTimers();
});

it('speaks a saved message and the result count that follows it', () => {
  announce('Permit saved');
  announce('3 permits found', { delay: 600, topic: 'results' });
  vi.advanceTimersByTime(700);
  expect(lines()).toEqual(['Permit saved', '3 permits found']);
});

it('keeps a saved message when a result count is cancelled', () => {
  announce('Permit saved');
  announce('', { topic: 'results' });
  vi.advanceTimersByTime(700);
  expect(lines()).toEqual(['Permit saved']);
});

it('speaks only the last result count while someone types', () => {
  announce('9 permits found', { delay: 600, topic: 'results' });
  vi.advanceTimersByTime(300);
  announce('3 permits found', { delay: 600, topic: 'results' });
  vi.advanceTimersByTime(700);
  expect(lines()).toEqual(['3 permits found']);
});

it('speaks a message once when two parts of a page report it together, and again later', () => {
  announce('Link copied');
  announce('Link copied');
  vi.advanceTimersByTime(100);
  expect(lines()).toEqual(['Link copied']);
  announce('Link copied');
  vi.advanceTimersByTime(100);
  expect(lines()).toEqual(['Link copied', 'Link copied']);
});

it('keeps urgent messages apart, and clears what has been spoken', () => {
  announce('30 seconds remaining', { assertive: true });
  announce('Now speaking: Pat');
  vi.advanceTimersByTime(100);
  expect(lines('assertive')).toEqual(['30 seconds remaining']);
  expect(lines()).toEqual(['Now speaking: Pat']);
  vi.advanceTimersByTime(8000);
  expect(lines()).toEqual([]);
});

it('drops a message still waiting when the page goes away', () => {
  announce('Permit saved');
  vi.stubGlobal('document', undefined);
  try {
    expect(() => vi.advanceTimersByTime(100)).not.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
  expect(lines()).toEqual([]);
});

it('speaks from inside the dialog on top, and from the page once it closes', () => {
  const dialogs = ['lower', 'upper'].map((name) => {
    const dialog = document.createElement('div');
    dialog.setAttribute('aria-modal', 'true');
    dialog.id = name;
    document.body.append(dialog);
    return dialog;
  });
  announce('Copy requested');
  vi.advanceTimersByTime(100);
  expect(dialogs.map((dialog) => dialog.textContent)).toEqual(['', 'Copy requested']);
  dialogs.forEach((dialog) => dialog.remove());
  announce('Saved');
  vi.advanceTimersByTime(100);
  expect(lines()).toEqual(['Saved']);
});

it('waits until the focus has rested, as after a confirmation closes', () => {
  const button = document.createElement('button');
  document.body.append(button);
  announce('Request received');
  vi.advanceTimersByTime(20);
  button.focus();
  vi.advanceTimersByTime(1100);
  expect(lines()).toEqual([]);
  vi.advanceTimersByTime(100);
  expect(lines()).toEqual(['Request received']);
  button.remove();
});

it('takes back what it said on a topic once that is no longer true', () => {
  announce('Held until 15:16', { topic: 'hold' });
  announce('Saved');
  vi.advanceTimersByTime(1500);
  announce('', { topic: 'hold' });
  expect(lines()).toEqual(['Saved']);
});

it('leaves messages without a topic alone when there is nothing to say', () => {
  announce('Saved');
  vi.advanceTimersByTime(1500);
  announce('');
  expect(lines()).toEqual(['Saved']);
});
