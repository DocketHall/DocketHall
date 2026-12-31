/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useEffect, useState } from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PropertyProfilePage, { pointBounds } from '../PropertyProfilePage.jsx';
import { addressNow, backTo, goTo, itHasAnAddress } from '../../../test/editAddress.js';
import { onLocationChange } from '../../../core/router.js';

const mockApi = vi.fn();
/** What is loaded is drawn a tick after it arrives. */
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 10); }); });
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('property page', () => {
  const bodyOf = (call) => JSON.parse(call[1].body);
  const callsTo = (path, method) => apiCalls(mockApi, method, path);
  const serve = (routes) => serveApi(mockApi, routes);

  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
    serve({});
  });

  const parcel = { id: 1, parcel_id: 'P-1', address: '1 Elm', owner_name: 'Old', zoning_district: 'R-1' };

  it('sends only the edited parcel field', async () => {
    serve({
      'GET /api/permits/parcels/profile?parcel_id=P-1': { found: true, parcel, permits: [], inspections: [], code_enforcement: [], compliance_programs: [] },
      'PATCH /api/permits/parcels/1': parcel,
    });
    render(<PropertyProfilePage initialParcel="P-1" onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Property' }));
    fireEvent.change(screen.getByLabelText('Owner Name'), { target: { value: 'New' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Property' }));
    await waitFor(() => expect(callsTo('/api/permits/parcels/1', 'PATCH')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/parcels/1', 'PATCH')[0])).toEqual({ owner_name: 'New' });
  });

  it('measures a very large map layer', () => {
    const points = Array.from({ length: 300_000 }, (_, i) => [i, i + 1]);
    expect(pointBounds(points)).toEqual([0, 299_999, 1, 300_000]);
    expect(pointBounds([])).toEqual([0, 1, 0, 1]);
  });

  it('looks an address up once, after typing stops, and says where it is sent', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, json: async () => [] }));
    vi.stubGlobal('fetch', fetchMock);
    vi.useFakeTimers();
    try {
      render(<PropertyProfilePage onNavigate={vi.fn()} />);
      await act(async () => { await vi.advanceTimersByTimeAsync(10); });
      fireEvent.click(screen.getByRole('button', { name: /Interactive Parcel/ }));
      for (const value of ['1', '10', '10 Oak']) {
        fireEvent.change(screen.getByLabelText('Street Address'), { target: { value } });
        act(() => { vi.advanceTimersByTime(200); });
      }
      expect(fetchMock).not.toHaveBeenCalled();
      await act(async () => { vi.advanceTimersByTime(1000); });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(fetchMock.mock.calls[0][0]).toContain('q=10%20Oak');
      expect(screen.getByText(/looked up with OpenStreetMap/)).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
      vi.unstubAllGlobals();
    }
  });
});

describe('address autocomplete', () => {
  const sampleParcels = [
    { id: 1, parcel_id: '12-030-21-01', address: '312 Cedar Lane', owner_name: 'Jane Doe' },
    { id: 2, parcel_id: '12-030-21-02', address: '315 Cedar Lane', owner_name: 'John Smith' },
    { id: 3, parcel_id: '12-030-22-09', address: '900 Oak Avenue', owner_name: 'Acme LLC' },
  ];

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (url) => {
      if (url === '/api/permits/parcels' || url === '/api/permits/parcels/map') {
        return sampleParcels;
      }
      if (url === '/api/branding') {
        return { city_title: 'Oakridge Village' };
      }
      if (url.startsWith('/api/permits/parcels/profile')) {
        return {
          found: true,
          parcel: sampleParcels[0],
          permits: [],
          inspections: [],
          code_enforcement: [],
          compliance_programs: [],
        };
      }
      return {};
    });
  });

  it('shows matching properties in a dropdown while typing an address and loads profile on select', async () => {
    render(<PropertyProfilePage onNavigate={vi.fn()} />);

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/permits/parcels/map');
    });

    const addrInput = screen.getByLabelText('Street Address');
    fireEvent.change(addrInput, { target: { value: 'Cedar' } });

    const listbox = await screen.findByRole('listbox', { name: 'Matching properties' });
    expect(listbox).toHaveTextContent('312 Cedar Lane');
    expect(listbox).toHaveTextContent('315 Cedar Lane');
    expect(listbox).not.toHaveTextContent('900 Oak Avenue');

    fireEvent.click(screen.getByRole('option', { name: /312 Cedar Lane/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits/parcels/profile?parcel_id=12-030-21-01&address=312+Cedar+Lane',
      );
    });
    expect(screen.getByLabelText('Parcel ID')).toHaveValue('12-030-21-01');
  });
});

