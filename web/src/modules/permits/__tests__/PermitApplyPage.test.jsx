import React from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { PERMIT_PREFILL_STORAGE_KEY } from '../../../core/api.js';
import { ApiError } from '../../../core/http.js';
import { forgetKnownContact } from '../../../core/contactPrefill.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitApplyPage from '../PermitApplyPage.jsx';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { CONTACT_NEEDED } from '../../../core/contactLimits.js';

const mockApi = vi.fn();
/** What is loaded is drawn a tick after it arrives. */
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 10); }); });
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const send = () => fireEvent.click(screen.getByRole('button', { name: 'Submit Permit Application' }));
/** The form, then the page that shows its answers, then send. A submit event skips the browser's own checks. */
const checkAndSend = () => {
  fireEvent.submit(document.querySelector('form'));
  send();
};

describe('choosing and submitting', () => {
  const fail = (status, message) => Object.assign(new Error(message), { status });
  const callsTo = (path, method) => apiCalls(mockApi, method, path);
  const serve = (routes) => serveApi(mockApi, routes);

  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
    serve({});
  });

  const catalog = {
    settings: {},
    types: [{ id: 1, name: 'Building', pricing_mode: 'fixed_instant', base_fee_cents: 15000, state_surcharge_cents: 100 }],
    uses: [{ id: 11, permit_type_id: 1, name: 'Deck', fee_text: '$75.00', charged_cents: 15000, asks_value: false, apply_fee_text: '$150.00 + $1.00 surcharge' }],
  };

  it('continues the same record when a document upload fails', async () => {
    let uploads = 0;
    const onNavigate = vi.fn();
    serve({
      'GET /api/permits/catalog': catalog,
      'GET /api/permits/mine': [],
      'POST /api/permits': { id: 88, permit_number: 'DRAFT-88', status: 'draft' },
      'PATCH /api/permits/88/draft': { id: 88, permit_number: 'DRAFT-88', status: 'draft' },
      'POST /api/permits/88/documents': () => { uploads += 1; if (uploads === 1) throw fail(400, 'Too large'); return {}; },
      'POST /api/permits/88/submit': { id: 88, permit_number: 'PRM-1', status: 'submitted' },
    });
    const { container } = render(<PermitApplyPage onNavigate={onNavigate} />, { at: '/app/permits-apply?type=1&use=11' });
    await screen.findByRole('option', { name: 'Building' });
    fireEvent.change(container.querySelector('input[type=file]'), { target: { files: [new File(['x'], 'plan.pdf')] } });
    checkAndSend();
    expect(await screen.findByRole('alert')).toHaveTextContent('"plan.pdf" could not be uploaded: Too large');
    expect(callsTo('/api/permits/88/submit', 'POST')).toHaveLength(0);

    expect(screen.getByRole('heading', { name: 'Check Your Answers' })).toBeInTheDocument();
    send();
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#my-permits'));
    expect(callsTo('/api/permits', 'POST')).toHaveLength(1);
    expect(callsTo('/api/permits/88/submit', 'POST')).toHaveLength(1);
  });

  it('asks openly for a building only where the city needs one', async () => {
    const shown = async (required_fields) => {
      serve({ 'GET /api/permits/catalog': { ...catalog, types: [{ ...catalog.types[0], required_fields }] } });
      const { unmount } = render(<PermitApplyPage onNavigate={vi.fn()} />, { at: '/app/permits-apply?type=1&use=11' });
      // The link chooses the permit a moment after the list arrives, and the permit says what is needed.
      await waitFor(() => expect(screen.getByLabelText('Permit Type (required)')).toHaveValue('1'));
      const inside = screen.getByLabelText(/^Building Name/).closest('details');
      const project = screen.getByLabelText(/^Project Name/).closest('details');
      expect(project.open).toBe(false);
      fireEvent.change(screen.getByLabelText(/^Project Name/), { target: { value: 'Yard' } });
      expect(project.open).toBe(true);
      unmount();
      await settle(); // the next form asks for the catalog itself
      return inside;
    };
    expect((await shown([])).open).toBe(false);
    expect(await shown(['building_name'])).toBeNull();
  });

  it('waits for the applicant to choose a permit', async () => {
    serve({ 'GET /api/permits/catalog': { ...catalog, uses: [...catalog.uses, { id: 12, permit_type_id: 1, name: 'Shed' }] } });
    render(<PermitApplyPage onNavigate={vi.fn()} />);
    await screen.findByRole('option', { name: 'Building' });
    expect(screen.getByLabelText('Permit Type (required)')).toHaveValue('');
    expect(screen.getByLabelText('Permit Application / Use (required)')).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /Save.*Draft/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose a permit type');
    expect(callsTo('/api/permits', 'POST')).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: /Build or remodel/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Shed' }));
    expect(screen.getByLabelText('Permit Type (required)')).toHaveValue('1');
    expect(screen.getByLabelText('Permit Application / Use (required)')).toHaveValue('12');
  });

  it('refuses a project value in words at its field, before the answers are read back', async () => {
    serve({ 'GET /api/permits/catalog': { ...catalog, types: [{ id: 1, name: 'Building', pricing_mode: 'valuation' }] } });
    render(<PermitApplyPage onNavigate={vi.fn()} />, { at: '/app/permits-apply?type=1&use=11' });
    await screen.findByRole('option', { name: 'Building' });
    const value = screen.getByRole('textbox', { name: /Estimated/ });
    expect(value).toBeRequired();
    fireEvent.change(value, { target: { value: 'about 8 thousand' } });
    expect(screen.queryByText(/Enter one amount/)).toBeNull();
    fireEvent.blur(value);
    expect(screen.getByRole('alert')).toHaveTextContent('Enter one amount, such as $15,000, or leave it empty');
    expect(value).toHaveAttribute('aria-invalid', 'true');
    fireEvent.submit(document.querySelector('form'));
    expect(screen.queryByRole('heading', { name: 'Check Your Answers' })).toBeNull();
    fireEvent.change(value, { target: { value: '8000.5' } });
    expect(value).not.toHaveAttribute('aria-invalid');
    fireEvent.submit(document.querySelector('form'));
    expect(screen.getByRole('heading', { name: 'Check Your Answers' })).toBeInTheDocument();
    expect(screen.getByText('$8,000.50')).toBeInTheDocument();
  });

  it('does not call the documents step done while a required document is missing', async () => {
    serve({ 'GET /api/permits/catalog': { ...catalog, uses: [{ ...catalog.uses[0], requires_plans: true }] } });
    const { container } = render(<PermitApplyPage onNavigate={vi.fn()} />, { at: '/app/permits-apply?type=1&use=11' });
    await screen.findByRole('option', { name: 'Building' });
    fireEvent.click(container.querySelector('input[name=accepted_terms]'));
    const step = () => within(screen.getByRole('list', { name: 'Application progress' })).getByText(/Documents & Certification/);
    expect(step()).toHaveTextContent('Documents missing');
    expect(step()).not.toHaveTextContent('Done');
    fireEvent.change(container.querySelector('input[type=file]'), { target: { files: [new File(['x'], 'plan.pdf')] } });
    expect(step()).not.toHaveTextContent('Documents missing');
  });

  it('shows what the project value costs, as the server works it out', async () => {
    serve({
      'GET /api/permits/catalog': {
        ...catalog, types: [{ id: 1, name: 'Building', pricing_mode: 'valuation' }],
        uses: [{ ...catalog.uses[0], charged_cents: null, asks_value: true, apply_fee_text: 'Worked out from your project value' }],
      },
      'GET /api/permits/uses/11/price?estimated_value=%241%2C500': { fee_text: '$54.00' },
    });
    render(<PermitApplyPage onNavigate={vi.fn()} />, { at: '/app/permits-apply?type=1&use=11' });
    await screen.findByRole('option', { name: 'Building' });
    const summary = within(screen.getByRole('complementary', { name: 'Application Summary' }));
    expect(summary.getByText('Worked out from your project value')).toBeInTheDocument();
    const value = screen.getByRole('textbox', { name: /Estimated/ });
    fireEvent.change(value, { target: { value: '$1' } }); // replaced before anybody asks for its price
    fireEvent.change(value, { target: { value: '$1,500' } });
    expect(await summary.findByText('$54.00')).toBeInTheDocument();
    expect(callsTo('/api/permits/uses/11/price?estimated_value=%241', 'GET')).toHaveLength(0);
    fireEvent.change(value, { target: { value: 'a lot' } });
    expect(summary.getByText('Worked out from your project value')).toBeInTheDocument();
  });

  it('shows the fee that will be charged', async () => {
    serve({ 'GET /api/permits/catalog': catalog });
    render(<PermitApplyPage onNavigate={vi.fn()} />, { at: '/app/permits-apply?type=1' });
    expect(await screen.findByText('$150.00 + $1.00 surcharge')).toBeInTheDocument();
    expect(screen.queryByText(/\$75\.00/)).toBeNull();
  });
});

