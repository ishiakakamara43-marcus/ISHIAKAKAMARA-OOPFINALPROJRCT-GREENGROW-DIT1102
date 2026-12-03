"""Tables and columns for Worker / Farmer details, attendance and daily activity records.

The same statements are also in ``database/schema.sql``. They are safe to run again and again, and the app runs
them when it connects, so a database created before this feature is upgraded automatically (nothing is deleted).
"""

PEOPLE_DDL = """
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
"""
