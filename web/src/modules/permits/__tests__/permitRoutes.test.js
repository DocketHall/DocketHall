import { describe, expect, it } from 'vitest';
import { movedAddress, resolveRoute } from '../../../core/shell/resolveRoute.js';
import permitsModule from '../index.jsx';

const staff = { permissions: ['permits.manage', 'permits.submit'] };
const open = (path, me = staff) => resolveRoute(path, permitsModule.routes, me);

describe('permit routes', () => {
  it('still leads from the address that the application form used to have', () => {
    expect(movedAddress('permit-apply', permitsModule.routes)).toBe('permits-apply');
  });

  it('opens the application form under the review queue, whose menu entry is on the staff side', () => {
    const form = open('permits-review/new');
    expect(form).toMatchObject({ props: { fromQueue: true }, activeSection: 'permits-review' });
    expect(form.component).toBe(open('permits-apply').component);
    expect(form.component).not.toBe(open('permits-review/7').component);
    expect(open('permits-review/new', { permissions: ['permits.submit'] })).toBeNull();
  });
});
