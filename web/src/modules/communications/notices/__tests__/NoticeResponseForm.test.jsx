/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../../../test/fetch.js';
import NoticeResponseForm from '../public/NoticeResponseForm.jsx';
import { useNoticeResponse } from '../public/useNoticeResponse.js';
import { refuseWithoutContact } from '../../../../test/contact.js';
import { CONTACT_NEEDED } from '../../../../core/contactLimits.js';

const JOB = { id: 4, category: 'job' };
const SEND = 'POST /api/notices/public/4/respond';

function Page() {
  return <NoticeResponseForm n={JOB} response={useNoticeResponse(null)} />;
}

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

it('marks both fields when the city has no way to reply', async () => {
  serveFetch({ [SEND]: () => reply({ id: 1 }, 201) });
  render(<Page />);
  fireEvent.change(screen.getByLabelText(/^Full Name/), { target: { value: 'Sam Roe' } });
  refuseWithoutContact('applicant_email', 'applicant_phone');
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(CONTACT_NEEDED);
  expect(screen.getByLabelText('Email')).toBeInvalid();
  expect(screen.getByLabelText('Phone')).toBeInvalid();

  fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '555-010-0100' } });
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }));
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Your application was received. Its number is #1' })).toHaveFocus());
  expect(screen.queryByRole('button', { name: 'Submit' })).toBeNull();
});
