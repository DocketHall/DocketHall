/* The demo's analytics script reports pages without the codes their addresses can hold. */
import { runInThisContext } from 'node:vm';
import { afterEach, expect, test } from 'vitest';
import { readWebFile } from '../../test/sourceFiles.js';

const { pushState, replaceState } = window.history;

afterEach(() => {
  Object.assign(window.history, { pushState, replaceState });
  window.history.replaceState(null, '', '/');
  delete window.dataLayer;
  delete document.referrer;
});

const reported = () => window.dataLayer.map((args) => [...args]).filter(([command]) => command === 'set').at(-1)[1];

test('reports the address and the page before it without what follows the path', () => {
  window.history.replaceState(null, '', '/?reset=secret-code#part');
  Object.defineProperty(document, 'referrer', { value: 'https://demo.example/pay?verify=secret-code', configurable: true });

  runInThisContext(readWebFile('demo-gtag.js'));

  expect(reported()).toEqual({ page_location: `${window.location.origin}/`, page_referrer: 'https://demo.example/pay' });
  const commands = window.dataLayer.map(([command]) => command);
  expect(commands.indexOf('set')).toBeLessThan(commands.indexOf('config'));

  window.history.pushState(null, '', '/records?request=secret-code');
  expect(reported().page_location).toBe(`${window.location.origin}/records`);
  expect(JSON.stringify(window.dataLayer.map((args) => [...args]))).not.toContain('secret-code');
});
