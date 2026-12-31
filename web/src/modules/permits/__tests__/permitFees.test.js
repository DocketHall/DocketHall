import { describe, expect, it } from 'vitest';
import cases from '../../../../../tests/fixtures/project_values.json';
import { projectValueProblem } from '../permitFees.js';

// The server reads the same cases.
describe('a typed project value', () => {
  it.each(cases)('reads "$text"', ({ text, ok }) => {
    expect(projectValueProblem(text)).toBe(ok ? '' : 'Enter one amount, such as $15,000, or leave it empty');
  });
});