describe('property records', () => {
  const PARCELS = '/api/permits/parcels';
  const elm = { id: 1, parcel_id: 'P-1', address: '1 Elm St', owner_name: 'Pat', zoning_district: 'R-1', lot: '4', block: '2', latitude: 40, longitude: -90 };
  const oak = { id: 2, parcel_id: 'P-2', address: '2 Oak St', owner_name: 'Sam', latitude: 40.001, longitude: -90.001 };
  const onMap = [{ ...elm, active_permits: 1, open_code_cases: 0 }, { ...oak, active_permits: 0, open_code_cases: 2 }]
    .map(({ lot: _lot, block: _block, ...parcel }) => parcel);
  const empty = { found: true, permits: [], inspections: [], surveys: [], compliance_programs: [], code_enforcement: [] };
  const onNavigate = vi.fn();
  const show = async (routes = {}, props = {}) => {
    const profiles = [elm, oak].flatMap((parcel) => [`parcel_id=${parcel.parcel_id}`, new URLSearchParams({ parcel_id: parcel.parcel_id, address: parcel.address })]
      .map((query) => [`GET ${PARCELS}/profile?${query}`, { ...empty, parcel }]));
    serveApi(mockApi, { [`GET ${PARCELS}`]: [elm, oak], [`GET ${PARCELS}/map`]: onMap, ...Object.fromEntries(profiles), ...routes });
    render(<ToastProvider><PropertyProfilePage onNavigate={onNavigate} {...props} /></ToastProvider>);
    await settle();
  };
  const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
  const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
  const opened = (name) => screen.findByRole('heading', { level: 2, name });

  beforeEach(() => {
    mockApi.mockReset();
    onNavigate.mockReset();
    localStorage.clear();
  });

  it('shows the permits, inspections, surveys, programs and cases of a property', async () => {
    await show({
      [`GET ${PARCELS}/profile?parcel_id=P-1`]: {
        found: true,
        parcel: elm,
        permits: [{ id: 42, permit_number: 'PRM-42', permit_type_name: 'Building', permit_use_name: 'Deck', contractor_name: 'Elm Co', contractor_license: 'GC-1', status: 'issued', submitted_at: '2026-03-04T12:00:00Z' }],
        inspections: [{ id: 3, permit_number: 'PRM-42', inspection_type: 'Footing', scheduled_date: '2026-04-02', inspector: 'Sam', result: 'passed', notes: '' }],
        surveys: [{ id: 8, survey_type: 'as_built', survey_date: '2019-05-06', surveyor_name: 'Oakridge Surveying', permit_number: '' }],
        compliance_programs: [{ id: 5, program_type: 'Rental', unit_count: 2, owner_name: 'Pat', local_agent_name: 'Sam', next_inspection_date: '2027-01-02', last_result: 'passed', due_status: 'ok' }],
        code_enforcement: [{ id: 6, complaint_number: 'C-6', ordinance_section: '12.3', enforcement_stage: 'formal_nov', status: 'council_review', reinspection_date: '2026-07-08' }],
      },
    }, { initialParcel: 'P-1' });
    await opened('1 Elm St');
    const row = (table) => within(screen.getByRole('table', { name: table })).getAllByRole('row')[1];
    expect(row('Permits')).toHaveTextContent('PRM-42Building — DeckElm Co (GC-1)Issued4 Mar 2026');
    expect(row('Field Inspections')).toHaveTextContent('PRM-42Footing2 Apr 2026SamPassed—');
    expect(row('Surveys on file')).toHaveTextContent('6 May 2019As-BuiltOakridge SurveyingHistorical Upload');
    expect(screen.getByRole('link', { name: /^Download PDF/ })).toHaveAttribute('href', '/api/permits/surveys/8/download');
    expect(row('Recurring Compliance Programs')).toHaveTextContent('Rental (2 units)Pat · Agent: Sam2 Jan 2027Passed');
    expect(row('Code Enforcement Cases')).toHaveTextContent('C-612.3Formal Notice of ViolationCouncil / Board Review');
    click('Open permit PRM-42');
    click('Open code enforcement case C-6');
    expect(onNavigate.mock.calls).toEqual([['#permits-review/42'], ['#complaints-manage/6']]);
  });

  it('says so when a property has no history', async () => {
    await show({}, { initialParcel: 'P-1' });
    await opened('1 Elm St');
    for (const text of ['No permits linked to this property.', 'No surveys on file for this property yet.', 'No permit inspections recorded for this property.', 'No code enforcement cases on record for this address.']) {
      expect(screen.getByText(text)).toBeInTheDocument();
    }
  });

  it('opens a typed address, and says why it could not be loaded', async () => {
    let refused = true;
    await show({ [`GET ${PARCELS}/profile?address=1+Elm+St`]: () => { if (refused) throw new Error('Service temporarily unavailable'); return { ...empty, parcel: elm }; } });
    expect(screen.getByRole('button', { name: 'Open Property Profile' })).toHaveAttribute('aria-disabled', 'true');
    type('Street Address', ' 1 Elm St ');
    click('Open Property Profile');
    expect(await screen.findByText('This property could not be loaded: Service temporarily unavailable')).toBeInTheDocument();
    refused = false;
    click('Try Again');
    expect(await opened('1 Elm St')).toBeInTheDocument();
  });

  it('loads the saved parcels again on Try Again', async () => {
    let refused = true;
    await show({ [`GET ${PARCELS}`]: () => { if (refused) throw new Error('Service temporarily unavailable'); return [elm]; }, [`GET ${PARCELS}/map`]: [] });
    expect(screen.getByRole('alert')).toHaveTextContent('Service temporarily unavailable');
    refused = false;
    click('Try Again');
    expect(await screen.findByRole('button', { name: 'Browse Saved Parcels (1)' })).toBeInTheDocument();
    expect(screen.queryByText('Service temporarily unavailable')).toBeNull();
  });

  it('filters the saved parcels and opens one', async () => {
    await show();
    type('Filter saved parcels', 'sam');
    const rows = within(screen.getByRole('table', { name: 'Saved parcels' })).getAllByRole('row');
    expect(rows.slice(1).map((r) => r.textContent)).toEqual(['2 Oak StP-2Sam']);
    type('Filter saved parcels', 'nobody');
    expect(screen.getByText(/No saved parcels match/)).toHaveTextContent('nobody');
    click(/Hide Saved Parcels/);
    expect(screen.queryByText(/No saved parcels match/)).not.toBeInTheDocument();
    expect(screen.getByLabelText('Filter saved parcels')).toHaveValue('');
    type('Filter saved parcels', 'P-2');
    click('2 Oak St');
    expect(await opened('2 Oak St')).toBeInTheDocument();
    expect(screen.getByLabelText('Parcel ID')).toHaveValue('P-2');
  });

  it('pages through a long list of saved parcels', async () => {
    const many = Array.from({ length: 30 }, (_, i) => ({ ...oak, id: i + 1, parcel_id: `P-${i + 1}`, address: `${i + 1} Elm St` }));
    await show({ [`GET ${PARCELS}`]: many, [`GET ${PARCELS}/map`]: many });
    click('Browse Saved Parcels (30)');
    const table = () => screen.getByRole('table', { name: 'Saved parcels' });
    expect(within(table()).getAllByRole('row')).toHaveLength(26);
    click(/next/i);
    await waitFor(() => expect(within(table()).getAllByRole('row')).toHaveLength(6));
    expect(within(table()).getByRole('button', { name: '30 Elm St' })).toBeInTheDocument();
  });

  it('registers a new parcel and opens it', async () => {
    const added = { ...elm, id: 9, parcel_id: 'P-9' };
    await show({ [`POST ${PARCELS}`]: added, [`GET ${PARCELS}/profile?parcel_id=P-9&address=1+Elm+St`]: { ...empty, parcel: added } });
    type('Parcel ID', 'P-9');
    click('+ Add Property');
    expect(screen.getByRole('heading', { name: 'Register Property / Parcel' })).toBeInTheDocument();
    const values = { 'Owner Name': ['owner_name', 'Pat'], 'Zoning District': ['zoning_district', 'R-1'], Lot: ['lot', '4'], Block: ['block', '2'], Section: ['section', '7'], Notes: ['notes', 'Corner lot'] };
    for (const [label, [, value]] of Object.entries(values)) type(label, value);
    click('Save Property');
    await message('Saved parcel P-9');
    expect(sentBodies(mockApi, 'POST', PARCELS)[0]).toMatchObject({ parcel_id: 'P-9', ...Object.fromEntries(Object.values(values)) });
    expect(await opened('1 Elm St')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save Property' })).toBeNull();
    expect(apiCalls(mockApi, 'GET', PARCELS)).toHaveLength(2);
  });

  it('keeps what was typed when saving is refused, and drops it on Cancel', async () => {
    await show({ [`PATCH ${PARCELS}/1`]: new Error('Lot is too long') }, { initialParcel: 'P-1' });
    await opened('1 Elm St');
    click('Edit Property');
    type('Lot', '44');
    click('Save Property');
    expect(await screen.findByRole('alert')).toHaveTextContent('Lot is too long');
    expect(screen.getByLabelText('Lot')).toHaveValue('44');
    fireEvent.click(screen.getAllByRole('button', { name: 'Cancel' })[0]);
    click('Edit Property');
    expect(screen.getByLabelText('Lot')).toHaveValue('4');
  });

  it('saves the details under another parcel ID, and says that the first parcel is unchanged', async () => {
    const copy = { ...elm, id: 7, parcel_id: 'P-7' };
    await show({ [`POST ${PARCELS}`]: copy, [`GET ${PARCELS}/profile?parcel_id=P-7&address=1+Elm+St`]: { ...empty, parcel: copy } }, { initialParcel: 'P-1' });
    await opened('1 Elm St');
    click('Edit Property');
    type('Parcel ID (required)', 'P-7');
    click('Save Property');
    await message('Saved parcel P-7. Parcel P-1 is unchanged.');
    // Every detail goes along, because this creates a separate parcel. The server refuses P-7 when it is on file already.
    expect(sentBodies(mockApi, 'POST', PARCELS)).toEqual([expect.objectContaining({ parcel_id: 'P-7', address: '1 Elm St', owner_name: 'Pat', lot: '4' })]);
  });

  describe('uploading a survey', () => {
    const SURVEYS = `${PARCELS}/1/surveys`;
    const file = new File(['x'], 'survey.pdf');
    const fill = () => {
      click('+ Upload Historical Survey');
      type('Survey Type', 'topographic');
      type('Survey Date', '2019-05-06');
      type('Surveyor / Firm', ' Oakridge Surveying ');
      type('Notes (optional)', 'North line');
      fireEvent.change(screen.getByLabelText('Survey PDF / File (required)'), { target: { files: [file] } });
    };

    // jsdom does not count a file set by a test as filling in the required field, so a click would not submit.
    const save = () => fireEvent.submit(screen.getByRole('button', { name: 'Save Survey' }).closest('form'));

    it('adds it to the property', async () => {
      let surveys = [];
      await show({
        [`GET ${PARCELS}/profile?parcel_id=P-1`]: () => ({ ...empty, parcel: elm, surveys }),
        [`POST ${SURVEYS}`]: () => { surveys = [{ id: 8, survey_type: 'topographic', survey_date: '2019-05-06' }]; return surveys[0]; },
      }, { initialParcel: 'P-1' });
      await opened('1 Elm St');
      fill();
      save();
      expect(await screen.findByRole('table', { name: 'Surveys on file' })).toHaveTextContent('6 May 2019Topographic');
      await message('Historical survey uploaded');
      expect(Object.fromEntries(apiCalls(mockApi, 'POST', SURVEYS)[0][1].body)).toEqual({
        file, survey_type: 'topographic', survey_date: '2019-05-06', surveyor_name: 'Oakridge Surveying', notes: 'North line',
      });
      expect(screen.queryByRole('button', { name: 'Save Survey' })).toBeNull();
    });

    it('keeps what was typed when it is refused', async () => {
      await show({ [`POST ${SURVEYS}`]: new Error('File is empty or exceeds max size') }, { initialParcel: 'P-1' });
      await opened('1 Elm St');
      fill();
      save();
      expect(await screen.findByRole('alert')).toHaveTextContent('File is empty or exceeds max size');
      expect(screen.getByLabelText('Surveyor / Firm')).toHaveValue(' Oakridge Surveying ');
      expect(screen.getByRole('button', { name: 'Save Survey' })).not.toHaveAttribute('aria-disabled');
    });

    it('is taken off again', async () => {
      let surveys = [{ id: 8, survey_type: 'boundary', filename: 'lot.pdf' }];
      await show({
        [`GET ${PARCELS}/profile?parcel_id=P-1`]: () => ({ ...empty, parcel: elm, surveys }),
        'DELETE /api/permits/surveys/8': () => { surveys = []; return { deleted: true, id: 8 }; },
      }, { initialParcel: 'P-1' });
      fireEvent.click(await screen.findByRole('button', { name: 'Delete survey lot.pdf' }));
      expect(await screen.findByText('No surveys on file for this property yet.')).toBeInTheDocument();
      await message('Deleted lot.pdf');
    });

    it('is offered only for a saved parcel', async () => {
      await show({ [`GET ${PARCELS}/profile?address=5+Elm+St`]: { ...empty, parcel: { id: null, parcel_id: '', address: '5 Elm St' } } }, { initialAddress: '5 Elm St' });
      await opened('5 Elm St');
      expect(screen.queryByRole('button', { name: '+ Upload Historical Survey' })).toBeNull();
    });
  });

  describe('the map', () => {
    it('opens a parcel from its pin or from the list, with its status in words', async () => {
      await show();
      click('Interactive Parcel / GIS Map');
      click('Select parcel P-2 2 Oak St (open code case)');
      expect(await opened('2 Oak St')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Select parcel P-2 2 Oak St (open code case)' })).toHaveAttribute('aria-pressed', 'true');
      click(/active permit:\s*1 Elm St/);
      expect(await opened('1 Elm St')).toBeInTheDocument();
      expect(screen.getByLabelText('Street Address')).toHaveValue('1 Elm St');
    });

    it('asks where the city is instead of showing another town', async () => {
      await show({ [`GET ${PARCELS}/map`]: [{ ...onMap[0], latitude: null, longitude: null }] });
      click('Interactive Parcel / GIS Map');
      expect(screen.getByText(/Enter your city, state and ZIP above/)).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /^Select parcel/ })).not.toBeInTheDocument();
    });

    it('opens a parcel from a loaded map layer, and refuses a file it cannot read', async () => {
      await show();
      click('Interactive Parcel / GIS Map');
      fireEvent.click(screen.getByRole('tab', { name: 'GeoJSON / Offline' }));
      const load = (text) => fireEvent.change(screen.getByLabelText(/^Load GeoJSON Layer/), { target: { files: [Object.assign(new File([text], 'lots.geojson'), { text: async () => text })] } });
      load('not a map');
      await message('Invalid GeoJSON file');
      load(JSON.stringify({ features: [{ properties: { PIN: 'P-2' }, geometry: { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] } }] }));
      await message('Loaded 1 GeoJSON parcel feature');
      fireEvent.keyDown(screen.getByRole('button', { name: 'Select parcel P-2' }), { key: 'Enter' });
      expect(await opened('2 Oak St')).toBeInTheDocument();
      fireEvent.keyDown(screen.getByRole('button', { name: 'Open parcel P-1 1 Elm St (active permit)' }), { key: 'Enter' });
      expect(await opened('1 Elm St')).toBeInTheDocument();
    });
  });
});

