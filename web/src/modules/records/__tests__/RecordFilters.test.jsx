import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, it } from 'vitest';
import { stubFetch } from '../../../test/fetch.js';
import RecordsPublicTab from '../RecordsPublicTab.jsx';

it('offers the categories and years the city has published, and asks the server for the chosen ones', async () => {
  const fetched = stubFetch({
    '/api/records/public/filters': { categories: ['Staff Report'], years: ['2011'] },
    '/api/records/public': [],
  });
  render(<RecordsPublicTab />);
  await screen.findByRole('option', { name: 'Staff Report' });
  fireEvent.change(screen.getByLabelText('Filter by Category'), { target: { value: 'Staff Report' } });
  fireEvent.change(screen.getByLabelText('Filter by Year'), { target: { value: '2011' } });
  await waitFor(() => expect(fetched.mock.calls.map(([url]) => String(url)))
    .toContain('/api/records/public?category=Staff+Report&year=2011'));
});
