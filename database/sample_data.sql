-- Demo data (safe to run more than once). Fictional people and values.
-- Default demo accounts (PBKDF2-HMAC-SHA256 hashed passwords):
--   admin   / admin123   (Admin)
--   manager / manager123 (Farm Manager)
--   worker  / worker123  (Worker)
--   viewer  / viewer123  (Viewer)

INSERT INTO users (username, full_name, phone, email, location, user_role, password_hash, is_active) VALUES
 ('admin',   'Ishiaka Kamara', '+23278123456', 'ishiaka.kamara@greengrow.com', 'Kambia, Sierra Leone',   'Admin',
  'pbkdf2_sha256$200000$a1b2c3d4e5f60718293a4b5c6d7e8f90$247b12d210dc9b06a97506a4c7afde7e79c0edf7cde74752880970d11e6be10e', TRUE),
 ('manager', 'Mohamed Bangura', '+23277222222', 'manager@greengrow.com',        'Freetown, Sierra Leone', 'Farm Manager',
  'pbkdf2_sha256$200000$b2c3d4e5f60718293a4b5c6d7e8f90a1$1437f2921c046ccbdd2955ac9044f9c79d1e5d4405c7e4331f639577697a068b', TRUE),
 ('worker',  'Aminata Sesay',   '+23276111111', 'aminata.sesay@greengrow.com',  'Port Loko, Sierra Leone','Worker',
  'pbkdf2_sha256$200000$c3d4e5f60718293a4b5c6d7e8f90a1b2$a0db1f84b9502d1f135ddff51e8bec355b952857b75262b354638241a46556f7', TRUE),
 ('viewer',  'Fatmata Koroma',  '+23279987654', 'viewer@greengrow.com',         'Bo, Sierra Leone',       'Viewer',
  'pbkdf2_sha256$200000$d4e5f60718293a4b5c6d7e8f90a1b2c3$6a88f19d51b05b29998eb0f3af0177ef074e3f59488c302736d11faf60cf1f8d', TRUE)
ON CONFLICT (username) DO NOTHING;

INSERT INTO app_settings (setting_key, setting_value) VALUES
 ('farm_name',            'GreenGrow Farm'),
 ('farm_location',        'Kambia, Sierra Leone'),
 ('farm_size_ha',         '10'),
 ('contact_email',        'info@greengrow.com'),
 ('language',             'English'),
 ('timezone',             'GMT +0:00'),
 ('date_format',          'YYYY-MM-DD'),
 ('time_format',          '12 Hour'),
 ('currency',             'USD ($)'),
 ('theme',                'Light Mode'),
 ('notif_tasks',          'true'),
 ('notif_harvest',        'true'),
 ('notif_climate',        'true'),
 ('notif_low_stock',      'true'),
 ('notif_system_updates', 'true')
ON CONFLICT (setting_key) DO NOTHING;

DO $$
BEGIN
IF (SELECT COUNT(*) FROM crops) = 0 AND (SELECT COUNT(*) FROM greenhouses) = 0 THEN

INSERT INTO farmers (full_name, phone, email, farm_name, location) VALUES
 ('John Kamara',    '+23276123456', 'john.kamara@example.org',    'GreenGrow Valley',  'Kambia'),
 ('Mary Johnson',   '+23277765432', 'mary.johnson@example.org',   'Port Loko Organics','Port Loko'),
 ('David Conteh',   '+23278876543', 'david.conteh@example.org',   'Bo Sunrise Farm',   'Bo'),
 ('Fatmata Koroma', '+23279987654', 'fatmata.koroma@example.org', 'Kenema Greens',     'Kenema'),
 ('Alhaji Turay',   '+23274567890', 'alhaji.turay@example.org',   'Makeni Harvests',   'Makeni');

INSERT INTO workers (full_name, phone, email, job_title, daily_wage, status) VALUES
 ('Aminata Sesay',   '+23276111111', 'aminata@greengrow.com',  'Irrigation Technician', 14.00, 'Active'),
 ('Mohamed Bangura', '+23277222222', 'mohamed@greengrow.com',  'Greenhouse Tech',       16.50, 'Active'),
 ('Fatmata Kamara',  '+23278333333', 'fatmata@greengrow.com',  'Field Worker',          11.00, 'Active'),
 ('David Smith',     '+23278345678', 'david@greengrow.com',    'Greenhouse Tech',       15.00, 'Active'),
 ('Sarah Wilson',    '+23279456789', 'sarah@greengrow.com',    'Field Worker',          11.50, 'On leave'),
 ('James Brown',     '+23270567890', 'james@greengrow.com',    'Technician',            17.00, 'Active');