describe('mapped parcels', () => {
  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
  });

  it('says when they cannot be loaded, and loads them again on Try Again', async () => {
    let refused = true;
    serveApi(mockApi, {
      'GET /api/permits/parcels': [],
      'GET /api/permits/parcels/map': () => { if (refused) throw new Error('Server error'); return []; },
    });
    render(<PropertyProfilePage onNavigate={vi.fn()} />);
    await settle();
    fireEvent.click(screen.getByRole('button', { name: /Interactive Parcel/ }));
    expect(screen.getByRole('alert')).toHaveTextContent('Mapped parcels could not be loaded');
    refused = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
  });
});

describe('the address of a property', () => {
  const elm = { id: 1, parcel_id: 'P-1', address: '1 Elm St', owner_name: 'Pat' };
  const routes = {
    'GET /api/permits/parcels': [elm], 'GET /api/permits/parcels/map': [elm],
    'GET /api/permits/parcels/profile?parcel_id=P-1&address=1+Elm+St': { found: true, parcel: elm, permits: [], inspections: [], surveys: [], compliance_programs: [], code_enforcement: [] },
  };
  /** Gives the page what its address says, as the workspace does. */
  function Workspace() {
    const [query, setQuery] = useState(location.search);
    useEffect(() => onLocationChange(() => setQuery(location.search), { app: true }), []);
    const named = new URLSearchParams(query);
    return <PropertyProfilePage onNavigate={vi.fn()} initialParcel={named.get('parcel') || ''} initialAddress={named.get('address') || ''} />;
  }
  const show = async () => {
    mockApi.mockReset();
    serveApi(mockApi, routes);
    render(<ToastProvider><Workspace /></ToastProvider>);
    await settle();
  };
  const heading = () => screen.queryByRole('heading', { level: 2, name: '1 Elm St' });
  const profile = '/app/properties?parcel=P-1&address=1+Elm+St';
  afterEach(() => goTo('/'));

  itHasAnAddress({
    base: profile, edit: 'parcel-1', show, form: 'Owner Name',
    press: async () => fireEvent.click(await screen.findByRole('button', { name: 'Edit Property' })),
  });

  it('is in the address bar once opened, is loaded once, and Back leaves it', async () => {
    goTo('/app/properties');
    await show();
    fireEvent.click(screen.getByRole('button', { name: /Browse Saved Parcels/ }));
    fireEvent.click(screen.getByRole('button', { name: '1 Elm St' }));
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(addressNow()).toBe(profile);
    expect(mockApi.mock.calls.filter(([path]) => path.includes('/profile?'))).toHaveLength(1);
    backTo('/app/properties');
    await waitFor(() => expect(heading()).toBeNull());
    expect(screen.getByLabelText('Parcel ID')).toHaveValue('');
    backTo(profile);
    await waitFor(() => expect(heading()).toBeInTheDocument());
  });
});
