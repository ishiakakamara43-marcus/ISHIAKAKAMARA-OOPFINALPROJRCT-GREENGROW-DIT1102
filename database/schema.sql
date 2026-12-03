-- GreenGrow PostgreSQL schema (safe to run more than once)
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(60)  NOT NULL UNIQUE,
    full_name     VARCHAR(120) NOT NULL,
    phone         VARCHAR(30),
    email         VARCHAR(120) UNIQUE,
    location      VARCHAR(120) DEFAULT 'Kambia, Sierra Leone',
    user_role     VARCHAR(30)  NOT NULL DEFAULT 'Worker'
                  CHECK (user_role IN ('Admin','Farm Manager','Worker','Viewer')),
    password_hash VARCHAR(256) NOT NULL,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    last_login    TIMESTAMP
);

CREATE TABLE IF NOT EXISTS farmers (
    id        SERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    phone     VARCHAR(30),
    email     VARCHAR(120),
    farm_name VARCHAR(120) NOT NULL,
    location  VARCHAR(120) NOT NULL
);

CREATE TABLE IF NOT EXISTS workers (
    id         SERIAL PRIMARY KEY,
    full_name  VARCHAR(120) NOT NULL,
    phone      VARCHAR(30),
    email      VARCHAR(120),
    job_title  VARCHAR(80) NOT NULL,
    daily_wage NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (daily_wage >= 0),
    status     VARCHAR(20) NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','On leave'))
);

CREATE TABLE IF NOT EXISTS greenhouses (
    id         SERIAL PRIMARY KEY,
    code       VARCHAR(20) NOT NULL UNIQUE,
    name       VARCHAR(120) NOT NULL,
    area_sqm   NUMERIC(10,2) NOT NULL CHECK (area_sqm > 0),
    status     VARCHAR(20) NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Preparing','Maintenance')),
    crop_focus VARCHAR(80)
);

CREATE TABLE IF NOT EXISTS farm_fields (
    id        SERIAL PRIMARY KEY,
    code      VARCHAR(20) NOT NULL UNIQUE,
    name      VARCHAR(120) NOT NULL,
    area_sqm  NUMERIC(10,2) NOT NULL CHECK (area_sqm > 0),
    status    VARCHAR(20) NOT NULL DEFAULT 'Active' CHECK (status IN ('Active','Fallow','Preparing')),
    soil_type VARCHAR(20) NOT NULL DEFAULT 'Loam' CHECK (soil_type IN ('Loam','Clay','Sandy','Silt'))
);

CREATE TABLE IF NOT EXISTS crops (
    id                SERIAL PRIMARY KEY,
    name              VARCHAR(80) NOT NULL,
    variety           VARCHAR(80),
    location          VARCHAR(40) NOT NULL,
    planted_on        DATE NOT NULL,
    expected_harvest  DATE NOT NULL,
    stage             VARCHAR(20) NOT NULL DEFAULT 'Growing',
    health            VARCHAR(20) NOT NULL DEFAULT 'Healthy',
    expected_yield_kg NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (expected_yield_kg >= 0),
    CHECK (expected_harvest >= planted_on),
    CHECK (stage IN ('Seedling','Growing','Flowering','Fruiting','Harvest-ready','Harvested')),
    CHECK (health IN ('Healthy','Good','Growing','Needs attention','At risk'))
);

