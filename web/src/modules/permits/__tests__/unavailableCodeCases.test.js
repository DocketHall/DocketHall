import { expect, it } from 'vitest';
import { parcelStatus } from '../property/mapGeometry.js';

it('does not call a parcel clear when its code cases could not be counted', () => {
  expect(parcelStatus({ open_code_cases: null, active_permits: 0 }).label).toBe('code cases unavailable');
  expect(parcelStatus({ open_code_cases: 0, active_permits: 0 }).label).toBe('clear');
});