describe('applying as a resident', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads catalog, fills permit application, and submits POST /api/permits', async () => {
    const onNavigate = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits/catalog') {
        return {
          types: [{ id: 1, name: 'Building Permit', kind: 'construction' }],
          uses: [{ id: 11, permit_type_id: 1, name: 'Garage Addition', fee_amount: '$125.00' }],
          settings: {},
        };
      }
      if (path === '/api/permits' && opts?.method === 'POST') {
        return { id: 88, permit_number: 'PRM-2026-0088', status: 'submitted' };
      }
      if (path === '/api/permits/mine') return [];
      return {};
    });

    render(<PermitApplyPage onNavigate={onNavigate} />, { at: '/app/permits-apply?type=1&use=11' });

    await waitFor(() => {
      expect(screen.getByText(/I certify that the information and documents provided/i)).toBeInTheDocument();
    });

    const textboxes = screen.getAllByRole('textbox');
    fireEvent.change(textboxes[0], { target: { value: 'Jane Resident' } });

    const checkbox = screen.getByRole('checkbox');
    if (!checkbox.checked) fireEvent.click(checkbox);

    checkAndSend();

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });

  it('allows selecting a registered contractor and submitting contractor_id', async () => {
    const onNavigate = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits/catalog') {
        return {
          types: [{ id: 1, name: 'Building Permit', kind: 'construction' }],
          uses: [{ id: 11, permit_type_id: 1, name: 'Deck', fee_amount: '$75.00' }],
          settings: {},
        };
      }
      if (path === '/api/permits/contractors/registered') {
        return [
          { id: 7, license_number: 'MN-GC-999', business_name: 'Northwood Builders', coi_on_file: true, compliant: true },
        ];
      }
      if (path === '/api/permits/contractors/check?contractor_id=7') {
        return { matched: true, compliant: true, issues: [], contractor: { id: 7, business_name: 'Northwood Builders', coi_on_file: true } };
      }
      if (path === '/api/permits' && opts?.method === 'POST') {
        return { id: 89, permit_number: 'PRM-2026-0089', status: 'submitted' };
      }
      return [];
    });

    render(<PermitApplyPage onNavigate={onNavigate} />, { at: '/app/permits-apply?type=1&use=11' });

    const select = await screen.findByLabelText(/Select Registered Contractor/i);
    fireEvent.change(select, { target: { value: '7' } });

    await waitFor(() => {
      expect(screen.getAllByText(/Northwood Builders/).length).toBeGreaterThan(0);
      expect(screen.getByText('MN-GC-999')).toBeInTheDocument();
    });

    const checkbox = screen.getByRole('checkbox');
    if (!checkbox.checked) fireEvent.click(checkbox);
    checkAndSend();

    await waitFor(() => {
      const postCall = mockApi.mock.calls.find(([p, o]) => p === '/api/permits' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      const payload = JSON.parse(postCall[1].body);
      expect(payload.contractor_id).toBe(7);
      expect(payload.contractor_name).toBe('Northwood Builders');
      expect(payload.contractor_license).toBe('MN-GC-999');
    });
  });

  it('pre-fills applicant email, name, and phone from known user and prior permit data', async () => {
    sessionStorage.clear();
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/permits/catalog') {
        return {
          settings: {},
          types: [{ id: 1, name: 'Building', is_active: true }],
          uses: [{ id: 11, permit_type_id: 1, name: 'Deck', fee_amount: '$75.00', is_active: true }],
        };
      }
      if (path === '/api/permits/mine') {
        return [{ applicant_name: 'Pat Resident', applicant_email: 'pat.resident@example.com', applicant_phone: '651-555-0199' }];
      }
      return [];
    });

    render(
      <PermitApplyPage
       
       
        me={{ id: 15, username: 'president_test', email: 'pat.resident@example.com', role: 'applicant' }}
      />, { at: '/app/permits-apply?type=1&use=11' });

    await waitFor(() => {
      expect(screen.getByLabelText(/Email/i)).toHaveValue('pat.resident@example.com');
      expect(screen.getByLabelText(/Applicant Full Name/i)).toHaveValue('Pat Resident');
      expect(screen.getByLabelText(/Phone/i)).toHaveValue('651-555-0199');
    });
  });

  it('warns about a missing document and keeps staff details out of a counter application', async () => {
    sessionStorage.clear();
    const onNavigate = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits/catalog') {
        return { settings: {}, types: [{ id: 1, name: 'Building' }], uses: [{ id: 11, permit_type_id: 1, name: 'Deck', requires_plans: true }] };
      }
      if (path === '/api/permits' && opts?.method === 'POST') return { id: 90, permit_number: 'PRM-2026-0090', status: 'submitted' };
      return [];
    });
    render(
      <>
        <ConfirmDialogHost />
        <PermitApplyPage onNavigate={onNavigate} me={{ id: 2, email: 'clerk@example.com', permissions: ['permits.manage'] }} />
      </>, { at: '/app/permits-apply?type=1&use=11' });
    await screen.findByText('Entering an application for someone else.');
    expect(screen.getByLabelText(/Email/i)).toHaveValue('');
    expect(mockApi).not.toHaveBeenCalledWith('/api/permits/mine');

    await waitFor(() => expect(screen.getByLabelText(/Permit Application \/ Use/)).toHaveValue('11'));
    checkAndSend();
    expect(await screen.findByText(/This application is missing: Design Plans/)).toBeInTheDocument();
    expect(mockApi).not.toHaveBeenCalledWith('/api/permits', expect.anything());
    fireEvent.click(screen.getByRole('button', { name: 'Submit Without Documents' }));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#permits-review/90'));
  });
});

