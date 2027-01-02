import React from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitCatalogAdminPage from '../PermitCatalogAdminPage.jsx';
import { rowAction } from '../../../test/rowMenu.js';
import { goTo, itHasAnAddress } from '../../../test/editAddress.js';

const mockApi = vi.fn();
/** What is loaded is drawn a tick after it arrives. */
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 10); }); });
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const bodyOf = (call) => JSON.parse(call[1].body);
const callsTo = (path, method) => apiCalls(mockApi, method, path);
const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  localStorage.clear();
  sessionStorage.clear();
  serve({});
});

describe('PermitCatalogAdminPage', () => {
  it('adds a question with Enter without closing the category editor', async () => {
    serve({ 'GET /api/permits/admin/catalog': { settings: {}, types: [{ id: 1, name: 'Building' }], uses: [] } });
    render(<PermitCatalogAdminPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Category & Form for Building' }));
    const label = screen.getByLabelText('Question / Field Label');
    // Enter sends the form around the question, which is not the one of the category.
    expect(label.closest('form')).not.toContainElement(screen.getByLabelText('Category Name (required)'));
    fireEvent.change(label, { target: { value: 'Lot size' } });
    fireEvent.submit(label.closest('form'));
    await waitFor(() => expect(callsTo('/api/permits/admin/types/1', 'PATCH')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/admin/types/1', 'PATCH')[0]).custom_fields[0].label).toBe('Lot size');
    expect(screen.getByLabelText('Category Name (required)')).toBeInTheDocument();
  });
});

const CATALOG = '/api/permits/admin/catalog';
const TYPE = '/api/permits/admin/types/1';
const USES = '/api/permits/admin/uses';
const SETTINGS = '/api/permits/admin/settings';

const building = {
  id: 1, name: 'Building', description: 'Homes and garages', sort_order: 1, is_active: true, kind: 'construction', expiration_rule: 'one_year',
  required_fields: ['property_address', 'owner_name'], custom_fields: [], workflow_template: [],
  pricing_mode: 'base_plus_review', base_fee_cents: 15000, state_surcharge_cents: 150, auto_issue_on_payment: false,
  requires_as_built: false, as_built_requirements_text: '', as_built_approver_role: 'city_engineer',
};
const golfCart = { ...building, id: 2, name: 'Golf Cart', description: '', kind: 'annual_license', expiration_rule: 'calendar_year', pricing_mode: 'fixed_instant', base_fee_cents: 2500, requires_as_built: true };
const deck = { id: 7, permit_type_id: 1, name: 'Deck', fee_amount: '$75', fee_note: '', fee_text: '$75.00', charged_cents: 15000, gl_account_code: '100-32100', requires_coi: true, requires_plans: true, requires_survey: false, sort_order: 1 };
const garage = { ...deck, id: 8, name: 'Garage', fee_amount: '', fee_text: '', gl_account_code: '', requires_coi: false, requires_plans: false };
const tier = { max_valuation: 5000, base_fee: 50, excess_over: 0, rate_per_unit: 0, unit_size: 1000, round_up_fraction: false };
const portal = {
  general_instructions: 'Apply before you build.', required_documents_note: 'Site plan', fee_schedule_url: '', fee_schedule_label: 'Fees',
  payment_instructions: 'Pay at the counter', payment_url: '', valuation_brackets: [tier], outside_agencies: ['DNR'],
};

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(rowAction(name));
const check = (name) => fireEvent.click(screen.getByRole('checkbox', { name }));
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
const cancelled = async () => { await answer('Cancel'); await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull()); };
const cells = (row) => within(row).getAllByRole('cell').map((c) => c.textContent);

/** Serves the catalog, and applies each change to a permit type to what is served next. */
function serveCatalog({ types = [building, golfCart], uses = [deck, garage], settings = portal } = {}, routes = {}) {
  const catalog = { types, uses, settings };
  serve({
    [CATALOG]: () => ({ ...catalog }),
    [`PATCH ${TYPE}`]: (o) => {
      catalog.types = catalog.types.map((t) => (t.id === 1 ? { ...t, ...JSON.parse(o.body) } : t));
      return catalog.types[0];
    },
    [`PUT ${SETTINGS}`]: (o) => JSON.parse(o.body),
    ...routes,
  });
  return catalog;
}
const show = async (at) => {
  render(<ToastProvider><PermitCatalogAdminPage /></ToastProvider>, { at });
  await settle();
};
const openEditor = async () => { await show(); click('Edit Category & Form for Building'); };

describe('permit categories', () => {
  it('sums up how each category works', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [{ key: 'a', label: 'A', type: 'text' }] }, golfCart] });
    await show();
    expect(screen.getByRole('tab', { name: 'Permit Catalog & Fees (2)' })).toBeInTheDocument();
    const [first, second] = [/^Building2 items/, /^Golf Cart0 items/].map((name) => screen.getByRole('button', { name }));
    expect(first).toHaveTextContent('2 itemsZoning / ConstructionExpires +365dBase + Review ($150.00)2 required · 1 custom · 0 steps');
    expect(first).toHaveTextContent('Homes and garages');
    expect(second).toHaveTextContent('0 itemsAnnual LicenseExpires Dec 31Fixed Instant ($25.00)As-Built Required');
  });

  it('shows why the catalog could not be loaded', async () => {
    serve({ [CATALOG]: new Error('Database is down') });
    await show();
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is down');
    // Blank settings must not be saved over the real ones.
    fireEvent.click(screen.getByRole('tab', { name: /Portal Instructions/ }));
    expect(screen.queryByLabelText('General Instructions')).not.toBeInTheDocument();
    serveCatalog();
    click('Try Again');
    expect(await screen.findByLabelText('General Instructions')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('offers nothing to save until the settings are here', async () => {
    serve({ [CATALOG]: () => new Promise(() => {}) });
    await show();
    expect(screen.queryByRole('button', { name: /^Save/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: /Portal Instructions/ }));
    expect(screen.queryByRole('button', { name: /^Save/ })).not.toBeInTheDocument();
    expect(screen.getByText('Loading permit settings…')).toBeInTheDocument();
  });

  it('adds a category, and expects annual licenses to expire each year', async () => {
    const catalog = serveCatalog({}, {
      'POST /api/permits/admin/types': () => { catalog.types = [...catalog.types, { ...golfCart, id: 3, name: 'Dock' }]; return catalog.types[2]; },
    });
    await show();
    type('New Permit Category', '  Dock ');
    type('Form Style', 'annual_license');
    expect(screen.getByLabelText('Auto-Expiration on Issue')).toHaveValue('calendar_year');
    click('+ Add Category');
    expect(await screen.findByRole('button', { name: 'Expand Dock' })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', '/api/permits/admin/types')).toEqual([{ name: 'Dock', sort_order: 3, kind: 'annual_license', expiration_rule: 'calendar_year' }]);
    expect(screen.getByLabelText('New Permit Category')).toHaveValue('');
  });

  it('keeps the name when a category cannot be added, and never sends an empty one', async () => {
    serveCatalog({}, { 'POST /api/permits/admin/types': new Error('Permit type name is required') });
    await show();
    click('+ Add Category');
    expect(await screen.findByRole('alert')).toHaveTextContent('Type a name for the new category.');
    expect(callsTo('/api/permits/admin/types', 'POST')).toHaveLength(0);
    type('New Permit Category', 'Dock');
    click('+ Add Category');
    expect(await screen.findByRole('alert')).toHaveTextContent('Permit type name is required');
    expect(screen.getByLabelText('New Permit Category')).toHaveValue('Dock');
  });

  it('removes a category', async () => {
    const catalog = serveCatalog({}, { [`DELETE ${TYPE}`]: () => { catalog.types = [golfCart]; return { deleted: true, id: 1 }; } });
    await show();
    click('Remove Category Building');
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Expand Building' })).toBeNull());
    expect(callsTo(TYPE, 'DELETE')).toHaveLength(1);
  });

  it('says why a category could not be removed', async () => {
    serveCatalog({}, { [`DELETE ${TYPE}`]: new Error('Deleting permit types is off in the demo') });
    await show();
    click('Remove Category Building');
    await message('Deleting permit types is off in the demo');
    expect(screen.getByRole('button', { name: 'Expand Building' })).toBeInTheDocument();
  });

  it('opens and closes every category at once', async () => {
    serveCatalog();
    await show();
    expect(screen.queryByRole('table', { name: /^Permit items/ })).toBeNull();
    click('Expand All');
    expect(screen.getAllByRole('table', { name: /^Permit items/ })).toHaveLength(2);
    click('Collapse All');
    expect(screen.queryByRole('table', { name: /^Permit items/ })).toBeNull();
    fireEvent.keyDown(screen.getByRole('button', { name: /^Golf Cart0 items/ }), { key: 'Enter' });
    expect(screen.getByText('No permit items in this category yet. Add one below.')).toBeInTheDocument();
  });
});

describe('category settings', () => {
  it('starts from the saved settings and sends fees in cents', async () => {
    serveCatalog();
    await openEditor();
    expect(screen.getByLabelText('Base Fee ($)')).toHaveValue('150.00');
    expect(screen.getByLabelText('State Surcharge ($)')).toHaveValue('1.50');
    expect(screen.getByRole('checkbox', { name: 'Owner' })).toBeChecked();
    type('Category Name (required)', ' Building Permit ');
    const form = within(screen.getByLabelText('Category Name (required)').closest('form'));
    fireEvent.change(form.getByLabelText('Form Style'), { target: { value: 'annual_license' } });
    type('Auto-Expiration', 'none');
    type('Description (optional)', 'All buildings');
    type('Pricing Mode', 'fixed_instant');
    type('Base Fee ($)', '19.99');
    type('State Surcharge ($)', '2.25');
    check('Auto-issue on payment');
    check('Require approved As-Built drawing before closing');
    type('Only When the Project Meets One of These', 'New foundation\n\n Near a setback ');
    type('Approver Role', 'clerk');
    type('Applicant As-Built Checklist / Instructions', ' Final grades ');
    check('Owner');
    check('Parcel #');
    click('Save Category Settings');
    await message('Saved "Building Permit"');
    expect(sentBodies(mockApi, 'PATCH', TYPE)).toEqual([{
      name: 'Building Permit', description: 'All buildings', kind: 'annual_license', expiration_rule: 'none', required_fields: ['property_address', 'parcel_id'],
      pricing_mode: 'fixed_instant', base_fee_cents: 1999, state_surcharge_cents: 225, auto_issue_on_payment: true,
      requires_as_built: true, as_built_criteria: ['New foundation', 'Near a setback'], as_built_requirements_text: 'Final grades', as_built_approver_role: 'clerk',
    }]);
    expect(screen.queryByLabelText('Category Name (required)')).toBeNull();
  });

  it('can have no base fee and no surcharge', async () => {
    serveCatalog();
    await openEditor();
    type('Base Fee ($)', '');
    type('State Surcharge ($)', '');
    click('Save Category Settings');
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', TYPE)).toEqual([expect.objectContaining({ base_fee_cents: null, state_surcharge_cents: 0 })]));
    await message('Saved "Building"');
  });

  it('takes the days to decide, and can take them away', async () => {
    serveCatalog();
    await openEditor();
    type('Days to Decide', ' 60 ');
    type('Total Days if Extended', '120');
    click('Save Category Settings');
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', TYPE)).toEqual([{ decision_days: 60, decision_days_extended: 120 }]));
    await message('Saved "Building"');
  });

  it('leaves days that are no number for the server to explain, and marks the field', async () => {
    const refused = Object.assign(new Error('Enter a whole number'), { detail: [{ loc: ['body', 'decision_days'], msg: 'Input should be a valid integer' }] });
    serveCatalog({}, { [`PATCH ${TYPE}`]: refused });
    await openEditor();
    type('Days to Decide', 'sixty');
    click('Save Category Settings');
    await screen.findByRole('alert');
    expect(sentBodies(mockApi, 'PATCH', TYPE)).toEqual([{ decision_days: 'sixty' }]);
    expect(screen.getByLabelText('Days to Decide')).toBeInvalid();
  });

  it('does not guess at a fee, and marks the field', async () => {
    serveCatalog();
    await openEditor();
    type('Base Fee ($)', '1,23');
    click('Save Category Settings');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter one amount');
    expect(screen.getByLabelText('Base Fee ($)')).toHaveAttribute('aria-invalid', 'true');
    expect(callsTo(TYPE, 'PATCH')).toHaveLength(0);
  });

  it('shows why saving was refused and keeps the changes', async () => {
    serveCatalog({}, { [`PATCH ${TYPE}`]: new Error('Permit type not found') });
    await openEditor();
    type('Description (optional)', 'All buildings');
    click('Save Category Settings');
    expect(await screen.findByRole('alert')).toHaveTextContent('Permit type not found');
    expect(screen.getByLabelText('Description (optional)')).toHaveValue('All buildings');
  });

  it('forgets the changes on Cancel', async () => {
    serveCatalog();
    await openEditor();
    type('Base Fee ($)', '1');
    click('Cancel');
    click('Edit Category & Form for Building');
    expect(screen.getByLabelText('Base Fee ($)')).toHaveValue('150.00');
    expect(callsTo(TYPE, 'PATCH')).toHaveLength(0);
  });
});

describe('form questions', () => {
  const lot = { key: 'lot_size', section: 'Lot', label: 'Lot size', type: 'number', required: true, help_text: 'In acres' };
  const depth = { key: 'depth', section: '', label: 'Depth', type: 'text', required: false, help_text: '' };
  const questions = () => sentBodies(mockApi, 'PATCH', TYPE).map((b) => b.custom_fields);

  it('adds a question after the others', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot] }] });
    await openEditor();
    expect(screen.getByRole('button', { name: 'Edit custom field Lot size' }).closest('div').parentElement).toHaveTextContent('[Lot] Lot size (number, required)');
    type('Section', 'Drainage');
    type('Answer Type', 'yes_no_explain');
    type('Question / Field Label', 'Is there a ditch?');
    check('Required');
    click('+ Add Question');
    expect(await screen.findByText('Is there a ditch?')).toBeInTheDocument();
    expect(questions()).toEqual([[lot, { key: 'is_there_a_ditch', section: 'Drainage', label: 'Is there a ditch?', type: 'yes_no_explain', required: true, help_text: '' }]]);
    await waitFor(() => expect(screen.getByLabelText('Question / Field Label')).toHaveValue(''));
  });

  it('adds one that is asked for one item only', async () => {
    const url = `${USES}/${deck.id}`;
    const catalog = serveCatalog({ uses: [{ ...deck, custom_fields: [depth] }, garage] }, {
      [`PATCH ${url}`]: (o) => {
        catalog.uses = catalog.uses.map((u) => (u.id === deck.id ? { ...u, ...JSON.parse(o.body) } : u));
        return catalog.uses[0];
      },
    });
    await show();
    click('Expand Building');
    expect(screen.getByText('1 question of its own')).toBeInTheDocument();
    click('Edit permit type Deck');
    expect(screen.getByText('Questions for This Item (1)')).toBeInTheDocument();
    type('Question / Field Label', 'How high?');
    click('+ Add Question');
    expect(await screen.findByText('Questions for This Item (2)')).toBeInTheDocument();
    const added = { key: 'how_high', section: 'Additional Questions', label: 'How high?', type: 'text', required: false, help_text: '' };
    expect(sentBodies(mockApi, 'PATCH', url)).toEqual([{ custom_fields: [depth, added] }]);
    expect(questions()).toEqual([]);
  });

  it('changes a question without changing its key, which links the answers already given', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot, depth] }] });
    await openEditor();
    click('Edit custom field Lot size');
    const [label] = screen.getAllByLabelText('Question / Field Label');
    fireEvent.change(label, { target: { value: 'Lot area' } });
    // The row being edited comes before the form that adds a question, which has the same labels.
    fireEvent.change(screen.getAllByLabelText('Section')[0], { target: { value: 'Site' } });
    fireEvent.change(screen.getAllByLabelText('Answer Type')[0], { target: { value: 'text' } });
    fireEvent.click(screen.getAllByRole('checkbox', { name: 'Required' })[0]);
    click('Save');
    expect(await screen.findByText('Lot area')).toBeInTheDocument();
    expect(questions()).toEqual([[{ ...lot, label: 'Lot area', section: 'Site', type: 'text', required: false }, depth]]);
  });

  it('says what the edited question was when the person began, also after the list was loaded again', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot, depth] }] });
    await openEditor();
    click('Edit custom field Lot size');
    fireEvent.change(screen.getAllByLabelText('Question / Field Label')[0], { target: { value: 'Lot area' } });
    const theirs = { ...building, custom_fields: [{ ...lot, label: 'Their label' }, depth] };
    serveCatalog({ types: [theirs] }, { [`PATCH ${TYPE}`]: theirs });
    fireEvent.change(screen.getAllByLabelText('Question / Field Label')[1], { target: { value: 'Roof' } });
    click('+ Add Question');
    await waitFor(() => expect(questions()).toHaveLength(1));
    await settle();
    click('Save');
    await waitFor(() => expect(questions()).toHaveLength(2));
    expect(apiCalls(mockApi, 'PATCH', TYPE)[1][1].opened.custom_fields[0]).toEqual(lot);
  });

  it('keeps a question that is being changed when another one is removed', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot, depth] }] });
    await openEditor();
    click('Edit custom field Depth');
    fireEvent.change(screen.getAllByLabelText('Question / Field Label')[0], { target: { value: 'Depth in feet' } });
    click('Remove custom question Lot size');
    await answer('Remove');
    await waitFor(() => expect(screen.queryByText('Lot size')).toBeNull());
    click('Save');
    await waitFor(() => expect(questions()).toEqual([[depth], [{ ...depth, label: 'Depth in feet' }]]));
  });

  it('keeps a changed question when it is refused, and does not send one without words', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot] }] }, { [`PATCH ${TYPE}`]: new Error('Too many questions') });
    await openEditor();
    click('Edit custom field Lot size');
    const [label] = screen.getAllByLabelText('Question / Field Label');
    fireEvent.change(label, { target: { value: ' ' } });
    click('Save');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter the question');
    expect(questions()).toEqual([]);
    fireEvent.change(label, { target: { value: 'Lot area' } });
    click('Save');
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Too many questions'));
    expect(label).toHaveValue('Lot area');
  });

  it('says why a question could not be removed', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot] }] }, { [`PATCH ${TYPE}`]: new Error('Server error') });
    await openEditor();
    click('Remove custom question Lot size');
    await answer('Remove');
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error');
  });

  it('removes a question only after confirmation', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot, depth] }] });
    await openEditor();
    click('Remove custom question Lot size');
    expect(await screen.findByRole('dialog', { name: 'Remove the question "Lot size"?' })).toBeInTheDocument();
    await cancelled();
    expect(questions()).toEqual([]);
    click('Remove custom question Lot size');
    await answer('Remove');
    await waitFor(() => expect(screen.queryByText('Lot size')).toBeNull());
    expect(questions()).toEqual([[depth]]);
  });

  it('asks before the variance template replaces the questions', async () => {
    serveCatalog({ types: [{ ...building, custom_fields: [lot] }] });
    await openEditor();
    click('Load Variance Template');
    expect(await screen.findByRole('dialog', { name: /Replace the 1 question/ })).toBeInTheDocument();
    await cancelled();
    expect(questions()).toEqual([]);
    click('Load Variance Template');
    await answer('Replace Questions');
    expect(await screen.findByText('Custom Form Questions (11)')).toBeInTheDocument();
    expect(questions()[0].map((q) => q.key)).toContain('variance_request_details');
    expect(screen.queryByText('Lot size')).toBeNull();
  });
});

