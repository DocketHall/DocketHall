import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api.js';
import { AccountBanners } from '../shell/ShellBanners.jsx';

vi.mock('../api.js', () => ({ api: vi.fn(), downloadBackupArchive: vi.fn() }));

const show = (...permissions) => render(
  <AccountBanners me={{ permissions }} backupStatus={{}} openPasswordDialog={() => {}} refreshBackupBanner={() => {}} showToast={() => {}} />,
);

describe('the warning that the website address is missing', () => {
  afterEach(() => vi.clearAllMocks());

  it('tells an administrator', async () => {
    api.mockResolvedValue({ configured: true, has_site_address: false });
    show('*');
    expect(await screen.findByRole('alert')).toHaveTextContent('APP_BASE_URL');
    expect(screen.getByRole('link', { name: 'How to Set It' })).toHaveAttribute('href', '/app/help/set-up-outgoing-email');
  });

  it('is gone once the address is set', async () => {
    api.mockResolvedValue({ configured: true, has_site_address: true });
    show('*');
    await waitFor(() => expect(api).toHaveBeenCalledWith('/api/notifications/mail-status'));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('says nothing when the server cannot be asked', async () => {
    api.mockRejectedValue(new Error('offline'));
    show('*');
    await waitFor(() => expect(api).toHaveBeenCalled());
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('is not for people who cannot do anything about it', () => {
    show('settings.manage');
    expect(api).not.toHaveBeenCalled();
  });
});
