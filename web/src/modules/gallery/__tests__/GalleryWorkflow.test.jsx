import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import GalleryManagePage from '../GalleryManagePage.jsx';
import RichTextEditor from '../../../core/RichTextEditor.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => mockToast,
}));

describe('Photo Gallery workflow & Blog photo picker', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
  });

  it('creates an album and lists it', async () => {
    const albums = [];
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/gallery/albums' && !opts) return [...albums];
      if (path === '/api/gallery/albums' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        const created = { id: 1, slug: 'parks', photo_count: 0, ...body };
        albums.push(created);
        return created;
      }
      if (path.startsWith('/api/gallery/photos')) return [];
      return [];
    });

    render(<GalleryManagePage />);
    await waitFor(() => {
      expect(screen.getByText(/Albums \(0\)/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '+ Add Album' }));
    fireEvent.change(screen.getByLabelText(/Album Title \(required\)/i), {
      target: { value: 'Parks & Trails' },
    });
    fireEvent.click(screen.getByRole('button', { name: /\+ Create Album/i }));

    await waitFor(() => {
      expect(screen.getByText('Parks & Trails')).toBeInTheDocument();
    });
  });

  it('inserts a gallery photo into RichTextEditor markdown', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/gallery/photos') {
        return [
          {
            id: 42,
            title: 'City Hall',
            alt_text: 'Front view of City Hall',
            caption: 'Main entrance',
            album_title: 'Buildings',
            image_url: '/api/gallery/public/photos/42/image',
          },
        ];
      }
      if (path === '/api/gallery/albums') return [];
      return [];
    });

    const onChange = vi.fn();
    render(<RichTextEditor id="blog-body" label="Body" value="" onChange={onChange} />);

    fireEvent.click(screen.getByRole('button', { name: 'Photo' }));
    await waitFor(() => {
      expect(screen.getByText('City Hall')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('City Hall'));
    expect(onChange).toHaveBeenCalledWith(
      expect.stringContaining('![Front view of City Hall](/api/gallery/public/photos/42/image)'),
    );
  });
});
