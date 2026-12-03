"""Farm domain classes: plots, crops, tasks, harvests, expenses, climate, inventory & calendar."""
from __future__ import annotations

from abc import abstractmethod
from datetime import date

from .base import Entity, FieldSpec

TASK_CATEGORIES = ("Irrigation", "Fertilization", "Pest control", "Inspection",
                   "Cleaning", "Planting", "Harvest", "Other")


class Plot(Entity):
    """Abstract growing area. Greenhouse and FarmField specialise it."""
    FIELDS = (
        FieldSpec("code", "Code"),
        FieldSpec("name", "Name"),
        FieldSpec("area_sqm", "Area (m2)", "float", minimum=0.01),
    )

    @property
    @abstractmethod
    def plot_type(self) -> str: ...

    def summary(self) -> str:
        return f"{self.code} - {self.name} ({self.plot_type})"


class Greenhouse(Plot):
    TABLE = "greenhouses"
    TITLE = "Greenhouses"
    FIELDS = Plot.FIELDS + (
        FieldSpec("status", "Status", "choice", choices=("Active", "Preparing", "Maintenance"), default="Active"),
        FieldSpec("crop_focus", "Main crop", required=False),
    )

    @property
    def plot_type(self) -> str:
        return "Greenhouse"


class FarmField(Plot):
    TABLE = "farm_fields"
    TITLE = "Fields"
    FIELDS = Plot.FIELDS + (
        FieldSpec("status", "Status", "choice", choices=("Active", "Fallow", "Preparing"), default="Active"),
        FieldSpec("soil_type", "Soil type", "choice", choices=("Loam", "Clay", "Sandy", "Silt"), default="Loam"),
    )

    @property
    def plot_type(self) -> str:
        return "Field"


class Crop(Entity):
    TABLE = "crops"
    TITLE = "Crops"
    EXTRA_LABELS = ("Progress", "Days to harvest")
    STAGES = ("Seedling", "Growing", "Flowering", "Fruiting", "Harvest-ready", "Harvested")
    HEALTH = ("Healthy", "Good", "Growing", "Needs attention", "At risk")
    FIELDS = (
        FieldSpec("name", "Crop"),
        FieldSpec("variety", "Variety", required=False),
        FieldSpec("location", "Location (e.g. GH-01)"),
        FieldSpec("planted_on", "Planted on", "date"),
        FieldSpec("expected_harvest", "Expected harvest", "date"),
        FieldSpec("stage", "Stage", "choice", choices=STAGES, default="Growing"),
        FieldSpec("health", "Health", "choice", choices=HEALTH, default="Healthy"),
        FieldSpec("expected_yield_kg", "Expected yield (kg)", "float", default=0.0, minimum=0),
    )

    def validate(self) -> None:
        if self.expected_harvest < self.planted_on:
            raise ValueError("Expected harvest cannot be before the planting date.")

    def progress_percent(self, today: date | None = None) -> int:
        today = today or date.today()
        total = (self.expected_harvest - self.planted_on).days
        if total <= 0:
            return 100
        return max(0, min(100, round((today - self.planted_on).days / total * 100)))

    def days_to_harvest(self, today: date | None = None) -> int:
        today = today or date.today()
        return max(0, (self.expected_harvest - today).days)

    def extra_values(self) -> list[str]:
        return [f"{self.progress_percent()}%", str(self.days_to_harvest())]

    def summary(self) -> str:
        return f"{self.name} ({self.location})"


class Task(Entity):
    TABLE = "tasks"
    TITLE = "Tasks"
    STATUSES = ("Pending", "Scheduled", "Done")
    FIELDS = (
        FieldSpec("title", "Task"),
        FieldSpec("category", "Category", "choice", choices=TASK_CATEGORIES, default="Other"),
        FieldSpec("location", "Location"),
        FieldSpec("due_date", "Due date", "date"),
        FieldSpec("status", "Status", "choice", choices=STATUSES, default="Pending"),
        FieldSpec("worker_id", "Assigned to", "ref", required=False, ref="workers"),
    )

    def summary(self) -> str:
        return f"{self.title} - {self.location}"


class Harvest(Entity):
    TABLE = "harvests"
    TITLE = "Harvests"
    EXTRA_LABELS = ("Revenue",)
    FIELDS = (
        FieldSpec("crop_id", "Crop", "ref", ref="crops"),
        FieldSpec("harvested_on", "Harvest date", "date"),
        FieldSpec("quantity_kg", "Quantity (kg)", "float", minimum=0),
        FieldSpec("price_per_kg", "Price per kg", "float", default=0.0, minimum=0),
        FieldSpec("grade", "Grade", "choice", choices=("A", "B", "C"), default="A"),
    )

    @staticmethod
    def calc_revenue(quantity_kg: float, price_per_kg: float) -> float:
        return round(quantity_kg * price_per_kg, 2)

    @property
    def revenue(self) -> float:
        return self.calc_revenue(self.quantity_kg, self.price_per_kg)

    def extra_values(self) -> list[str]:
        return [f"{self.revenue:,.2f}"]

    def summary(self) -> str:
        return f"Harvest of {self.quantity_kg:,.0f} kg on {self.harvested_on:%d %b %Y}"


