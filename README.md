# GreenGrow - All-in-One Farm Management System

**PROG211 - Object-Oriented Programming 1 | Domain: Agriculture (Crop Yield Monitoring & Farm Management)**
Python OOP + **PyQt6** GUI + **PostgreSQL** persistence, designed around Digital Public Goods (DPG) principles.

GreenGrow helps small and medium farms in Sierra Leone and beyond to manage greenhouses, fields, crops, daily tasks,
harvests, climate monitoring, inventory supplies, workers, farmers, finances, farm calendar schedules, analytics reports,
and role-based user accounts on one cohesive desktop interface.

## Features
- **Secure Login & Role-Based Access Control (RBAC)**:
  - PostgreSQL `users` table with salted **PBKDF2-HMAC-SHA256** password hashing (200,000 iterations, constant-time verification)
  - Four roles: `Admin`, `Farm Manager`, `Worker`, `Viewer`
  - Default demo accounts (created with `sample_data.sql` or automatically on first run):
    - `admin` / `admin123` (`Admin`)
    - `manager` / `manager123` (`Farm Manager`) - choose **Manager** on the login screen
    - The login screen has an **Admin / Manager** selector; the chosen role must match the account. 5 wrong attempts lock that username for 60 seconds.
    - Managers can add/edit/delete farm records but cannot manage users, change farm settings/preferences or take backups. Admin sees every Manager addition, edit and deletion (date, time, details) in **Settings > Manager Activity Monitor** (stored in the `audit_log` table, created automatically).
    - `worker` / `worker123` (`Worker`)
    - `viewer` / `viewer123` (`Viewer`)
- **14 Restyled Pages** matching the GreenGrow visual design system (scenic banners, gradient KPI cards, arc gauges, donut charts, grouped bar & line charts, status badges):
  1. Dashboard
  2. Greenhouses
  3. Fields
  4. Crops & Varieties
  5. Tasks
  6. Harvest
  7. Climate Monitoring
  8. **Inventory** (stock levels, category filter chips, low stock alerts, stock valuation, full CRUD)
  9. Workers (including `Notifiable` mixin demo)
  10. Farmers
  11. Finance (Income vs Expenses, Expense Breakdown donut, full Expense CRUD)
  12. Reports & Analytics (automated insights, report and all-data export as PDF or Word, CSV also available)
  13. **Calendar** (interactive monthly calendar grid, list view CRUD, upcoming events, event categories donut, daily schedule)
  14. **Settings** (account profile, password change, persistent farm settings, system preferences, ZIP backup, Admin user/role management, notification toggles, Log Out)

## Changing pictures inside the application (no VS Code needed)
- **Crops, Greenhouses, Fields:** click **Edit** (or *Edit Crop*) on a card or pick a row and press Edit. The form has an
  **Image** section: *Choose image...* picks a file from your computer, *Use default image* goes back to the built-in one.
  The new picture is stored when you press **Save**. The same picture is used on the Dashboard cards.
- **Page banners:** every banner has a **Change image** button (top-right) with *Choose new image...* / *Use default image*.
- **Sidebar picture and login background:** Settings -> **Pictures**.
- Allowed files: PNG, JPG, WEBP, BMP (up to 60 MB). Only roles that may edit records (Admin, Farm Manager, Worker) see these controls.
- Your pictures are copied **unchanged** (no re-compression) into the `user_images/` folder next to `main.py`, and
  `user_images/manifest.json` remembers which picture belongs where, so they are still shown after you restart GreenGrow.
  They are also included in the Settings -> *Backup Now* ZIP. Keep the `user_images/` folder when you move the project.
- Pictures are only ever scaled uniformly and cropped to fit (never stretched), drawn at your screen's real pixel density.

## Project structure
```
main.py                     entry point (DB connect -> Secure Login -> MainWindow)
app/models/                 OOP domain classes (base.py, people.py, farm.py)
app/data/                   PostgreSQL connection + repositories (data-access layer)
app/services/               auth.py (PBKDF2 + RBAC), settings.py, reports.py, images.py (picture replacement storage)
app/ui/                     PyQt6 screens, charts, vector icons, login, inventory, calendar, settings
database/schema.sql         tables, keys, CHECK/UNIQUE constraints, indexes
database/sample_data.sql    fictional demo data + hashed demo users
tests/test_models.py        unit tests (no database needed)
user_images/                pictures you replaced inside the app (created automatically)
docs/USAGE_SAMPLE.md        sample input / output
DPG_ALIGNMENT.md            how the project follows DPG principles
```

