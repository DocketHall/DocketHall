import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { serveApi } from '../../../test/api.js';
import ContractorProfileCard from '../ContractorProfileCard.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../TermTip.jsx', () => ({
  default: ({ term }) => <span>{term}</span>,
}));

describe('blocked registration', () => {
  const serve = (routes) => serveApi(mockApi, routes);

  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
    serve({});
  });

  it('tells the contractor why the registration is blocked', async () => {
    serve({ 'GET /api/permits/contractors/mine': { contractor: { id: 7, status: 'active', compliance_issues: ['Insurance expired'] } } });
    render(<ContractorProfileCard />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Insurance expired');
  });
});

describe('sending the certificate of insurance', () => {
  it('comes after the form is submitted, and the page says so', async () => {
    const mine = { id: 7, business_name: 'Oakridge Builders', license_number: 'GC-900', status: 'pending', coi_on_file: false };
    mockApi.mockReset();
    mockApi.mockImplementation(async (url, opts) => ({ contractor: opts?.method === 'POST' ? mine : null }));
    render(<ContractorProfileCard />);
    expect(await screen.findByText(/Submit this form first\. Then you can upload your Certificate of Insurance/)).toBeInTheDocument();
    expect(screen.getByText(/Bond papers cannot be uploaded here/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Upload COI/)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^Business Name/), { target: { value: 'Oakridge Builders' } });
    fireEvent.change(screen.getByLabelText(/^State License/), { target: { value: 'GC-900' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Contractor Registration' }));
    expect(await screen.findByText(/Next, select Upload COI below/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Upload COI/)).toBeInTheDocument();
  });

  it('is not asked for again once it is on file', async () => {
    mockApi.mockReset();
    mockApi.mockResolvedValue({ contractor: { id: 7, status: 'pending', coi_on_file: true, coi_filename: 'coi.pdf' } });
    render(<ContractorProfileCard />);
    expect(await screen.findByText(/pending staff review/)).not.toHaveTextContent('Next, select');
  });
});

describe('registration profile', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads and saves contractor registration self-service profile', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/permits/contractors/mine' && !opts) {
        return {
          contractor: {
            id: 7,
            license_number: 'GC-900',
            business_name: 'Oakridge Builders',
            license_type: 'General Contractor',
            contact_name: 'Sam Builder',
            email: 'sam@oakridge.example',
          },
        };
      }
      if (url === '/api/permits/contractors/mine' && opts?.method === 'PATCH') {
        return { contractor: JSON.parse(opts.body) };
      }
      return {};
    });

    render(<ContractorProfileCard userEmail="sam@oakridge.example" />);

    expect(await screen.findByDisplayValue('Oakridge Builders')).toBeInTheDocument();
    fireEvent.change(screen.getByDisplayValue('Oakridge Builders'), {
      target: { value: 'Oakridge Builders LLC' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save Registration Updates' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits/contractors/mine',
        expect.objectContaining({ method: 'PATCH' }),
      );
    });
  });
});

it('offers the address of the account in place of another one', async () => {
  mockApi.mockReset();
  mockApi.mockResolvedValue({ contractor: { id: 7, business_name: 'Oakridge Builders', license_number: 'GC-900', email: 'office@oakridge.example' } });
  render(<ContractorProfileCard userEmail="sam@oakridge.example" />);
  expect(await screen.findByLabelText('Business Email')).toHaveAttribute('readonly');
  fireEvent.click(await screen.findByRole('button', { name: 'Use sam@oakridge.example' }));
  fireEvent.click(screen.getByRole('button', { name: 'Save Registration Updates' }));
  await waitFor(() => expect(mockApi).toHaveBeenCalledWith(
    '/api/permits/contractors/mine',
    { method: 'PATCH', body: JSON.stringify({ email: 'sam@oakridge.example' }), opened: expect.objectContaining({ email: 'office@oakridge.example' }) },
  ));
});

it('says what a box held when the person began, and that a box with an offered value was empty', async () => {
  const saved = { id: 7, business_name: 'Oakridge Builders', license_number: 'GC-900', address: '1 Elm St', email: '', license_type: '' };
  mockApi.mockReset();
  mockApi.mockResolvedValue({ contractor: saved });
  render(<ContractorProfileCard userEmail="sam@oakridge.example" />);
  fireEvent.change(await screen.findByDisplayValue('1 Elm St'), { target: { value: '2 Oak St' } });
  // The answer to an upload has what the city changed in the meantime.
  mockApi.mockResolvedValue({ contractor: { ...saved, address: '3 Ash St' } });
  fireEvent.change(document.querySelector('input[type=file]'), { target: { files: [new File(['%PDF'], 'coi.pdf', { type: 'application/pdf' })] } });
  await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/permits/contractors/mine/coi', expect.anything()));
  await act(async () => {});
  fireEvent.click(screen.getByRole('button', { name: 'Save Registration Updates' }));
  await waitFor(() => expect(mockApi.mock.calls.filter(([, o]) => o?.method === 'PATCH')).toHaveLength(1));
  expect(mockApi.mock.calls.find(([, o]) => o?.method === 'PATCH')[1].opened).toMatchObject({ address: '1 Elm St', email: '', license_type: '' });
});

it.each(['suspended', 'revoked'])('offers no save or upload for a %s registration, and says why', async (status) => {
  mockApi.mockReset();
  mockApi.mockResolvedValue({ contractor: { id: 7, business_name: 'Oakridge Builders', license_number: 'GC-900', status } });
  render(<ContractorProfileCard />);
  expect(await screen.findByText(new RegExp(`Your registration is ${status}, so it cannot be changed`))).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Save Registration Updates' })).not.toBeInTheDocument();
  expect(screen.queryByText(/Upload/)).not.toBeInTheDocument();
  expect(screen.getByLabelText('Business Name (required)')).toBeDisabled();
});

it('does not send a bond that is not an amount', async () => {
  mockApi.mockReset();
  mockApi.mockResolvedValue({ contractor: { id: 7, business_name: 'Oakridge Builders', license_number: 'GC-900' } });
  render(<ContractorProfileCard />);
  await screen.findByDisplayValue('Oakridge Builders'); // what loaded would otherwise replace what is typed
  fireEvent.change(screen.getByLabelText('Bond Amount'), { target: { value: 'abc' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save Registration Updates' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Enter one amount');
  expect(mockApi).toHaveBeenCalledTimes(1);
});

it('does not offer to register while the registration could not be read', async () => {
  mockApi.mockReset();
  mockApi.mockRejectedValueOnce(new Error('Database is down'));
  render(<ContractorProfileCard />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Database is down');
  expect(screen.queryByRole('button', { name: 'Submit Contractor Registration' })).not.toBeInTheDocument();
  mockApi.mockResolvedValue({ contractor: { id: 7, business_name: 'Oakridge Builders', license_number: 'GC-900' } });
  fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
  expect(await screen.findByDisplayValue('Oakridge Builders')).toBeInTheDocument();
});

it('keeps what was typed when it is refused', async () => {
  mockApi.mockReset();
  mockApi.mockImplementation(async (_, opts) => {
    if (opts) throw new Error('That license belongs to another business');
    return { contractor: { id: 7, business_name: 'Oakridge Builders', license_number: 'GC-900' } };
  });
  render(<ContractorProfileCard />);
  const name = await screen.findByDisplayValue('Oakridge Builders');
  fireEvent.change(name, { target: { value: 'Oakridge LLC' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save Registration Updates' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('That license belongs to another business');
  expect(name).toHaveValue('Oakridge LLC');
});