class Expense(Entity):
    TABLE = "expenses"
    TITLE = "Expenses"
    CATEGORIES = ("Seeds", "Fertilizer", "Pesticides", "Labour", "Equipment", "Utilities", "Other")
    FIELDS = (
        FieldSpec("description", "Description"),
        FieldSpec("category", "Category", "choice", choices=CATEGORIES, default="Other"),
        FieldSpec("amount", "Amount", "float", minimum=0.01),
        FieldSpec("spent_on", "Date", "date"),
    )

    def summary(self) -> str:
        return f"{self.description} - {self.amount:,.2f}"


class ClimateReading(Entity):
    TABLE = "climate_readings"
    TITLE = "Climate"
    FIELDS = (
        FieldSpec("greenhouse_id", "Greenhouse", "ref", ref="greenhouses"),
        FieldSpec("recorded_at", "Recorded at", "datetime"),
        FieldSpec("temperature_c", "Temperature (C)", "float", minimum=-20),
        FieldSpec("humidity_pct", "Humidity (%)", "float", minimum=0),
        FieldSpec("co2_ppm", "CO2 (ppm)", "float", default=400.0, minimum=0),
        FieldSpec("light_lux", "Light (lux)", "float", default=0.0, minimum=0),
        FieldSpec("soil_moisture_pct", "Soil moisture (%)", "float", default=0.0, minimum=0),
        FieldSpec("ph", "pH", "float", default=6.5, minimum=0),
        FieldSpec("ec_ms_cm", "EC (mS/cm)", "float", default=0.0, minimum=0),
    )

    def validate(self) -> None:
        if self.humidity_pct > 100 or self.soil_moisture_pct > 100:
            raise ValueError("Humidity and soil moisture cannot exceed 100%.")
        if self.ph > 14:
            raise ValueError("pH cannot exceed 14.")

    def summary(self) -> str:
        return f"{self.recorded_at:%d %b %H:%M} - {self.temperature_c:.1f} C"


class InventoryItem(Entity):
    """Farm supplies, seeds, fertilizers, tools and equipment stock record."""

    TABLE = "inventory_items"
    TITLE = "Inventory"
    EXTRA_LABELS = ("Total value",)
    CATEGORIES = ("Seeds", "Fertilizers", "Pesticides", "Tools", "Equipment", "Farm Supplies", "Other")
    STATUSES = ("In Stock", "Low Stock", "Out of Stock", "Reserved", "Expired")
    FIELDS = (
        FieldSpec("name", "Item name"),
        FieldSpec("category", "Category", "choice", choices=CATEGORIES, default="Farm Supplies"),
        FieldSpec("unit", "Unit", default="Piece"),
        FieldSpec("quantity", "Quantity", "float", default=0.0, minimum=0),
        FieldSpec("reorder_level", "Reorder level", "float", default=5.0, minimum=0),
        FieldSpec("unit_cost", "Unit cost", "float", default=0.0, minimum=0),
        FieldSpec("status", "Status", "choice", choices=STATUSES, default="In Stock"),
        FieldSpec("expiry_date", "Expiry date", "date", required=False),
    )

    @staticmethod
    def calc_value(quantity: float, unit_cost: float) -> float:
        return round(quantity * unit_cost, 2)

    @property
    def total_value(self) -> float:
        return self.calc_value(self.quantity, self.unit_cost)

    def is_low_stock(self) -> bool:
        return self.status in ("Low Stock", "Out of Stock") or self.quantity <= self.reorder_level

    def is_expired(self, today: date | None = None) -> bool:
        today = today or date.today()
        return self.status == "Expired" or (self.expiry_date is not None and self.expiry_date < today)

    def extra_values(self) -> list[str]:
        return [f"{self.total_value:,.2f}"]

    def summary(self) -> str:
        return f"{self.name} ({self.quantity:g} {self.unit})"


class CalendarEvent(Entity):
    """Scheduled farm event, training, inspection, meeting or harvest reminder."""

    TABLE = "calendar_events"
    TITLE = "Calendar"
    CATEGORIES = ("Farming Task", "Harvest", "Maintenance", "Training", "Meeting", "Inspection", "Other")
    PRIORITIES = ("High", "Medium", "Low")
    STATUSES = ("Upcoming", "Completed", "Overdue", "Cancelled")
    FIELDS = (
        FieldSpec("title", "Event title"),
        FieldSpec("category", "Category", "choice", choices=CATEGORIES, default="Farming Task"),
        FieldSpec("location", "Location", required=False),
        FieldSpec("event_date", "Event date", "date"),
        FieldSpec("event_time", "Time", required=False, default="09:00 AM"),
        FieldSpec("priority", "Priority", "choice", choices=PRIORITIES, default="Medium"),
        FieldSpec("status", "Status", "choice", choices=STATUSES, default="Upcoming"),
        FieldSpec("notes", "Notes", required=False),
    )

    def is_overdue(self, today: date | None = None) -> bool:
        today = today or date.today()
        return self.status == "Overdue" or (self.status == "Upcoming" and self.event_date < today)

    def summary(self) -> str:
        return f"{self.title} ({self.event_date:%d %b %Y})"
