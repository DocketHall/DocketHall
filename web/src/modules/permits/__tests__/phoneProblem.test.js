import { describe, expect, it } from 'vitest';
import { phoneProblem, unfinished } from '../apply/useAnswerCheck.js';

describe('a phone number on an application', () => {
  it.each(['', '  ', '651-555-0100', '(651) 555 0100 ext. 12', '+1 651.555.0100', '5550100'])('takes %j', (text) => {
    expect(phoneProblem(text)).toBe('');
  });

  it.each(['abc', '555', '651-555-0100 or so', '1234567890123456'])('refuses %j', (text) => {
    expect(phoneProblem(text)).toMatch(/Enter a phone number/);
  });

  it('is checked before the answers are read back', () => {
    const form = { typeId: 1, useId: 2, applicantEmail: '', applicantPhone: 'abc', estValue: '' };
    expect(unfinished(form, true)?.message).toMatch(/Enter a phone number/);
    expect(unfinished({ ...form, applicantPhone: '651-555-0100' }, true)).toBeNull();
  });
});