INSERT INTO greenhouses (code, name, area_sqm, status, crop_focus) VALUES
 ('GH-01', 'Greenhouse 01', 450, 'Active',      'Tomatoes'),
 ('GH-02', 'Greenhouse 02', 420, 'Active',      'Cucumbers'),
 ('GH-03', 'Greenhouse 03', 380, 'Preparing',   'Bell Peppers');

INSERT INTO farm_fields (code, name, area_sqm, status, soil_type) VALUES
 ('Field-01', 'North Field',   10000, 'Active',    'Loam'),
 ('Field-02', 'River Field',    8000, 'Active',    'Sandy'),
 ('Field-03', 'Valley Field',   7000, 'Active',    'Clay'),
 ('Field-04', 'East Terrace',   9000, 'Preparing', 'Loam'),
 ('Field-05', 'Rest Field',     8000, 'Fallow',    'Silt');

INSERT INTO crops (name, variety, location, planted_on, expected_harvest, stage, health, expected_yield_kg) VALUES
 ('Tomatoes',     'Roma VF',          'GH-01',    CURRENT_DATE - 75, CURRENT_DATE + 15, 'Fruiting',      'Healthy', 2400),
 ('Onions',       'Red Creole',       'Field-01', CURRENT_DATE - 68, CURRENT_DATE + 18, 'Fruiting',      'Healthy', 1950),
 ('Bell Peppers', 'California Wonder','GH-03',    CURRENT_DATE - 55, CURRENT_DATE + 25, 'Flowering',     'Growing', 1100),
 ('Cucumbers',    'English Cucumber', 'GH-02',    CURRENT_DATE - 48, CURRENT_DATE + 22, 'Fruiting',      'Healthy', 1900),
 ('Lettuce',      'Butterhead',       'Field-02', CURRENT_DATE - 30, CURRENT_DATE + 12, 'Harvest-ready', 'Healthy',  750),
 ('Spinach',      'Savoy',            'Field-01', CURRENT_DATE - 42, CURRENT_DATE + 10, 'Growing',       'Good',     520);

INSERT INTO harvests (crop_id, harvested_on, quantity_kg, price_per_kg, grade) VALUES
 ((SELECT id FROM crops WHERE name='Tomatoes'),     CURRENT_DATE - 6,  2350, 1.35, 'A'),
 ((SELECT id FROM crops WHERE name='Onions'),       CURRENT_DATE - 5,  1450, 1.15, 'A'),
 ((SELECT id FROM crops WHERE name='Cucumbers'),    CURRENT_DATE - 4,  1820, 0.95, 'A'),
 ((SELECT id FROM crops WHERE name='Bell Peppers'), CURRENT_DATE - 3,   980, 1.65, 'B'),
 ((SELECT id FROM crops WHERE name='Lettuce'),      CURRENT_DATE - 2,   650, 0.90, 'A'),
 ((SELECT id FROM crops WHERE name='Spinach'),      CURRENT_DATE - 1,   420, 1.10, 'A');

INSERT INTO tasks (title, category, location, due_date, status, worker_id) VALUES
 ('Irrigation - GH-01 (Tomatoes)',       'Irrigation',    'GH-01',    CURRENT_DATE,     'Pending',   (SELECT id FROM workers WHERE full_name='Aminata Sesay')),
 ('Fertilization - GH-02 (Cucumbers)',   'Fertilization', 'GH-02',    CURRENT_DATE,     'Pending',   (SELECT id FROM workers WHERE full_name='Mohamed Bangura')),
 ('Pest Inspection - Field-01',          'Pest control',  'Field-01', CURRENT_DATE,     'Pending',   (SELECT id FROM workers WHERE full_name='Aminata Sesay')),
 ('Greenhouse Cleaning - GH-03',         'Cleaning',      'GH-03',    CURRENT_DATE,     'Pending',   (SELECT id FROM workers WHERE full_name='Fatmata Kamara')),
 ('Harvest - Lettuce (Field-02)',        'Harvest',       'Field-02', CURRENT_DATE + 1, 'Scheduled', (SELECT id FROM workers WHERE full_name='Fatmata Kamara')),
 ('Drip Valve Check - GH-01',            'Inspection',    'GH-01',    CURRENT_DATE - 1, 'Done',      (SELECT id FROM workers WHERE full_name='James Brown'));