CREATE TABLE IF NOT EXISTS tasks (
    id        SERIAL PRIMARY KEY,
    title     VARCHAR(160) NOT NULL,
    category  VARCHAR(30) NOT NULL DEFAULT 'Other',
    location  VARCHAR(60) NOT NULL,
    due_date  DATE NOT NULL,
    status    VARCHAR(20) NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending','Scheduled','Done')),
    worker_id INTEGER REFERENCES workers(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS harvests (
    id           SERIAL PRIMARY KEY,
    crop_id      INTEGER NOT NULL REFERENCES crops(id) ON DELETE CASCADE,
    harvested_on DATE NOT NULL,
    quantity_kg  NUMERIC(10,2) NOT NULL CHECK (quantity_kg >= 0),
    price_per_kg NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (price_per_kg >= 0),
    grade        CHAR(1) NOT NULL DEFAULT 'A' CHECK (grade IN ('A','B','C'))
);

CREATE TABLE IF NOT EXISTS expenses (
    id          SERIAL PRIMARY KEY,
    description VARCHAR(160) NOT NULL,
    category    VARCHAR(30) NOT NULL DEFAULT 'Other',
    amount      NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    spent_on    DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS climate_readings (
    id                SERIAL PRIMARY KEY,
    greenhouse_id     INTEGER NOT NULL REFERENCES greenhouses(id) ON DELETE CASCADE,
    recorded_at       TIMESTAMP NOT NULL,
    temperature_c     NUMERIC(5,2) NOT NULL,
    humidity_pct      NUMERIC(5,2) NOT NULL CHECK (humidity_pct BETWEEN 0 AND 100),
    co2_ppm           NUMERIC(8,2) NOT NULL DEFAULT 400 CHECK (co2_ppm >= 0),
    light_lux         NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (light_lux >= 0),
    soil_moisture_pct NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (soil_moisture_pct BETWEEN 0 AND 100),
    ph                NUMERIC(4,2) NOT NULL DEFAULT 6.5 CHECK (ph BETWEEN 0 AND 14),
    ec_ms_cm          NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (ec_ms_cm >= 0)
);

CREATE TABLE IF NOT EXISTS inventory_items (
    id            SERIAL PRIMARY KEY,
    name          VARCHAR(120) NOT NULL,
    category      VARCHAR(40)  NOT NULL DEFAULT 'Farm Supplies'
                  CHECK (category IN ('Seeds','Fertilizers','Pesticides','Tools','Equipment','Farm Supplies','Other')),
    unit          VARCHAR(30)  NOT NULL DEFAULT 'Piece',
    quantity      NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    reorder_level NUMERIC(10,2) NOT NULL DEFAULT 5 CHECK (reorder_level >= 0),
    unit_cost     NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
    status        VARCHAR(20)  NOT NULL DEFAULT 'In Stock'
                  CHECK (status IN ('In Stock','Low Stock','Out of Stock','Reserved','Expired')),
    expiry_date   DATE
);

CREATE TABLE IF NOT EXISTS calendar_events (
    id         SERIAL PRIMARY KEY,
    title      VARCHAR(160) NOT NULL,
    category   VARCHAR(30)  NOT NULL DEFAULT 'Farming Task'
               CHECK (category IN ('Farming Task','Harvest','Maintenance','Training','Meeting','Inspection','Other')),
    location   VARCHAR(80),
    event_date DATE         NOT NULL,
    event_time VARCHAR(20)  DEFAULT '09:00',
    priority   VARCHAR(15)  NOT NULL DEFAULT 'Medium'
               CHECK (priority IN ('High','Medium','Low')),
    status     VARCHAR(20)  NOT NULL DEFAULT 'Upcoming'
               CHECK (status IN ('Upcoming','Completed','Overdue','Cancelled')),
    notes      VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key   VARCHAR(80) PRIMARY KEY,
    setting_value VARCHAR(255) NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_users_username   ON users(username);
CREATE INDEX IF NOT EXISTS idx_tasks_due        ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_harvest_crop     ON harvests(crop_id);
CREATE INDEX IF NOT EXISTS idx_climate_time     ON climate_readings(greenhouse_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_inventory_cat    ON inventory_items(category);
CREATE INDEX IF NOT EXISTS idx_calendar_date    ON calendar_events(event_date);

-- Activity & audit trail / notifications: who did what and when (Admin reads everyone's; users read their own)
CREATE TABLE IF NOT EXISTS audit_log (
    id             SERIAL PRIMARY KEY,
    occurred_at    TIMESTAMP    NOT NULL DEFAULT NOW(),
    actor_username VARCHAR(60)  NOT NULL,
    actor_role     VARCHAR(30)  NOT NULL,
    action         VARCHAR(20)  NOT NULL,
    entity_type    VARCHAR(60),
    record_id      INTEGER,
    record_label   VARCHAR(300),
    details        TEXT
);
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS is_read BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS idx_audit_log_time ON audit_log(occurred_at DESC);

-- Worker / Farmer details, attendance and daily activity & performance records
ALTER TABLE workers ADD COLUMN IF NOT EXISTS hire_date         DATE;
ALTER TABLE workers ADD COLUMN IF NOT EXISTS employment_type   VARCHAR(20) NOT NULL DEFAULT 'Full-time';
ALTER TABLE workers ADD COLUMN IF NOT EXISTS address           VARCHAR(200);
ALTER TABLE workers ADD COLUMN IF NOT EXISTS emergency_contact VARCHAR(120);
ALTER TABLE workers ADD COLUMN IF NOT EXISTS skills            VARCHAR(200);

ALTER TABLE farmers ADD COLUMN IF NOT EXISTS farm_size_ha  NUMERIC(10,2) DEFAULT 0;
ALTER TABLE farmers ADD COLUMN IF NOT EXISTS main_crops    VARCHAR(200);
ALTER TABLE farmers ADD COLUMN IF NOT EXISTS registered_on DATE;
ALTER TABLE farmers ADD COLUMN IF NOT EXISTS notes         VARCHAR(255);

CREATE TABLE IF NOT EXISTS attendance_records (
    id           SERIAL PRIMARY KEY,
    worker_id    INTEGER REFERENCES workers(id) ON DELETE CASCADE,
    farmer_id    INTEGER REFERENCES farmers(id) ON DELETE CASCADE,
    work_date    DATE NOT NULL,
    status       VARCHAR(20) NOT NULL DEFAULT 'Present'
                 CHECK (status IN ('Present','Late','Half day','Absent','On leave')),
    check_in     VARCHAR(5),
    check_out    VARCHAR(5),
    hours_worked NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (hours_worked BETWEEN 0 AND 24),
    notes        VARCHAR(255),
    CHECK ((worker_id IS NULL) <> (farmer_id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_worker_day ON attendance_records(worker_id, work_date) WHERE worker_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_farmer_day ON attendance_records(farmer_id, work_date) WHERE farmer_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS activity_logs (
    id              SERIAL PRIMARY KEY,
    worker_id       INTEGER REFERENCES workers(id) ON DELETE CASCADE,
    farmer_id       INTEGER REFERENCES farmers(id) ON DELETE CASCADE,
    log_date        DATE NOT NULL,
    activity        VARCHAR(160) NOT NULL,
    category        VARCHAR(30)  NOT NULL DEFAULT 'Other',
    location        VARCHAR(80),
    task_id         INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    hours_spent     NUMERIC(5,2)  NOT NULL DEFAULT 0 CHECK (hours_spent BETWEEN 0 AND 24),
    target_units    NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (target_units >= 0),
    units_completed NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (units_completed >= 0),
    unit            VARCHAR(30)   DEFAULT 'units',
    progress_pct    INTEGER NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
    rating          VARCHAR(20) NOT NULL DEFAULT 'Not rated'
                    CHECK (rating IN ('Not rated','Poor','Needs improvement','Satisfactory','Good','Excellent')),
    work_completed  VARCHAR(500),
    remarks         VARCHAR(255),
    CHECK ((worker_id IS NULL) <> (farmer_id IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance_records(work_date);
CREATE INDEX IF NOT EXISTS idx_activity_date   ON activity_logs(log_date);

-- Message queue for Notify Workers / Notify Farmers: messages are saved here first, then delivered and retried
CREATE TABLE IF NOT EXISTS message_queue (
    id              SERIAL PRIMARY KEY,
    created_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    created_by      VARCHAR(60),
    audience        VARCHAR(30),
    person_id       INTEGER,
    recipient_name  VARCHAR(160) NOT NULL,
    channel         VARCHAR(20)  NOT NULL CHECK (channel IN ('Email','WhatsApp')),
    target          VARCHAR(254) NOT NULL,
    subject         VARCHAR(300),
    body            TEXT         NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending','Sending','Sent','Failed')),
    attempts        INTEGER      NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMP    NOT NULL DEFAULT NOW(),
    last_attempt_at TIMESTAMP,
    sent_at         TIMESTAMP,
    last_error      TEXT
);
CREATE INDEX IF NOT EXISTS idx_message_queue_due ON message_queue(status, next_attempt_at);

-- Notification bell: what each user has read, kept or deleted
CREATE TABLE IF NOT EXISTS alert_states (
    username   VARCHAR(60)  NOT NULL,
    alert_key  VARCHAR(120) NOT NULL,
    state      VARCHAR(10)  NOT NULL CHECK (state IN ('read','kept','deleted')),
    updated_at TIMESTAMP    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (username, alert_key)
);
