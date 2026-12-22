import { describe, expect, it } from 'vitest';
import permitsModule from '../index.jsx';

describe('permit routes', () => {
  it('reads the permit type and use from an application link', () => {
    const applyRoute = permitsModule.routes.find((r) => r.match('permits-apply'));
    expect(applyRoute?.match('permits-apply')).toEqual({ initialTypeId: null, initialUseId: null });
    expect(applyRoute?.match('permit-apply?type=2&use=5')).toEqual({ initialTypeId: 2, initialUseId: 5 });
  });
});
