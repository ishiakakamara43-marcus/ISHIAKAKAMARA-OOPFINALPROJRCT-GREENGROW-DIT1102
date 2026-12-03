# Sample usage (input / output)

**Input** - Secure Login:
Username `admin`, Password `admin123` (verified against PBKDF2-HMAC-SHA256 hash in `users` table).
**Output** - Signs in as `Ishiaka Kamara (Admin)` with full CRUD and User Management access. Signing in as `viewer` / `viewer123` opens read-only mode (Add/Edit/Delete controls disabled).

**Input** - Crops & Varieties -> Add:
Crop `Tomatoes`, Variety `Roma VF`, Location `GH-01`, Planted `2026-09-01`, Expected harvest `2026-12-10`, Stage `Fruiting`, Health `Healthy`
**Output** - New crop card and table row with computed columns `Progress` and `Days to harvest`; the Dashboard card "Crops Growing" increases by 1 and the crop appears under "Crop Health Overview".

**Input** - Inventory -> Add Item:
Item `NPK Fertilizer`, Category `Fertilizers`, Unit `Kg`, Quantity `8`, Reorder level `10`, Unit cost `4.50`, Status `Low Stock`
**Output** - Computed Total Value `36.00`; item appears in the Inventory table with an amber `Low Stock` badge and triggers an alert in the "Low Stock Alerts" panel and top notification bell.

**Input** - Calendar -> Add Event:
Title `Training Session`, Category `Training`, Location `Farm Office`, Priority `High`, Status `Upcoming`
**Output** - Event chip appears directly on the monthly calendar day cell, updates "Upcoming Events", and populates the selected day's schedule.

**Input** - Harvest -> Add: Crop `Tomatoes (GH-01)`, quantity `2350` kg, price per kg `1.20`
**Output** - Revenue `2,820.00`; the productivity chart shows a Tomatoes bar of `2,350 kg`.

**Validation example** - Worker with daily wage `-5` -> message `"Daily wage must be at least 0."` and nothing is saved.
