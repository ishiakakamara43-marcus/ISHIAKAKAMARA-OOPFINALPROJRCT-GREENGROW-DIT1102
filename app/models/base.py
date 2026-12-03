"""Core OOP abstractions shared by every GreenGrow domain class.

Concepts demonstrated here
- Abstract base class (ABC) with an abstract method        -> Task 6
- Encapsulation: private attributes + generated @property   -> Task 4
- Class methods, static methods and instance methods        -> Task 2
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime

DATE_FMT = "%Y-%m-%d"
DATETIME_FMT = "%Y-%m-%d %H:%M"


@dataclass(frozen=True)
class FieldSpec:
    """Immutable description of one attribute (frozen, like a tuple)."""
    name: str
    label: str
    kind: str = "text"          # text | int | float | date | datetime | choice | ref | bool
    required: bool = True
    choices: tuple = ()
    default: object = None
    minimum: float | None = None
    ref: str | None = None      # table name when kind == "ref"
    hidden: bool = False        # omit from display tables / CSV exports (e.g. password hashes)


class Entity(ABC):
    """Abstract parent of every record stored in PostgreSQL."""

    TABLE: str = ""
    TITLE: str = ""
    FIELDS: tuple = ()
    EXTRA_LABELS: tuple = ()

    # ---- encapsulation: build a private attribute + validated property per field
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        for spec in cls.FIELDS:
            if not hasattr(cls, spec.name):      # an explicit @property in a class wins
                setattr(cls, spec.name, Entity._make_property(spec))

    @staticmethod
    def _make_property(spec: FieldSpec) -> property:
        private = "_" + spec.name

        def getter(self):
            return getattr(self, private, None)

        def setter(self, value):
            setattr(self, private, Entity.coerce(spec, value))

        return property(getter, setter, doc=spec.label)

    def __init__(self, id: int | None = None, **values):
        self._id = id
        known = {s.name for s in self.FIELDS}
        unknown = set(values) - known
        if unknown:
            raise TypeError(f"Unknown attribute(s): {', '.join(sorted(unknown))}")
        for spec in self.FIELDS:
            setattr(self, spec.name, values.get(spec.name, spec.default))

    # ---- read-only identity
    @property
    def id(self) -> int | None:
        return self._id

    def _assign_id(self, new_id: int) -> None:
        self._id = new_id

    # ---- static methods: validation / formatting
    @staticmethod
    def coerce(spec: FieldSpec, value):
        if isinstance(value, str):
            value = value.strip()
        if value is None or value == "":
            if spec.required:
                raise ValueError(f"{spec.label} is required.")
            return None
        try:
            if spec.kind == "bool":
                if isinstance(value, bool):
                    return value
                if isinstance(value, str):
                    return value.lower() in ("true", "1", "yes", "on")
                return bool(value)
            if spec.kind in ("int", "ref"):
                value = int(value)
            elif spec.kind == "float":
                value = float(value)
            elif spec.kind == "date":
                if isinstance(value, datetime):
                    value = value.date()
                elif not isinstance(value, date):
                    value = datetime.strptime(str(value), DATE_FMT).date()
            elif spec.kind == "datetime":
                if not isinstance(value, datetime):
                    value = datetime.strptime(str(value), DATETIME_FMT)
            else:
                value = str(value)
        except (TypeError, ValueError):
            raise ValueError(f"{spec.label} has an invalid value.") from None
        if spec.kind == "choice" and value not in spec.choices:
            raise ValueError(f"{spec.label} must be one of: {', '.join(spec.choices)}.")
        if spec.minimum is not None and spec.kind in ("int", "float") and value < spec.minimum:
            raise ValueError(f"{spec.label} must be at least {spec.minimum:g}.")
        return value

    @staticmethod
    def format_value(spec: FieldSpec, value) -> str:
        if value is None:
            return ""
        if spec.kind == "bool":
            return "Active" if value else "Disabled"
        if spec.kind == "date":
            return value.strftime(DATE_FMT)
        if spec.kind == "datetime":
            return value.strftime(DATETIME_FMT)
        if spec.kind == "float":
            return f"{value:,.2f}"
        return str(value)

    # ---- class methods
    @classmethod
    def from_row(cls, row: dict) -> "Entity":
        """Build an object from a database row (dict)."""
        return cls(**row)

    @classmethod
    def visible_fields(cls) -> tuple[FieldSpec, ...]:
        return tuple(s for s in cls.FIELDS if not s.hidden)

    @classmethod
    def columns(cls) -> list[str]:
        return [s.label for s in cls.visible_fields()] + list(cls.EXTRA_LABELS)

    # ---- instance methods
    def to_row(self) -> tuple:
        """Immutable tuple of values in FIELDS order (used as SQL parameters)."""
        return tuple(getattr(self, s.name) for s in self.FIELDS)

    def validate(self) -> None:
        """Hook for rules involving several attributes. Subclasses may override."""

    def extra_values(self) -> list[str]:
        """Computed table columns. Subclasses may override (polymorphism)."""
        return []

    def validate_against(self, store) -> None:
        """Hook for rules that need other records (e.g. no duplicate day). Subclasses may override."""

    @abstractmethod
    def summary(self) -> str:
        """Short human-readable label. Every concrete subclass must implement it."""

    def __repr__(self) -> str:
        return f"<{type(self).__name__} id={self._id} {self.summary()!r}>"