INSERT INTO expenses (description, category, amount, spent_on) VALUES
 ('Tomato & Onion Seed Packs', 'Seeds',      850.00, CURRENT_DATE - 25),
 ('NPK Fertilizer (200 kg)',   'Fertilizer', 620.00, CURRENT_DATE - 18),
 ('Seasonal Field Labour',     'Labour',    1150.00, CURRENT_DATE - 12),
 ('Drip Irrigation Equipment', 'Equipment',  650.00, CURRENT_DATE - 7),
 ('Organic Pesticide Spray',   'Pesticides', 340.00, CURRENT_DATE - 4),
 ('Solar Pump Maintenance',    'Utilities',  280.00, CURRENT_DATE - 2);

INSERT INTO climate_readings (greenhouse_id, recorded_at, temperature_c, humidity_pct, co2_ppm, light_lux, soil_moisture_pct, ph, ec_ms_cm)
SELECT (SELECT id FROM greenhouses WHERE code='GH-01'),
       date_trunc('hour', now()) - (g * INTERVAL '2 hours'),
       ROUND((24.5 + 2.5 * SIN(g::float8 / 2))::numeric, 1),
       ROUND((68 + 6 * COS(g::float8 / 2))::numeric, 0),
       720, 15200, 72, 6.1, 2.1
FROM generate_series(0, 11) AS g;

END IF;

IF (SELECT COUNT(*) FROM inventory_items) = 0 THEN
INSERT INTO inventory_items (name, category, unit, quantity, reorder_level, unit_cost, status, expiry_date) VALUES
 ('Tomato Seeds (Roma VF)',  'Seeds',         'Pack',  50,  20,  18.50, 'In Stock',     CURRENT_DATE + 365),
 ('NPK Fertilizer 15-15-15', 'Fertilizers',   'Kg',   200,  50,   4.20, 'In Stock',     CURRENT_DATE + 300),
 ('Pesticide Spray (Neem)',  'Pesticides',    'Litre',  8,  10,  24.00, 'Low Stock',    CURRENT_DATE + 180),
 ('Steel Hand Hoe',          'Tools',         'Piece', 15,   5,  14.00, 'In Stock',     NULL),
 ('Watering Can (10L)',      'Equipment',     'Piece', 10,   5,  19.50, 'In Stock',     NULL),
 ('Organic Compost Bags',    'Fertilizers',   'Bag',    4,  10,  12.00, 'Low Stock',    CURRENT_DATE + 120),
 ('Onion Seed Packs',        'Seeds',         'Pack',  32,  15,  14.00, 'Reserved',     CURRENT_DATE + 240),
 ('Greenhouse Shade Net',    'Farm Supplies', 'Roll',   6,   2,  85.00, 'In Stock',     NULL),
 ('Fungicide Concentrate',   'Pesticides',    'Litre',  2,   5,  29.00, 'Expired',      CURRENT_DATE - 10);
END IF;

IF (SELECT COUNT(*) FROM calendar_events) = 0 THEN
INSERT INTO calendar_events (title, category, location, event_date, event_time, priority, status, notes) VALUES
 ('Planting Tomatoes',      'Farming Task', 'GH-01',       CURRENT_DATE - 12, '08:00 AM', 'Medium', 'Completed', 'Transplant healthy seedlings'),
 ('Fertilizer Application', 'Farming Task', 'Field-01',    CURRENT_DATE - 8,  '09:00 AM', 'Medium', 'Completed', 'Apply balanced NPK'),
 ('Irrigation Check',       'Maintenance',  'GH-01',       CURRENT_DATE - 5,  '10:30 AM', 'Low',    'Completed', 'Inspect drip emitters'),
 ('Field Inspection',       'Inspection',   'Field-01',    CURRENT_DATE - 2,  '02:00 PM', 'Medium', 'Overdue',   'Check soil moisture and weeds'),
 ('Training Session',       'Training',     'Farm Office', CURRENT_DATE,      '09:00 AM', 'High',   'Upcoming',  'Farm Management & Safety Training'),
 ('Update Inventory',       'Farming Task', 'Store Room',  CURRENT_DATE,      '04:00 PM', 'Low',    'Upcoming',  'Reconcile fertilizer stock'),
 ('Harvest Peppers',        'Harvest',      'Field-02',    CURRENT_DATE + 2,  '07:30 AM', 'Medium', 'Upcoming',  'Grade A selection for market'),
 ('Farm Meeting',           'Meeting',      'Main Office', CURRENT_DATE + 5,  '11:00 AM', 'Low',    'Upcoming',  'Monthly yield & budget review'),
 ('Irrigation Maintenance', 'Maintenance',  'GH-02',       CURRENT_DATE + 7,  '09:30 AM', 'Medium', 'Upcoming',  'Flush filters and check pressure'),
 ('Planting Cucumbers',     'Farming Task', 'GH-02',       CURRENT_DATE + 10, '08:00 AM', 'Low',    'Upcoming',  'Next rotation batch'),
 ('Inventory Audit',        'Inspection',   'Store Room',  CURRENT_DATE + 14, '03:00 PM', 'Medium', 'Upcoming',  'Check expiry dates and reorder levels');
