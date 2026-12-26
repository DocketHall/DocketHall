import { describe, expect, it } from 'vitest';
import permitsModule from '../index.jsx';

describe('permit routes', () => {
  it('reads the permit type and use from an application link', () => {
    const applyRoute = permitsModule.routes.find((r) => r.match('permits-apply'));
    expect(applyRoute?.match('permits-apply')).toEqual({ initialTypeId: null, initialUseId: null });
    expect(applyRoute?.match('permit-apply?type=2&use=5')).toEqual({ initialTypeId: 2, initialUseId: 5 });
  });

  it('opens the application form under the review queue, whose menu entry is on the staff side', () => {
    const opened = (hash) => permitsModule.routes.filter((r) => r.match(hash));
    const [form, ...others] = opened('permits-review/new');
    expect(others).toEqual([]);
    expect(form.match('permits-review/new')).toEqual({ fromQueue: true });
    expect(form.permission).toBe('permits.manage');
    expect(form.component).toBe(opened('permits-apply')[0].component);
    expect(form.component).not.toBe(opened('permits-review/7')[0].component);
  });
});
