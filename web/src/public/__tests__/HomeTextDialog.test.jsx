import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { hasUnsavedChanges } from '../../core/unsavedChanges.js';
import { serveApi, sentBodies } from '../../test/api.js';
import HomeTextDialog from '../home/HomeTextDialog.jsx';

const mockApi = vi.fn();
vi.mock('../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const branding = { city_title: 'Oakridge', home_heading: 'Hello', home_intro_body: 'Open daily', home_blog_enabled: true, home_blog_count: 3, home_blog_heading: '' };
beforeEach(() => mockApi.mockReset());

it('keeps the text when a save is refused, then saves it and closes', async () => {
  const routes = { 'PUT /api/branding/home-text': new Error('Try later') };
  serveApi(mockApi, routes);
  const setBranding = vi.fn();
  const onClose = vi.fn();
  render(<HomeTextDialog branding={branding} setBranding={setBranding} onClose={onClose} />);
  const heading = await screen.findByLabelText(/^Portal Welcome Heading/);
  expect(hasUnsavedChanges()).toBe(false);
  fireEvent.change(heading, { target: { value: ' Welcome all ' } });
  fireEvent.change(screen.getByLabelText('Entries (1–20)'), { target: { value: '5' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
  expect(heading).toHaveValue(' Welcome all ');
  expect(hasUnsavedChanges()).toBe(true);
  expect(onClose).not.toHaveBeenCalled();

  routes['PUT /api/branding/home-text'] = { ...branding, home_heading: 'Welcome all' };
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(setBranding).toHaveBeenCalledWith(expect.objectContaining({ home_heading: 'Welcome all' }));
  expect(sentBodies(mockApi, 'PUT', '/api/branding/home-text').at(-1)).toEqual({
    home_heading: 'Welcome all', home_blog_enabled: true, home_blog_count: 5, home_blog_style: 'cards', home_blog_position: 'below_services',
  });
  expect(mockApi.mock.calls.at(-1)[1].opened).toEqual({ home_heading: 'Hello', home_intro_body: 'Open daily', home_blog_heading: '' });
});
