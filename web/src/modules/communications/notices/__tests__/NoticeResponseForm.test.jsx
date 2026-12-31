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

function Page({ me = null }) {
  const response = useNoticeResponse(me);
  return (
    <>
      <button type="button" onClick={() => response.toggleResponse(JOB.id)}>Apply</button>
      {response.respondId === JOB.id && <NoticeResponseForm n={JOB} response={response} />}
    </>
  );
}
const show = () => {
  const { rerender } = render(<Page />);
  fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
  return rerender;
};

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

it('marks both fields when the city has no way to reply', async () => {
  serveFetch({ [SEND]: () => reply({ id: 1 }, 201) });
  show();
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

it('keeps what was typed while the form is closed, and the name after it was sent', async () => {
  const sent = vi.fn(() => reply({ id: 2 }, 201));
  serveFetch({ [SEND]: (opts) => sent(JSON.parse(opts.body)) });
  const rerender = show();
  fireEvent.change(screen.getByLabelText(/^Full Name/), { target: { value: 'Sam Roe' } });
  fireEvent.change(screen.getByLabelText('Qualifications or cover note'), { target: { value: 'Ten years' } });
  rerender(<Page me={{ first_name: 'Samuel', email: 'sam@example.com' }} />);
  fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
  expect(screen.queryByLabelText(/^Full Name/)).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
  expect(screen.getByLabelText(/^Full Name/)).toHaveValue('Sam Roe');
  expect(screen.getByLabelText('Email')).toHaveValue('sam@example.com');

  fireEvent.click(screen.getByRole('button', { name: 'Submit' }));
  await screen.findByRole('heading', { name: /Its number is #2/ });
  expect(sent).toHaveBeenCalledWith({ applicant_name: 'Sam Roe', applicant_email: 'sam@example.com', applicant_phone: '', organization: '', cover_note: 'Ten years' });
  fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
  fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
  expect(screen.getByLabelText(/^Full Name/)).toHaveValue('Sam Roe');
  expect(screen.getByLabelText('Qualifications or cover note')).toHaveValue('');
});