END IF;

-- Worker / Farmer details, attendance and daily activity & performance (demo data, only when still empty)
IF (SELECT COUNT(*) FROM workers WHERE hire_date IS NULL) > 0 THEN
UPDATE workers SET hire_date = CURRENT_DATE - 900, employment_type = 'Full-time', address = 'Kambia Town',
       emergency_contact = 'Family contact +23276000001', skills = 'Drip irrigation, pump maintenance' WHERE full_name = 'Aminata Sesay';
UPDATE workers SET hire_date = CURRENT_DATE - 700, employment_type = 'Full-time', address = 'Rokupr',
       emergency_contact = 'Family contact +23277000002', skills = 'Greenhouse climate control, fertigation' WHERE full_name = 'Mohamed Bangura';
UPDATE workers SET hire_date = CURRENT_DATE - 400, employment_type = 'Full-time', address = 'Kambia Town',
       emergency_contact = 'Family contact +23278000003', skills = 'Planting, weeding, harvesting' WHERE full_name = 'Fatmata Kamara';
UPDATE workers SET hire_date = CURRENT_DATE - 300, employment_type = 'Part-time', address = 'Mambolo',
       emergency_contact = 'Family contact +23278000004', skills = 'Pruning, pest scouting' WHERE full_name = 'David Smith';
UPDATE workers SET hire_date = CURRENT_DATE - 200, employment_type = 'Seasonal', address = 'Port Loko',
       emergency_contact = 'Family contact +23279000005', skills = 'Seedbed preparation' WHERE full_name = 'Sarah Wilson';
UPDATE workers SET hire_date = CURRENT_DATE - 1200, employment_type = 'Full-time', address = 'Kambia Town',
       emergency_contact = 'Family contact +23270000006', skills = 'Equipment repair, electrical' WHERE full_name = 'James Brown';
END IF;

IF (SELECT COUNT(*) FROM farmers WHERE registered_on IS NULL) > 0 THEN
UPDATE farmers SET farm_size_ha = 6.5, main_crops = 'Tomatoes, Peppers',  registered_on = CURRENT_DATE - 800 WHERE full_name = 'John Kamara';
UPDATE farmers SET farm_size_ha = 4.0, main_crops = 'Cucumbers, Lettuce', registered_on = CURRENT_DATE - 600 WHERE full_name = 'Mary Johnson';
UPDATE farmers SET farm_size_ha = 8.2, main_crops = 'Onions, Spinach',    registered_on = CURRENT_DATE - 500 WHERE full_name = 'David Conteh';
UPDATE farmers SET farm_size_ha = 3.1, main_crops = 'Bell Peppers',       registered_on = CURRENT_DATE - 300 WHERE full_name = 'Fatmata Koroma';
UPDATE farmers SET farm_size_ha = 5.4, main_crops = 'Tomatoes, Onions',   registered_on = CURRENT_DATE - 100 WHERE full_name = 'Alhaji Turay';
END IF;

IF (SELECT COUNT(*) FROM attendance_records) = 0 AND (SELECT COUNT(*) FROM workers) > 0 THEN
INSERT INTO attendance_records (worker_id, work_date, status, check_in, check_out, hours_worked, notes)
SELECT w.id, d.day,
       st.status,
       CASE st.status WHEN 'Present' THEN '07:00' WHEN 'Late' THEN '07:45' WHEN 'Half day' THEN '07:00' END,
       CASE st.status WHEN 'Present' THEN '15:30' WHEN 'Late' THEN '15:30' WHEN 'Half day' THEN '11:00' END,
       CASE st.status WHEN 'Present' THEN 8.5 WHEN 'Late' THEN 7.75 WHEN 'Half day' THEN 4 ELSE 0 END,
       CASE st.status WHEN 'Late' THEN 'Transport delay' WHEN 'Absent' THEN 'No notice given' WHEN 'On leave' THEN 'Approved leave' END
FROM workers w
CROSS JOIN (SELECT (CURRENT_DATE - g) AS day, g AS n FROM generate_series(0, 13) g) d
CROSS JOIN LATERAL (SELECT CASE
        WHEN w.status = 'On leave'          THEN 'On leave'
        WHEN (w.id + d.n) % 13 = 0          THEN 'Absent'
        WHEN (w.id + d.n) % 7  = 0          THEN 'Late'
        WHEN (w.id + d.n) % 11 = 0          THEN 'Half day'
        ELSE 'Present' END AS status) st