## Setup (Windows / macOS / Linux)
1. Install Python 3.10+ and PostgreSQL. In **pgAdmin** create an empty database named `greengrow`.
2. Open this folder in VS Code, then in the terminal:
   ```
   python -m venv .venv
   .venv\Scripts\activate      # or: source .venv/bin/activate
   pip install -r requirements.txt
   python main.py
   ```
3. In the PostgreSQL connection dialog enter host, port, database, user and password -> **Test connection** ->
   **Create tables** -> **Load sample data** (optional) -> **Save & Connect**.
   Settings are saved in `config.ini` (git-ignored). You can also use `GREENGROW_DB_*` environment variables.
4. Sign in on the **Secure Login** screen (e.g. `admin` / `admin123`).
5. Run the unit tests: `python -m unittest discover tests -v`

## OOP concepts and where to find them (marking guide)
| Requirement | Evidence |
|---|---|
| Classes & objects (>= 4), instance / class / static methods | 14+ classes in `app/models`; `Crop.progress_percent()`, `InventoryItem.is_low_stock()`, `CalendarEvent.is_overdue()`, `User.can()` (instance); `Entity.from_row()`, `Entity.columns()` (class); `Entity.coerce()`, `Harvest.calc_revenue()`, `User.hash_password()`, `User.verify_password()` (static) |
| Data structures | `Repository._items` dict (id -> object), lists for display, `FieldSpec`/`to_row()` tuples, `ROLE_PERMISSIONS` frozenset mapping; add/update/delete/search in `app/data/repository.py` |
| Encapsulation | private `_attributes`, generated and explicit `@property` getters/setters with validation (`Person.phone`), hidden `password_hash` field excluded from UI/CSV |
| Inheritance | `Entity -> Person -> Farmer / User`; `Entity -> Plot -> Greenhouse / FarmField`; multiple inheritance `Worker(Person, Notifiable)`; UI Template Method inheritance `EntityPage -> GreenhousesPage / FieldsPage / CropsPage / ...`; `super()` in `summary()` |
| Polymorphism & abstraction | abstract `Entity.summary()`, abstract `Person.role`, abstract `Plot.plot_type`; overridden across subclasses |
| GUI (PyQt6) | `app/ui` - Login dialog, 14 restyled pages, custom-painted charts/gauges/icons, CRUD dialogs |
| PostgreSQL | `app/data/database.py` (psycopg2), `database/schema.sql` (13 tables with PK, FK, CHECK, UNIQUE, indexes) |
| DPG | `DPG_ALIGNMENT.md` (alignment only - no formal certification is claimed) |

## Licence
MIT (open source). Sample data is fictional.


## Live charts

Every chart (bars, donuts, lines, gauges, progress rows) is drawn from the records in the
database. After any add / edit / delete in the app the data is re-read from PostgreSQL
(`Store.sync()`, which also catches `ON DELETE CASCADE` side effects) and all pages are
redrawn. A background check every 3 seconds also picks up changes made outside the app
(another GreenGrow instance, pgAdmin, psql) and the date rolling over at midnight.
Charts are painted as vectors at 1:1 pixel scale, so text and icons stay sharp.


## Activity notifications & audit trail
- Every important action is recorded in the `audit_log` table (created automatically) with **who** did it, **what** changed (old -> new values) and the **exact date and time**: records added/edited/deleted, user-account changes, sign-ins/sign-outs, failed sign-ins and lockouts, password changes, settings changes and backups. Password hashes are never written to the log.
- Administrators get an instant pop-up notification (within about 3 seconds, also for actions made from another computer) and an unread counter on the **Activity** button in the top bar. **Activity** opens the full log: search, filter by user / action / period, export to PDF or Word (selected or all entries). Administrators can permanently delete selected entries; Alerts can be deleted one by one, by selection, or all at once.
- Other users can open **Activity** to read the notifications about their own actions only.

