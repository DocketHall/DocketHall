import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { formatLocalDate } from '../api.js';

describe('formatLocalDate', () => {
  beforeEach(() => vi.stubEnv('TZ', 'America/Chicago'));
  afterEach(() => vi.unstubAllEnvs());

  it('shows the local day of an evening timestamp, not the UTC day', () => {
    expect(formatLocalDate('2026-12-22T03:58:00+00:00')).toContain('21');
  });

  it('leaves a calendar date on its own day', () => {
    expect(formatLocalDate('2026-12-22')).toContain('22');
  });

  it('returns the fallback for a missing value', () => {
    expect(formatLocalDate(null, 'n/a')).toBe('n/a');
  });
});