WHERE EXTRACT(DOW FROM d.day) <> 0;

INSERT INTO activity_logs (worker_id, log_date, activity, category, location, hours_spent, target_units, units_completed,
                           unit, progress_pct, rating, work_completed, remarks)
SELECT a.worker_id, a.work_date,
       CASE w.job_title WHEN 'Irrigation Technician' THEN 'Drip irrigation round'
                        WHEN 'Greenhouse Tech'       THEN 'Greenhouse crop care'
                        WHEN 'Field Worker'          THEN 'Bed preparation and weeding'
                        ELSE 'Equipment check and repairs' END,
       CASE w.job_title WHEN 'Irrigation Technician' THEN 'Irrigation'
                        WHEN 'Greenhouse Tech'       THEN 'Inspection'
                        WHEN 'Field Worker'          THEN 'Planting'
                        ELSE 'Other' END,
       CASE w.job_title WHEN 'Irrigation Technician' THEN 'GH-01'
                        WHEN 'Greenhouse Tech'       THEN 'GH-02'
                        WHEN 'Field Worker'          THEN 'Field-01'
                        ELSE 'Store Room' END,
       GREATEST(a.hours_worked - 0.5, 0), 30, v.done, 'units', LEAST(100, ROUND(v.done / 30.0 * 100)::int),
       CASE WHEN v.done >= 33 THEN 'Excellent' WHEN v.done >= 29 THEN 'Good'
            WHEN v.done >= 25 THEN 'Satisfactory' ELSE 'Needs improvement' END,
       'Completed ' || v.done || ' of 30 planned units',
       CASE WHEN a.status = 'Late' THEN 'Started late' END
FROM attendance_records a
JOIN workers w ON w.id = a.worker_id
CROSS JOIN LATERAL (SELECT (22 + ((a.worker_id * 5 + EXTRACT(DOY FROM a.work_date)::int * 3) % 14))::numeric AS done) v
WHERE a.status IN ('Present', 'Late');

-- two logs linked to existing tasks (shows task progress)
INSERT INTO activity_logs (worker_id, log_date, activity, category, location, task_id, hours_spent, target_units, units_completed,
                           unit, progress_pct, rating, work_completed)
SELECT t.worker_id, CURRENT_DATE, 'Started: ' || t.title, t.category, t.location, t.id, 3, 4, 2, 'zones', 50, 'Good',
       'Half of the zones irrigated'
FROM tasks t WHERE t.title = 'Irrigation - GH-01 (Tomatoes)' AND t.worker_id IS NOT NULL;
INSERT INTO activity_logs (worker_id, log_date, activity, category, location, task_id, hours_spent, target_units, units_completed,
                           unit, progress_pct, rating, work_completed)
SELECT t.worker_id, CURRENT_DATE - 1, t.title, t.category, t.location, t.id, 2, 6, 6, 'valves', 100, 'Excellent',
       'All valves checked and cleaned'
FROM tasks t WHERE t.title = 'Drip Valve Check - GH-01' AND t.worker_id IS NOT NULL;

-- farmers: farm visits / field work
INSERT INTO attendance_records (farmer_id, work_date, status, check_in, check_out, hours_worked)
SELECT f.id, d.day, 'Present', '08:00', '13:00', 5
FROM farmers f
CROSS JOIN (SELECT (CURRENT_DATE - g) AS day, g AS n FROM generate_series(0, 13) g) d
WHERE (f.id + d.n) % 4 = 0 AND EXTRACT(DOW FROM d.day) <> 0;

INSERT INTO activity_logs (farmer_id, log_date, activity, category, location, hours_spent, target_units, units_completed,
                           unit, progress_pct, rating, work_completed)
SELECT a.farmer_id, a.work_date, 'Crop scouting and field inspection', 'Farm visit', f.farm_name, 5, 4,
       (3 + ((a.farmer_id + EXTRACT(DOY FROM a.work_date)::int) % 3))::numeric, 'plots',
       LEAST(100, ROUND((3 + ((a.farmer_id + EXTRACT(DOY FROM a.work_date)::int) % 3)) / 4.0 * 100)::int),
       CASE WHEN (a.farmer_id + EXTRACT(DOY FROM a.work_date)::int) % 3 = 2 THEN 'Excellent' ELSE 'Good' END,
       'Inspected plots and recorded crop condition'
FROM attendance_records a JOIN farmers f ON f.id = a.farmer_id
WHERE a.farmer_id IS NOT NULL;
END IF;

END $$;