## Notify Workers / Notify Farmers (Email & WhatsApp)

On the **Workers** and **Farmers** pages, click **Notify Worker** / **Notify Farmers**, choose one person or
*All*, pick **Email** or **WhatsApp**, edit the message and press **Send**. Messages are really delivered and every
recipient shows **Sent** or **Failed** with the reason. Use `{name}` in the text to insert each person's name.
Contact details are validated first (people without a valid email / phone are skipped and listed).

One-time setup: copy the `[email]` and/or `[whatsapp]` sections from `config.example.ini` into `config.ini` and fill
in your SMTP account and/or WhatsApp Business Cloud API token (see the comments there). Environment variables
`GREENGROW_SMTP_*` and `GREENGROW_WA_*` override the file. Users who cannot edit records (Viewer role) cannot send.

## Activity log: Edit, Delete and Refresh

In **Activity** (top bar) Administrators can select one entry and press **Edit** (or double-click) to correct its
Record / Details text, or select one or more entries and press **Delete**. Who, what and when cannot be edited, and
every edit or deletion is itself written to the log. **Refresh** re-reads every table from the database, redraws all
pages and shows the time it was refreshed.

## Export (PDF / Word)

Every **Export** button opens one window: choose **PDF** (print-ready, A4, page numbers) or **Word (DOCX)**, then **Selected records** (Ctrl/Shift-click rows first) or **All records**, and a layout (table, or full details per record). CSV is still offered where the page had it. No extra packages are needed.

## Worker & Farmer details, daily performance and reports
* **More detail per person** - Workers: hire date, employment type, address, emergency contact, skills. Farmers: farm size (ha), main crops, registration date, notes. Shown in *View Profile*, the Add / Edit form and every export.
* **Daily records** (new tables `attendance_records` and `activity_logs`, linked to `workers` / `farmers` / `tasks` in PostgreSQL): attendance (Present, Late, Half day, Absent, On leave, check-in / out, hours) and activities (what was done, where, hours, target vs completed units, progress %, performance rating, work completed, remarks).
* **Performance** button (Workers / Farmers page, or *Performance & reports* inside a profile): daily performance, activities, attendance and assigned-task progress for any period, with add / edit / delete.
* **Reports** button: overall report for the whole team - ranking by overall score, team totals and day-by-day totals.
* **Export** individual and overall reports as **PDF** or **Excel (.xlsx)**.
* Existing databases are upgraded automatically the next time the app connects (nothing is deleted). *Create tables* / *Load demo data* in the connection window also include them.


## Messaging (Notify Workers / Notify Farmers)
* **Email (Gmail):** click *Email settings...* in the Notify window, enter your Gmail address and a Google **App password**
  (Google Account > Security > 2-Step Verification > App passwords), press *Test connection*, then *Save*.
* **WhatsApp:** click *WhatsApp settings...*, enter the Phone number ID and access token, *Test connection*, *Save*.
* **Queue:** every message is saved in the PostgreSQL table `message_queue` before it is sent. If there is no connection or the
  service is busy, it stays queued and GreenGrow retries automatically (every 30 s while it is open, including at start-up).
  Wrong passwords / invalid addresses are marked Failed straight away. Check status with
  `SELECT recipient_name, channel, status, attempts, last_error FROM message_queue ORDER BY id DESC;`

## AI Assistant chatbox
A round green chat button sits at the bottom-right of every page (shortcut **Ctrl+Shift+A**). It opens a chat panel that answers
questions about daily activities, revenue, crop performance, farmers, workers, tasks and overall farm performance.
- **Accurate:** the assistant has to run a read-only SQL `SELECT` on your PostgreSQL database for every figure it quotes; it
  does not answer from memory. Empty results are reported as "no matching records".
- **Safe:** only a single SELECT is accepted; queries run on a separate READ ONLY connection with a timeout and row limit; the
  `users`, `audit_log`, `message_queue` and `app_settings` tables are never readable.
- **Set-up:** add `api_key` under `[ai]` in `config.ini` (see `config.example.ini`) or set `GREENGROW_AI_KEY`. Needs internet.
- **Privacy:** the question and the query results used to answer it are sent to the AI provider (Anthropic) to write the reply.

