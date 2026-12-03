from .base import Entity, FieldSpec
from .farm import (
    CalendarEvent,
    ClimateReading,
    Crop,
    Expense,
    FarmField,
    Greenhouse,
    Harvest,
    InventoryItem,
    Plot,
    Task,
)
from .tracking import ActivityLog, AttendanceRecord, RATINGS, rating_score
from .people import Farmer, Notifiable, Person, ROLE_PERMISSIONS, User, Worker

ALL_ENTITIES = (
    User,
    Farmer,
    Worker,
    Greenhouse,
    FarmField,
    Crop,
    Task,
    Harvest,
    Expense,
    ClimateReading,
    InventoryItem,
    CalendarEvent,
    AttendanceRecord,
    ActivityLog,
)

# Entities safe for bulk CSV export (excludes User so password hashes / account PII are never dumped)
EXPORTABLE_ENTITIES = (
    Farmer,
    Worker,
    Greenhouse,
    FarmField,
    Crop,
    Task,
    Harvest,
    Expense,
    ClimateReading,
    InventoryItem,
    CalendarEvent,
    AttendanceRecord,
    ActivityLog,
)