describe('review workflow template', () => {
  const steps = ['Intake', 'Plan check', 'Sign-off'].map((step_name) => ({ step_name, department: '', assigned_to: '' }));
  const saved = () => sentBodies(mockApi, 'PATCH', TYPE).map((b) => b.workflow_template.map((s) => s.step_name));
  const open = async (workflow_template = steps) => { serveCatalog({ types: [{ ...building, workflow_template }] }); await openEditor(); };

  it('adds a step at the end', async () => {
    await open([steps[0]]);
    type('Step', ' Survey ');
    type('Department', ' Zoning ');
    type('Default Assignee (optional)', ' pat ');
    click('+ Add Step');
    expect(await screen.findByText('2. Survey')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', TYPE)).toEqual([{ workflow_template: [steps[0], { step_name: 'Survey', department: 'Zoning', assigned_to: 'pat' }] }]);
    await waitFor(() => expect(screen.getByLabelText('Step')).toHaveValue(''));
  });

  it('moves a step up or down', async () => {
    await open();
    expect(screen.getByRole('button', { name: 'Move workflow step 1 up' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Move workflow step 3 down' })).toHaveAttribute('aria-disabled', 'true');
    click('Move workflow step 3 up');
    expect(await screen.findByText('2. Sign-off')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Move workflow step 2 up' })).toHaveFocus());
    click('Move workflow step 1 down');
    expect(await screen.findByText('2. Intake')).toBeInTheDocument();
    expect(saved()).toEqual([['Intake', 'Sign-off', 'Plan check'], ['Sign-off', 'Intake', 'Plan check']]);
  });

  it('removes a step only after confirmation', async () => {
    await open();
    click('Remove workflow step 2');
    expect(await screen.findByRole('dialog', { name: /^Remove the step "Plan check"\?/ })).toBeInTheDocument();
    await cancelled();
    expect(saved()).toEqual([]);
    click('Remove workflow step 2');
    await answer('Remove Step');
    expect(await screen.findByText('2. Sign-off')).toBeInTheDocument();
    expect(saved()).toEqual([['Intake', 'Sign-off']]);
  });

  it('keeps a typed step when it is refused, and asks for a missing name', async () => {
    await open();
    click('+ Add Step');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a name for the step');
    await waitFor(() => expect(screen.getByLabelText('Step')).toHaveFocus());
    serveCatalog({ types: [{ ...building, workflow_template: steps }] }, { [`PATCH ${TYPE}`]: new Error('Too many steps') });
    type('Step', 'Survey');
    click('+ Add Step');
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Too many steps'));
    expect(screen.getByLabelText('Step')).toHaveValue('Survey');
  });

  it('asks before the default steps replace the others', async () => {
    await open();
    click('Reset to Default');
    expect(await screen.findByRole('dialog', { name: /Replace the 3 steps/ })).toBeInTheDocument();
    await cancelled();
    expect(saved()).toEqual([]);
    click('Reset to Default');
    await answer('Replace Steps');
    expect(await screen.findByText('1. Staff Review & Approval')).toBeInTheDocument();
    expect(saved()).toEqual([['Staff Review & Approval']]);
  });
});

describe('permit items', () => {
  const open = async () => { await show(); click('Expand Building'); };
  const rows = () => within(screen.getByRole('table', { name: 'Permit items in Building' })).getAllByRole('row').slice(1);

  it('shows the fee, the account and what must be attached', async () => {
    serveCatalog();
    await open();
    expect(rows().map((r) => cells(r).slice(0, 4))).toEqual([
      ['Deck', '$75.00Charged on submission: $150.00', '100-32100', 'COI, Plans'],
      ['Garage', '—Charged on submission: $150.00', '—', 'None'],
    ]);
  });

  it('adds an item to its category', async () => {
    const catalog = serveCatalog({}, { [`POST ${USES}`]: () => { catalog.uses = [...catalog.uses, { ...garage, id: 9, name: 'Shed' }]; return catalog.uses[2]; } });
    await open();
    type('New Item Name', ' Shed ');
    type('Fee', ' $40 ');
    type('Fee note (optional)', ' Varies by size ');
    type('GL Code (optional)', ' 100-1 ');
    check('COI');
    check('Survey');
    click('Add Item');
    expect(await screen.findByRole('button', { name: 'Edit permit type Shed' })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', USES)).toEqual([{
      permit_type_id: 1, name: 'Shed', fee_amount: '$40', fee_note: 'Varies by size', gl_account_code: '100-1', requires_coi: false, requires_plans: false, requires_survey: true, sort_order: 3,
    }]);
    expect(screen.getByLabelText('New Item Name')).toHaveValue('');
  });

  it('keeps a new item when it is refused', async () => {
    serveCatalog({}, { [`POST ${USES}`]: new Error('Permit use name is required') });
    await open();
    type('New Item Name', 'Shed');
    type('Fee', '$40');
    click('Add Item');
    expect(await screen.findByRole('alert')).toHaveTextContent('Permit use name is required');
    expect(screen.getByLabelText('New Item Name')).toHaveValue('Shed');
    expect(screen.getByLabelText('Fee')).toHaveValue('$40');
  });

  it('changes an item in its row', async () => {
    const catalog = serveCatalog({}, { [`PATCH ${USES}/7`]: (o) => { catalog.uses = [{ ...deck, ...JSON.parse(o.body), fee_text: '$80.00 · Varies by size' }, garage]; return catalog.uses[0]; } });
    await open();
    click('Edit permit type Deck');
    type('Item name', 'Deck or porch');
    fireEvent.change(within(rows()[0]).getByLabelText('Fee'), { target: { value: '$80' } });
    type('Fee note', ' Varies by size ');
    type('GL Code', '');
    fireEvent.click(within(rows()[0]).getByRole('checkbox', { name: 'Plans' }));
    fireEvent.click(within(rows()[0]).getByRole('checkbox', { name: 'Survey' }));
    click('Save permit item Deck');
    expect(await screen.findByRole('button', { name: 'Edit permit type Deck or porch' })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', `${USES}/7`)).toEqual([{
      name: 'Deck or porch', fee_amount: '$80', fee_note: 'Varies by size', fee_formula: '', upfront_fee_cents: null, escrow_cents: 0, gl_account_code: '', requires_coi: true, requires_plans: false, requires_survey: true, gives_occupancy: false, extra_documents: [],
    }]);
    expect(cells(rows()[0]).slice(0, 4)).toEqual(['Deck or porch', '$80.00 · Varies by sizeCharged on submission: $150.00', '—', 'COI, Survey']);
    await message('Permit item updated');
  });

  it('keeps the changes to an item when saving is refused, and drops them on Cancel', async () => {
    serveCatalog({}, { [`PATCH ${USES}/7`]: new Error('Permit use not found') });
    await open();
    click('Edit permit type Deck');
    fireEvent.change(within(rows()[0]).getByLabelText('Fee'), { target: { value: '$80' } });
    type('Refundable escrow ($)', 'two hundred');
    click('Save permit item Deck');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a dollar amount');
    await waitFor(() => expect(screen.getByLabelText('Refundable escrow ($)')).toHaveFocus());
    expect(callsTo(`${USES}/7`, 'PATCH')).toHaveLength(0);
    type('Refundable escrow ($)', '200');
    click('Save permit item Deck');
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Permit use not found'));
    expect(within(rows()[0]).getByLabelText('Fee')).toHaveValue('$80');
    click('Cancel editing Deck');
    expect(cells(rows()[0])[1]).toBe('$75.00Charged on submission: $150.00');
  });

  it.each([
    [{ fee_formula: '$50.00 + $8.00 per $1,000.00 of value', charged_cents: null, asks_value: true }, '$50.00 + $8.00 per $1,000.00 of value'],
    [{ charged_cents: null, asks_value: true }, 'worked out from the project value'],
    [{ charged_cents: null, asks_value: false }, 'nothing; staff set the fee'],
  ])('says what an item with %j is charged', async (item, words) => {
    serveCatalog({ uses: [{ ...deck, ...item }] });
    await open();
    expect(cells(rows()[0])[1]).toBe(`$75.00Charged on submission: ${words}`);
  });

  it('sends a formula, and shows a refusal at its box', async () => {
    const refusal = Object.assign(new Error('“sheep” means nothing here'), { detail: [{ loc: ['body', 'fee_formula'], msg: '“sheep” means nothing here' }] });
    serveCatalog({}, { [`PATCH ${USES}/7`]: refusal });
    await open();
    click('Edit permit type Deck');
    type('Fee formula (used instead of that amount)', ' $5 per sheep ');
    click('Save permit item Deck');
    expect(await screen.findByRole('alert')).toHaveTextContent('means nothing here');
    expect(sentBodies(mockApi, 'PATCH', `${USES}/7`)[0].fee_formula).toBe('$5 per sheep');
    expect(screen.getByLabelText('Fee formula (used instead of that amount)')).toBeInvalid();
  });

  it('deletes an item', async () => {
    const catalog = serveCatalog({}, { [`DELETE ${USES}/7`]: () => { catalog.uses = [garage]; return { deleted: true, id: 7 }; } });
    await open();
    click('Delete permit type Deck');
    await waitFor(() => expect(screen.queryByText('Deck')).toBeNull());
    expect(callsTo(`${USES}/7`, 'DELETE')).toHaveLength(1);
  });
});

describe('valuation fee brackets', () => {
  const brackets = () => sentBodies(mockApi, 'PUT', SETTINGS).map((b) => b.valuation_brackets);

  it('changes, adds and removes brackets, then saves them with the portal settings', async () => {
    serveCatalog({ settings: { ...portal, valuation_brackets: [tier, { ...tier, max_valuation: 9000 }] } });
    await show();
    type('Bracket 1 max valuation', '6000');
    type('Bracket 1 base fee', '55.5');
    type('Bracket 1 excess over', '100');
    type('Bracket 1 rate per unit', '2.25');
    type('Bracket 1 unit size', '500');
    check('Bracket 1 round up fraction');
    click('Remove bracket 2');
    click('+ Add Bracket');
    expect(screen.getByLabelText('Bracket 2 max valuation')).toHaveValue(null);
    expect(brackets()).toEqual([]);
    click('Save Valuation Brackets');
    await message('Valuation fee brackets saved.');
    expect(sentBodies(mockApi, 'PUT', SETTINGS)).toEqual([{
      ...portal,
      valuation_brackets: [
        { max_valuation: 6000, base_fee: 55.5, excess_over: 100, rate_per_unit: 2.25, unit_size: 500, round_up_fraction: true },
        { max_valuation: null, base_fee: 0, excess_over: 0, rate_per_unit: 0, unit_size: 1000, round_up_fraction: true },
      ],
    }]);
  });

  it('puts a new bracket above the open-ended one', async () => {
    serveCatalog({ settings: { ...portal, valuation_brackets: [tier, { ...tier, max_valuation: null, base_fee: 77 }] } });
    await show();
    click('+ Add Bracket');
    expect([1, 2, 3].map((n) => screen.getByLabelText(`Bracket ${n} base fee`).value)).toEqual([String(tier.base_fee), '0', '77']);
  });

  it('puts the standard preset in the form without saving it', async () => {
    serveCatalog();
    await show();
    click('Load Standard Tiered Preset');
    expect(await screen.findByLabelText('Bracket 8 max valuation')).toHaveValue(null);
    expect(brackets()).toEqual([]);
  });

  it('keeps unsaved brackets when another part of the catalog changes', async () => {
    serveCatalog({}, { [`DELETE ${USES}/7`]: { deleted: true } });
    await show();
    type('Bracket 1 base fee', '60');
    click('Expand Building');
    click('Delete permit type Deck');
    await waitFor(() => expect(callsTo(CATALOG, 'GET')).toHaveLength(2));
    await settle();
    expect(screen.getByLabelText('Bracket 1 base fee')).toHaveValue(60);
  });

  it('shows why saving was refused and keeps the brackets', async () => {
    serveCatalog({}, { [`PUT ${SETTINGS}`]: new Error('Only one valuation bracket may have an open-ended upper limit') });
    await show();
    type('Bracket 1 max valuation', '');
    click('Save Valuation Brackets');
    expect(await screen.findByRole('alert')).toHaveTextContent('Only one valuation bracket may have an open-ended upper limit');
    expect(screen.getByLabelText('Bracket 1 max valuation')).toHaveValue(null);
  });
});

describe('portal settings', () => {
  it('saves the public instructions and links', async () => {
    serveCatalog();
    await show('/app/preferences-permits/portal');
    expect(screen.getByLabelText('General Instructions')).toHaveValue('Apply before you build.');
    type('General Instructions', 'Apply first.');
    type('Required Documents Checklist', 'Survey');
    type('Fee Schedule Link Label', 'Fee list');
    type('Fee Schedule URL (optional PDF or webpage)', '/files/fees.pdf');
    type('Payment Instructions', 'Pay online');
    type('External Payment URL (optional)', 'https://pay.example.com/');
    type('Other Agencies That Approve Permits', 'DNR\n\n County ');
    click('Save Portal Settings');
    await message('Portal settings saved.');
    expect(sentBodies(mockApi, 'PUT', SETTINGS)).toEqual([{
      general_instructions: 'Apply first.', required_documents_note: 'Survey', fee_schedule_label: 'Fee list', fee_schedule_url: '/files/fees.pdf',
      payment_instructions: 'Pay online', payment_url: 'https://pay.example.com/', valuation_brackets: [tier], outside_agencies: ['DNR', 'County'],
    }]);
  });

  it('shows why saving was refused and keeps what was typed', async () => {
    serveCatalog({}, { [`PUT ${SETTINGS}`]: new Error('Enter a web address that starts with https:// or http://') });
    await show('/app/preferences-permits/portal');
    type('External Payment URL (optional)', 'pay.example.com');
    click('Save Portal Settings');
    expect((await screen.findAllByRole('alert'))[0]).toHaveTextContent('Enter a web address that starts with https:// or http://');
    expect(screen.getByLabelText('External Payment URL (optional)')).toHaveValue('pay.example.com');
  });
});

it('shows the saved settings when somebody comes back to them', async () => {
  serveCatalog();
  await show('/app/preferences-permits/portal');
  type('General Instructions', 'Apply first.');
  click('Save Portal Settings');
  expect(await screen.findByText('Portal settings saved.', { selector: '.ok-msg' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('tab', { name: /Permit Catalog/ }));
  type('Bracket 1 base fee', '60');
  click('Save Valuation Brackets');
  await message('Valuation fee brackets saved.');
  expect(sentBodies(mockApi, 'PUT', SETTINGS)[1]).toMatchObject({ general_instructions: 'Apply first.', valuation_brackets: [{ ...tier, base_fee: 60 }] });
  fireEvent.click(screen.getByRole('tab', { name: /Portal Instructions/ }));
  expect(await screen.findByLabelText('General Instructions')).toHaveValue('Apply first.');
});

describe('email notifications', () => {
  it('offers a rule for each permit event', async () => {
    serveCatalog({}, { '/api/integrations/notification-users?module_id=permits': [], '/api/integrations/notifications/permits': { rules: {} } });
    await show();
    fireEvent.click(screen.getByRole('tab', { name: 'Email Notifications' }));
    expect(await screen.findByRole('group', { name: 'New Permit Application Submitted' })).toBeInTheDocument();
    const events = screen.getAllByRole('group').filter((g) => !g.matches('[role=group] [role=group]'));
    expect(events.map((g) => within(g).getAllByRole('checkbox').length)).toEqual([2, 2, 2, 2]);
  });
});

describe('staff suggestions', () => {
  it('says to type the username when the staff list cannot be loaded', async () => {
    serveCatalog({}, { '/api/permits/staff-users': new Error('Server error') });
    await openEditor();
    expect(await screen.findByRole('alert')).toHaveTextContent('Staff names could not be loaded: Server error You can also type the username.');
  });
});

describe('an escrow written only in the fee note', () => {
  const warning = /No escrow is collected/;

  it.each([
    ['$120 + $3,500 refundable escrow', undefined, true],
    ['$120 + $3,500 refundable escrow', 350000, false],
    ['$0.00 (Unused escrow refund)', 0, false],
    ['$75', 0, false],
  ])('warns for "%s" with %s cents set: %s', async (fee_note, escrow_cents, warned) => {
    serveCatalog({ uses: [{ ...deck, fee_note, escrow_cents }] });
    await show();
    click('Expand Building');
    expect(Boolean(screen.queryByText(warning))).toBe(warned);
  });
});

describe('forms with an address', () => {
  const base = '/app/preferences-permits';
  const open = async () => { serveCatalog(); await show(); };
  afterEach(() => goTo('/'));

  itHasAnAddress({ base, edit: 'category-1', show: open, press: () => click('Edit Category & Form for Building'), form: 'Category Name (required)' });
  itHasAnAddress({
    base, edit: 'item-7', show: open, form: 'Item name',
    press: () => {
      if (screen.queryByRole('button', { name: 'Expand Building' })) click('Expand Building');
      click('Edit permit type Deck');
    },
  });

  it('has one form open at a time', async () => {
    goTo(`${base}?edit=item-7`);
    await open();
    expect(await screen.findByLabelText('Item name')).toHaveValue('Deck');
    click('Edit Category & Form for Building');
    expect(await screen.findByLabelText('Category Name (required)')).toBeInTheDocument();
    expect(screen.queryByLabelText('Item name')).toBeNull();
  });
});
