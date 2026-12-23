-- A city of about 40,000 people after ten years: what search, the staff bell and My Account look through.
INSERT INTO users (username, email, email_verified, password_hash, role, is_default_password)
SELECT 'resident' || n, 'resident' || n || '@example.com', true, (SELECT password_hash FROM users WHERE username = 'admin'), 'applicant', false
FROM generate_series(1, 5000) n;

INSERT INTO permits (permit_number, applicant_user_id, applicant_username, applicant_name, applicant_email, property_address,
                     permit_type_name, project_description, status, created_at)
SELECT 'BP-' || n, u.id, u.username, 'Resident ' || n, u.email, n % 900 || ' Elm Street', 'Building Permit',
       'New roof and water heater for house ' || n,
       (ARRAY['issued', 'closed', 'closed', 'closed', 'closed', 'closed', 'closed', 'expired', 'denied', 'withdrawn'])[1 + n % 10],
       now() - n * interval '4 hours'
FROM generate_series(1, 20000) n
-- The first resident, who opens My Account in the test, is a contractor with 200 permits.
JOIN users u ON u.username = 'resident' || CASE WHEN n % 100 = 0 THEN 1 ELSE 2 + n % 4999 END;
UPDATE permits SET status = 'submitted' WHERE id % 100 = 7;

INSERT INTO complaints (complaint_number, complainant_name, subject_property_address, conduct_description, status, created_at)
SELECT 'CMP-' || n, 'Resident ' || n, n % 900 || ' Oak Avenue', 'Water standing in the street near number ' || n,
       CASE WHEN n % 100 = 0 THEN 'submitted' ELSE 'resolved' END, now() - n * interval '8 hours'
FROM generate_series(1, 10000) n;

INSERT INTO municipal_bills (reference_number, bill_type, account_number, payer_name, payer_email, description, due_date,
                             payment_status, amount_due_cents, created_at)
SELECT 'UTL-' || n, 'utility', 'A-' || n % 5000, 'Resident ' || n % 5000, 'resident' || n % 5000 || '@example.com', 'Water and sewer',
       to_char(now() - n * interval '2 hours', 'YYYY-MM-DD'), CASE WHEN n % 20 = 0 THEN 'unpaid' ELSE 'paid' END, 6000 + n % 4000,
       now() - n * interval '2 hours'
FROM generate_series(1, 40000) n;

INSERT INTO agendas (title, body, meeting_date, status, finalized_at)
SELECT 'Regular Meeting ' || n, 'City Council', current_date - n * 7, 'Finalized Agendas', now() - n * interval '7 days'
FROM generate_series(1, 500) n;
INSERT INTO agenda_items (agenda_id, position, section, title, description)
SELECT a.id, n, 'New Business', 'Item ' || n || ': water main contract', repeat('The council will consider the contract and its budget. ', 20)
FROM agendas a, generate_series(1, 15) n;

INSERT INTO calendar_events (title, event_date, location, description)
SELECT 'Community event ' || n, current_date + n % 700 - 600, 'City Park', repeat('Music, food and games for everyone. ', 5)
FROM generate_series(1, 2000) n;

INSERT INTO city_notices (title, category, summary, body, publish_at, is_published)
SELECT 'Notice ' || n, 'news', 'Water service work on street ' || n, repeat('Crews will work on the water main this week. ', 30),
       now() - n * interval '2 days', true
FROM generate_series(1, 1500) n;

INSERT INTO repository_documents (title, category, notes, is_public)
SELECT 'Contract ' || n || ' for water service', 'contract', repeat('Terms and renewal. ', 10), true FROM generate_series(1, 3000) n;

INSERT INTO code_chapters (code_prefix, title) SELECT 'T' || n, 'Title ' || n FROM generate_series(1, 20) n;
INSERT INTO code_sections (chapter_id, section_number, title, body)
SELECT c.id, c.code_prefix || '-' || n, 'Section ' || n || ' on water and streets', repeat('No person shall obstruct a street or a water main. ', 40)
FROM code_chapters c, generate_series(1, 75) n;
ANALYZE;