describe('filling in an application', () => {
  const PERMITS = '/api/permits';
  const building = { id: 1, name: 'Building', custom_fields: [{ key: 'depth', section: '', label: 'Depth', type: 'text', required: false, help_text: '' }] };
  const annual = { id: 2, name: 'Rack Space', kind: 'annual_license' };
  const catalog = {
    settings: { required_documents_note: 'Bring a site plan.' },
    types: [building, annual, { id: 3, name: 'Reserved Rack', comes_with_purchase: true }],
    uses: [
      { id: 11, permit_type_id: 1, name: 'Deck', requires_plans: true },
      { id: 12, permit_type_id: 1, name: 'Shed', requires_survey: true },
      { id: 21, permit_type_id: 2, name: 'Canoe rack' },
      { id: 31, permit_type_id: 3, name: 'Dock spot' },
    ],
  };
  const onNavigate = vi.fn();
  const show = async (routes = {}, { at = '/app/permits-apply?type=1&use=11', ...props } = {}) => {
    serveApi(mockApi, {
      'GET /api/permits/catalog': catalog, 'GET /api/permits/mine': [], [`POST ${PERMITS}`]: { id: 88, permit_number: 'PRM-88', status: 'submitted' }, ...routes,
    });
    render(<ToastProvider><PermitApplyPage onNavigate={onNavigate} {...props} /></ToastProvider>, { at });
    await settle();
  };
  const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
  const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
  const sent = () => sentBodies(mockApi, 'POST', PERMITS);
  const submitWithoutDocuments = async () => fireEvent.click(await screen.findByRole('button', { name: 'Submit Without Documents' }));

  beforeEach(() => {
    mockApi.mockReset();
    onNavigate.mockReset();
    forgetKnownContact();
    localStorage.clear();
    sessionStorage.clear();
  });

  it('sends every field', async () => {
    await show({ 'GET /api/permits/link-candidates': [{ id: 41, permit_number: 'PRM-41', permit_type_name: 'Variance', status: 'approved' }] });
    expect(screen.getByText('Bring a site plan.')).toBeInTheDocument();
    const values = [
      [/^Applicant Full Name/, 'applicant_name', 'Pat'], [/^Email/, 'applicant_email', 'pat@example.com'], [/^Phone/, 'applicant_phone', '555-0100'],
      [/^Land Address/, 'property_address', '5 Elm St'], [/^Building Name/, 'building_name', 'Barn'], [/^Suite/, 'suite_name', 'B'],
      [/^Parcel Number/, 'parcel_id', '01-2'], [/^Owner Name/, 'owner_name', 'Sam'], [/^Estimated Project Value/, 'estimated_value', '$900'],
      [/^Contractor Name/, 'contractor_name', 'Elm Co'], [/^Contractor State License/, 'contractor_license', 'GC-9'],
      [/^Project Name/, 'project_name', 'Yard'], [/^Project Description/, 'project_description', 'New deck'],
    ];
    for (const [label, , value] of values) type(label, value);
    type(/^Prerequisite/, '41');
    type(/^Depth/, '4 ft');
    fireEvent.click(screen.getByRole('checkbox', { name: /^I certify/ }));
    click('Check Your Answers');
    send();
    await submitWithoutDocuments();
    await message('Permit PRM-88 submitted');
    expect(sent()).toEqual([{
      permit_type_id: 1, permit_use_id: 11, ...Object.fromEntries(values.map(([, key, value]) => [key, value])), contractor_id: null, performed_by: 'contractor',
      custom_data: { depth: '4 ft' }, accepted_terms: true, prerequisite_permit_id: 41, save_as_draft: false,
    }]);
    expect(onNavigate).toHaveBeenCalledWith('#my-permits');
  });

  it('asks the questions of the chosen item after those of its category', async () => {
    const height = { key: 'height', section: '', label: 'Height', type: 'text', required: false, help_text: '' };
    const uses = catalog.uses.map((use) => (use.id === 11 ? { ...use, custom_fields: [height] } : use));
    await show({ 'GET /api/permits/catalog': { ...catalog, uses } });
    type(/^Depth/, '4 ft');
    type(/^Height/, '6 ft');
    type(/^Applicant Full Name/, 'Pat');
    type(/^Land Address/, '5 Elm St');
    fireEvent.click(screen.getByRole('checkbox', { name: /^I certify/ }));
    click('Check Your Answers');
    const project = within(screen.getByRole('region', { name: 'Project' }));
    expect(project.getAllByRole('definition').map((d) => d.textContent).slice(-2)).toEqual(['4 ft', '6 ft']);
    send();
    await submitWithoutDocuments();
    await message('Permit PRM-88 submitted');
    expect(sent()[0].custom_data).toEqual({ depth: '4 ft', height: '6 ft' });
  });

  it('does not ask the questions of another item', async () => {
    const uses = catalog.uses.map((use) => (use.id === 12 ? { ...use, custom_fields: [{ key: 'height', label: 'Height', type: 'text' }] } : use));
    await show({ 'GET /api/permits/catalog': { ...catalog, uses } });
    expect(screen.getByLabelText(/^Depth/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Height/)).toBeNull();
  });

  describe('what the account of the applicant knows', () => {
    const question = (key, type, label) => ({ key, section: '', label, type, required: false, help_text: '' });
    const asking = { ...catalog, types: [{ ...building, custom_fields: [question('mail', 'address', 'Mailing address'), question('cell', 'phone', 'Cell'), question('signed', 'name', 'Signature')] }, annual] };
    const home = { id: 1, label: 'Home', line1: '5 Elm St', line2: '', city: 'Oakridge', state: 'MN', zip_code: '55000', connection: 'owner', is_mailing: true };
    const cabin = { ...home, id: 2, label: 'Cabin', line1: '9 Lake Rd', connection: 'renter', is_mailing: false };
    const HOME = '5 Elm St, Oakridge, MN 55000';
    const me = { id: 15, email: 'pat@example.com', first_name: 'Pat', last_name: 'Resident', phone: '651-555-0199', addresses: [home, cabin], permissions: ['permits.submit'] };
    const open = (props = {}, routes = {}) => show({ 'GET /api/permits/catalog': asking, ...routes }, { me, ...props });

    it('answers the questions about the applicant, but never signs for them', async () => {
      await open();
      expect(screen.getByLabelText(/^Mailing address/)).toHaveValue(HOME);
      expect(screen.getByLabelText(/^Cell/)).toHaveValue('651-555-0199');
      expect(screen.getByLabelText(/^Signature/)).toHaveValue('');
      click('Save Draft');
      await message('saved');
      expect(sent()[0].custom_data).toEqual({ mail: HOME, cell: '651-555-0199' });
    });

    it('keeps an answer that was changed or emptied', async () => {
      await open();
      type(/^Mailing address/, 'PO Box 7');
      type(/^Cell/, '');
      click('Save Draft');
      await message('saved');
      expect(sent()[0].custom_data).toEqual({ mail: 'PO Box 7', cell: '' });
    });

    it('fills in nothing when staff apply for somebody else', async () => {
      await open({ me: { ...me, permissions: ['permits.manage', 'permits.submit'] } });
      expect(screen.getByLabelText(/^Mailing address/)).toHaveValue('');
      expect(screen.getByLabelText(/^Owner Name/)).toHaveValue('');
    });

    it('adds nothing to an application that the city sent back', async () => {
      sessionStorage.setItem('dockethall_permit_draft_id', '88');
      await open({ at: '/app/permits-apply' }, { [`GET ${PERMITS}/88`]: { id: 88, permit_number: 'PRM-88', status: 'needs_info', permit_type_id: 1, permit_use_id: 11, custom_data: {} } });
      await screen.findByRole('heading', { name: /Correct Application/ });
      expect(screen.getByLabelText(/^Mailing address/)).toHaveValue('');
    });

    it('names the applicant as the owner only at an address that they own', async () => {
      await open();
      const owner = screen.getByLabelText(/^Owner Name/);
      const choose = (id) => type(/^Which address is this about/, id);
      expect(owner).toHaveValue('');
      choose('1');
      await waitFor(() => expect(owner).toHaveValue('Pat Resident'));
      choose('2');
      await waitFor(() => expect(owner).toHaveValue(''));
      choose('1');
      await waitFor(() => expect(owner).toHaveValue('Pat Resident'));
      type(/^Owner Name/, 'Resident Trust');
      choose('2');
      await settle();
      expect(owner).toHaveValue('Resident Trust');
    });
  });

  it('keeps what was typed when it is refused', async () => {
    await show({ [`POST ${PERMITS}`]: new Error('You must accept the terms') });
    type(/^Applicant Full Name/, 'Pat');
    type(/^Land Address/, '5 Elm St');
    checkAndSend();
    await submitWithoutDocuments();
    expect(await screen.findByRole('alert')).toHaveTextContent('You must accept the terms');
    expect(screen.getByRole('button', { name: 'Submit Permit Application' })).not.toHaveAttribute('aria-disabled');
    click('Change Property');
    expect(screen.getByLabelText(/^Land Address/)).toHaveValue('5 Elm St');
    expect(onNavigate).not.toHaveBeenCalled();
  });

  describe('checking the answers', () => {
    const answers = (section) => within(screen.getByRole('region', { name: section })).getAllByRole('definition').map((d) => d.textContent);
    const start = async (routes, props) => {
      await show(routes, props);
      type(/^Applicant Full Name/, 'Pat');
      type(/^Land Address/, '5 Elm St');
      type(/^Depth/, '4 ft');
      // The last file input takes files of the chosen category; the ones before it belong to checklist rows.
      fireEvent.change([...document.querySelectorAll('input[type=file]')].at(-1), { target: { files: [new File(['x'], 'coi.pdf')] } });
      fireEvent.click(screen.getByRole('checkbox', { name: /^I certify/ }));
      click('Check Your Answers');
    };

    it('shows every answer and file on a page of its own before anything is sent', async () => {
      await start();
      expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Check Your Answers');
      await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveFocus());
      expect(screen.getByText('4. Check & Submit').closest('li')).toHaveAttribute('aria-current', 'step');
      expect(screen.getAllByText('Done')).toHaveLength(2);
      expect(screen.getByText('Documents missing')).toBeInTheDocument();
      expect(answers('Permit')).toEqual(['Building', 'Deck']);
      expect(answers('Applicant')).toEqual(['Pat', 'Not provided', 'Not provided']);
      expect(answers('Property')).toEqual(['5 Elm St', 'Not provided', 'Not provided', 'Not provided']);
      expect(answers('Owner and Contractor')).toEqual(['Not provided', 'Performed by Contractor', 'Not provided', 'Not provided']);
      expect(answers('Project')).toEqual(['Not provided', 'Not provided', 'Not provided', 'Not provided', '4 ft']);
      expect(answers('Supporting Documents')).toEqual(['coi.pdf']);
      expect(answers('Certification')).toEqual(['Yes']);
      expect(screen.queryByRole('textbox')).toBeNull();
      expect(sent()).toHaveLength(0);
    });

    it('returns to a section with every answer kept', async () => {
      await start();
      click('Change Property');
      expect(document.activeElement).toHaveTextContent('Property');
      expect(screen.queryByRole('heading', { name: 'Check Your Answers' })).toBeNull();
      expect(screen.getByLabelText(/^Applicant Full Name/)).toHaveValue('Pat');
      expect(screen.getByLabelText(/^Depth/)).toHaveValue('4 ft');
      expect(screen.getByRole('button', { name: 'Remove coi.pdf' })).toBeInTheDocument();
      type(/^Land Address/, '7 Elm St');
      click('Check Your Answers');
      expect(answers('Property')[0]).toBe('7 Elm St');
    });

    it('returns to the field the city refused', async () => {
      const detail = [{ loc: ['body', 'estimated_value'], msg: 'Value error, Enter one amount, such as $15,000, or leave it empty', type: 'value_error' }];
      await start({ [`POST ${PERMITS}`]: () => { throw new ApiError('Enter one amount', 422, detail); } });
      send();
      await submitWithoutDocuments();
      expect(await screen.findByRole('alert')).toHaveTextContent('Enter one amount');
      await waitFor(() => expect(screen.getByLabelText(/^Estimated Project Value/)).toHaveFocus());
      expect(screen.getByLabelText(/^Estimated Project Value/)).toBeInvalid();
      expect(screen.queryByRole('heading', { name: 'Check Your Answers' })).toBeNull();
    });

    it('needs an email or a phone from an account without an email', async () => {
      const detail = [{ loc: ['body', 'applicant_email'], msg: CONTACT_NEEDED }, { loc: ['body', 'applicant_phone'], msg: '' }];
      await start({ [`POST ${PERMITS}`]: () => { throw new ApiError(CONTACT_NEEDED, 400, detail); } }, { me: { id: 5, username: 'pat', email: '' } });
      send();
      await submitWithoutDocuments();
      expect(await screen.findByRole('alert')).toHaveTextContent(CONTACT_NEEDED);
      expect(screen.getByLabelText(/^Email/)).toBeInvalid();
      expect(screen.getByLabelText(/^Phone/)).toBeInvalid();
      type(/^Phone/, '555-0100');
      click('Check Your Answers');
      expect(answers('Applicant')).toEqual(['Pat', 'Not provided', '555-0100']);
    });
  });

  it('says in words which steps are done and which is next', async () => {
    await show();
    const steps = within(screen.getByRole('list', { name: 'Application progress' })).getAllByRole('listitem');
    expect(steps.map((li) => li.textContent)).toEqual([
      '1. Permit TypeDone', '2. Property & DetailsCurrent step', '3. Documents & Certification', '4. Check & Submit']);
    expect(steps.map((li) => li.getAttribute('aria-current'))).toEqual([null, 'step', null, null]);
  });

  it('says why the permit types could not be loaded', async () => {
    await show({ 'GET /api/permits/catalog': new Error('Service temporarily unavailable') });
    expect(await screen.findByText('Permit types could not be loaded: Service temporarily unavailable')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Try Again' })).toBeInTheDocument();
  });

  it('keeps staff who came from the queue in the staff menu', async () => {
    const staff = { me: { permissions: ['permits.manage', 'permits.submit'] }, fromQueue: true };
    await show({ [`POST ${PERMITS}`]: { id: 88, permit_number: 'DRAFT-88', status: 'draft' } }, staff);
    click('Save Draft');
    await message('Draft DRAFT-88 saved. To finish it, open My Permits');
    expect(onNavigate.mock.calls).toEqual([['#permits-review']]);
  });

  it('offers no draft to staff who could not open it again', async () => {
    await show({}, { me: { permissions: ['permits.manage'] }, fromQueue: true });
    expect(screen.getByRole('button', { name: 'Check Your Answers' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save Draft' })).toBeNull();
  });

  it('saves an unfinished application as a draft', async () => {
    await show({ [`POST ${PERMITS}`]: { id: 88, permit_number: 'DRAFT-88', status: 'draft' } });
    click('Save Draft');
    await message('Draft DRAFT-88 saved');
    expect(sent()).toEqual([expect.objectContaining({ save_as_draft: true, accepted_terms: false })]);
    expect(apiCalls(mockApi, 'POST', `${PERMITS}/88/submit`)).toHaveLength(0);
  });

  it('continues a saved draft and submits it', async () => {
    sessionStorage.setItem('dockethall_permit_draft_id', '88');
    await show({
      [`GET ${PERMITS}/88`]: {
        id: 88, permit_number: 'DRAFT-88', status: 'draft', permit_type_id: 1, permit_use_id: 12, applicant_name: 'Pat', property_address: '5 Elm St', owner_name: 'Pat', project_description: 'New shed', custom_data: { depth: '4 ft' }, accepted_terms: true,
      },
      [`PATCH ${PERMITS}/88/draft`]: { id: 88, permit_number: 'DRAFT-88', status: 'draft' },
      [`POST ${PERMITS}/88/submit`]: { id: 88, permit_number: 'PRM-88', status: 'submitted' },
    }, { at: '/app/permits-apply' });
    expect(await screen.findByRole('heading', { name: 'Resume Draft DRAFT-88' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Owner / Self-Performed' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByLabelText(/^Project Description/)).toHaveValue('New shed');
    type(/^Project Description/, 'Bigger shed');
    click('Check Your Answers');
    send();
    await submitWithoutDocuments();
    await message('Permit PRM-88 submitted');
    expect(sentBodies(mockApi, 'PATCH', `${PERMITS}/88/draft`)).toEqual([expect.objectContaining({
      permit_type_id: 1, permit_use_id: 12, applicant_name: 'Pat', property_address: '5 Elm St', project_description: 'Bigger shed', custom_data: {}, accepted_terms: true,
    })]);
    expect(apiCalls(mockApi, 'POST', `${PERMITS}/88/submit`)).toHaveLength(1);
    expect(sent()).toHaveLength(0);
  });

  describe('the prerequisite of a saved draft', () => {
    const linked = { link_id: 5, permit_id: 41, permit_number: 'PRM-41', permit_type_name: 'Variance', status: 'approved', direction: 'prerequisite' };
    const draft = { id: 88, permit_number: 'DRAFT-88', status: 'draft', permit_type_id: 1, permit_use_id: 12, linked_permits: [linked] };
    const candidates = [{ id: 88, permit_number: 'DRAFT-88', permit_type_name: 'Building', status: 'draft' }, { id: 42, permit_number: 'PRM-42', permit_type_name: 'Fence', status: 'issued' }];
    const resume = async (over = {}) => {
      sessionStorage.setItem('dockethall_permit_draft_id', '88');
      await show({
        [`GET ${PERMITS}/88`]: { ...draft, ...over }, 'GET /api/permits/link-candidates': candidates, [`PATCH ${PERMITS}/88/draft`]: draft,
      }, { at: '/app/permits-apply' });
      await screen.findByRole('heading', { name: /Draft DRAFT-88|Correct Application/ });
    };
    const patched = () => sentBodies(mockApi, 'PATCH', `${PERMITS}/88/draft`);

    it('sends only the changed answers, and takes in what somebody else answered', async () => {
      await resume({ custom_data: { depth: '4 ft' } });
      const depth = await screen.findByLabelText(/^Depth/);
      serveApi(mockApi, { [`PATCH ${PERMITS}/88/draft`]: { ...draft, custom_data: { depth: '6 ft', roof: 'Metal' } } });
      fireEvent.change(depth, { target: { value: '6 ft' } });
      click('Save Draft');
      await waitFor(() => expect(patched()).toHaveLength(1));
      fireEvent.change(depth, { target: { value: '7 ft' } }); // typed while the first save runs
      await settle();
      expect(depth).toHaveValue('7 ft');
      click('Save Draft');
      await waitFor(() => expect(patched()).toHaveLength(2));
      expect(patched().map((b) => b.custom_data)).toEqual([{ depth: '6 ft' }, { depth: '7 ft' }]);
      expect(apiCalls(mockApi, 'PATCH', `${PERMITS}/88/draft`).map(([, o]) => o.opened['custom_data.depth'])).toEqual(['4 ft', '6 ft']);
    });

    it('is shown, and the draft itself is not offered', async () => {
      await resume();
      const list = screen.getByLabelText(/^Prerequisite/);
      expect(list).toHaveValue('41');
      expect(within(list).getAllByRole('option').map((o) => o.value)).toEqual(['', '41', '42']);
    });

    it.each([['42', 42], ['', null]])('is saved when changed to "%s"', async (choice, sentId) => {
      await resume();
      type(/^Prerequisite/, choice);
      click('Save Draft');
      await waitFor(() => expect(patched()).toEqual([expect.objectContaining({ prerequisite_permit_id: sentId })]));
    });

    it('is left alone when it was not changed', async () => {
      await resume();
      click('Save Draft');
      await waitFor(() => expect(patched()).toHaveLength(1));
      expect(patched()[0]).not.toHaveProperty('prerequisite_permit_id');
    });

    it('shows what the city asked for and counts the file already attached', async () => {
      await resume({ status: 'needs_info', review_notes: 'Add a site plan', documents: [{ filename: 'old.pdf', doc_category: 'Other' }] });
      expect(screen.getByRole('region', { name: 'What the city asked for' })).toHaveTextContent('Add a site plan');
      expect(screen.getByText('1 file attached')).toBeInTheDocument();
    });

    it('says where to look when the city left no note', async () => {
      await resume({ status: 'needs_info' });
      expect(screen.getByRole('region', { name: 'What the city asked for' })).toHaveTextContent('See the messages on this permit');
      expect(screen.getByText('0 files attached')).toBeInTheDocument();
    });

    it('cannot be changed once the city has the application', async () => {
      await resume({ status: 'needs_info' });
      expect(screen.queryByLabelText(/^Prerequisite/)).toBeNull();
    });
  });

  it('starts a follow-up from the earlier permit', async () => {
    sessionStorage.setItem(PERMIT_PREFILL_STORAGE_KEY, JSON.stringify({ project_name: 'Yard', property_address: '5 Elm St', parcel_id: '01-2', owner_name: 'Sam', applicant_name: 'Pat', prerequisite_permit_id: 41 }));
    await show({ 'GET /api/permits/link-candidates': [{ id: 41, permit_number: 'PRM-41', permit_type_name: 'Variance', status: 'approved' }] });
    expect(screen.getByLabelText(/^Prerequisite/)).toHaveValue('41');
    click('Save Draft');
    await waitFor(() => expect(sent()).toEqual([expect.objectContaining({
      project_name: 'Yard', property_address: '5 Elm St', parcel_id: '01-2', owner_name: 'Sam', applicant_name: 'Pat', prerequisite_permit_id: 41,
    })]));
    await message('saved');
    expect(sessionStorage.getItem(PERMIT_PREFILL_STORAGE_KEY)).toBeNull();
  });

  describe('finding the right permit', () => {
    it('chooses the best match for a description', async () => {
      await show({}, { at: '/app/permits-apply' });
      type(/^Not sure\? Describe your project/, 'Put up a shed');
      click('Find Right Permit');
      expect(screen.getByRole('status')).toHaveTextContent('Matched permit: Shed');
      expect(screen.getByLabelText(/^Permit Type/)).toHaveValue('1');
      expect(screen.getByLabelText(/^Permit Application \/ Use/)).toHaveValue('12');
      expect(screen.getByLabelText(/^Project Description/)).toHaveValue('Put up a shed');
    });

    it('says when nothing matches', async () => {
      await show({}, { at: '/app/permits-apply' });
      type(/^Not sure\? Describe your project/, 'zzz');
      click('Find Right Permit');
      expect(screen.getByRole('status')).toHaveTextContent('No exact match found');
      expect(screen.getByLabelText(/^Permit Type/)).toHaveValue('');
    });

    it('replaces the last search\'s words in the description, but not the applicant\'s own', async () => {
      await show({}, { at: '/app/permits-apply' });
      const search = (words) => { type(/^Not sure\? Describe your project/, words); click('Find Right Permit'); };
      const description = () => screen.getByLabelText(/^Project Description/);
      search('Put up a shed');
      search('Build a deck');
      expect(description()).toHaveValue('Build a deck');
      search('zzz');
      expect(description()).toHaveValue('zzz');
      type(/^Project Description/, 'My own words');
      search('Put up a shed');
      expect(description()).toHaveValue('My own words');
    });
  });

  it('follows the chosen type: only its uses, its documents and its fields', async () => {
    await show();
    const summary = within(screen.getByRole('complementary', { name: 'Application Summary' }));
    expect(summary.getByRole('listitem')).toHaveTextContent('Design Plans');
    type(/^Permit Type/, '2');
    const use = screen.getByLabelText(/^Permit Application \/ Use/);
    expect(within(use).getAllByRole('option').map((o) => o.textContent)).toEqual(['Choose what the permit is for…', 'Canoe rack']);
    expect(use).toHaveValue('21');
    expect(screen.queryByLabelText(/^Parcel Number/)).toBeNull();
    expect(screen.queryByLabelText(/^Depth/)).toBeNull();
    expect(summary.queryByRole('listitem')).toBeNull();
  });

  it('sends applicants to the reservation pages for permits that come with a reservation', async () => {
    await show({}, { at: '/app/permits-apply?type=3&use=31' });
    expect(screen.getByRole('link', { name: 'Make a reservation' })).toHaveAttribute('href', '/reserve');
    for (const name of ['Check Your Answers', 'Save Draft']) expect(screen.getByRole('button', { name })).toHaveAttribute('aria-disabled', 'true');
    click('Save Draft');
    await settle();
    expect(sent()).toHaveLength(0);
  });

  it('uploads the chosen files under their category before submitting', async () => {
    const order = [];
    await show({
      [`POST ${PERMITS}`]: { id: 88, permit_number: 'DRAFT-88', status: 'draft' },
      [`POST ${PERMITS}/88/documents`]: (o) => { order.push(Object.fromEntries(o.body)); return {}; },
      [`POST ${PERMITS}/88/submit`]: () => { order.push('submit'); return { id: 88, permit_number: 'PRM-88' }; },
    });
    const [plan, survey, wrong] = ['plan.pdf', 'survey.pdf', 'wrong.pdf'].map((name) => new File(['x'], name));
    type('Document category', 'Design Plans');
    fireEvent.change(document.querySelector('input[type=file]'), { target: { files: [plan, wrong] } });
    type('Document category', 'Land Survey / Photos');
    fireEvent.drop(screen.getByText(/^Drag & drop supporting documents/), { dataTransfer: { files: [survey] } });
    click('Remove wrong.pdf');
    expect(screen.getByText('2 files attached')).toBeInTheDocument();
    type(/^Applicant Full Name/, 'Pat');
    type(/^Land Address/, '5 Elm St');
    checkAndSend();
    await message('Permit PRM-88 submitted');
    expect(sent()[0]).toMatchObject({ save_as_draft: true });
    expect(order).toEqual([{ file: plan, doc_category: 'Design Plans' }, { file: survey, doc_category: 'Land Survey / Photos' }, 'submit']);
  });

  it('mentions a survey City Hall already has', async () => {
    await show({ 'GET /api/permits/surveys/lookup?address=5+Elm+St': { count: 1, latest: { year: 2019, survey_type: 'boundary' } } });
    type(/^Land Address/, '5 Elm St');
    expect(await screen.findByText(/City Hall has a 2019 boundary survey on file/)).toBeInTheDocument();
    type(/^Land Address/, '');
    await waitFor(() => expect(screen.queryByText(/City Hall has a 2019/)).toBeNull());
  });

  describe('who does the work', () => {
    const registered = { 'GET /api/permits/contractors/registered': [{ id: 7, license_number: 'GC-7', business_name: 'North Builders' }] };

    it('drops the contractor when the owner does it', async () => {
      await show();
      type(/^Applicant Full Name/, 'Pat');
      type(/^Contractor Name/, 'Elm Co');
      click('Owner / Self-Performed');
      expect(screen.queryByLabelText(/^Contractor Name/)).toBeNull();
      expect(screen.getByLabelText(/^Owner Name/)).toHaveValue('Pat');
      click('Save Draft');
      await waitFor(() => expect(sent()).toEqual([expect.objectContaining({ owner_name: 'Pat', contractor_id: null, contractor_name: '', contractor_license: '' })]));
      await message('saved');
    });

    const insuredDeck = (kind = 'construction') => ({
      'GET /api/permits/catalog': { ...catalog, types: [{ ...catalog.types[0], kind }], uses: [{ ...catalog.uses[0], requires_coi: true }] },
    });
    const asked = () => within(screen.getByRole('complementary', { name: 'Application Summary' })).queryByText('Certificate of Insurance') !== null;

    it('asks for insurance only when a contractor does it', async () => {
      await show(insuredDeck());
      await waitFor(() => expect(asked()).toBe(true));
      click('Owner / Self-Performed');
      expect(asked()).toBe(false);
      expect(screen.getByText(/Checklist for this permit/).parentElement).toHaveTextContent(/: Design Plans$/);
      click('Performed by Contractor');
      expect(asked()).toBe(true);
    });

    it('wants the contractor named where insurance is needed', async () => {
      await show(insuredDeck());
      await waitFor(() => expect(asked()).toBe(true));
      fireEvent.submit(document.querySelector('form'));
      expect(screen.getByRole('alert')).toHaveTextContent('Name the contractor, or choose Owner / Self-Performed');
      type(/^Contractor Name/, 'Elm Co');
      fireEvent.submit(document.querySelector('form'));
      expect(screen.getByRole('heading', { name: 'Check Your Answers' })).toBeInTheDocument();
    });

    it('asks every applicant for an annual license for insurance', async () => {
      await show(insuredDeck('annual_license'));
      await waitFor(() => expect(asked()).toBe(true));
      fireEvent.submit(document.querySelector('form'));
      expect(screen.getByRole('heading', { name: 'Check Your Answers' })).toBeInTheDocument();
    });

    it('warns about a contractor who is not compliant', async () => {
      await show({ ...registered, 'GET /api/permits/contractors/check?contractor_id=7': { matched: true, compliant: false, issues: ['License expired on 2020-01-31'], contractor: { id: 7 } } });
      type(/^Select Registered Contractor/, '7');
      expect(await screen.findByText(/^Compliance Warning/)).toHaveTextContent('License expired on 2020-01-31');
    });

    it('takes a contractor who is not on the list', async () => {
      await show(registered);
      click('Contractor not listed? Enter manually');
      type(/^Contractor Name/, 'Elm Co');
      type(/^Contractor State License/, 'GC-9');
      click('Save Draft');
      await waitFor(() => expect(sent()).toEqual([expect.objectContaining({ contractor_id: null, contractor_name: 'Elm Co', performed_by: 'contractor', contractor_license: 'GC-9' })]));
      await message('saved');
    });
  });
});

describe('lookups that fail', () => {
  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
  });

  it('says that no permit can be linked', async () => {
    serveApi(mockApi, {
      'GET /api/permits/catalog': { settings: {}, types: [], uses: [] },
      'GET /api/permits/link-candidates': new Error('Server error'),
    });
    render(<ToastProvider><PermitApplyPage onNavigate={vi.fn()} /></ToastProvider>);
    expect(await screen.findByRole('alert')).toHaveTextContent('Your permits could not be loaded: Server error None can be linked until then.');
  });
});
