"""Vehicle (abstract base class) and its subclasses: Abstraction, Inheritance, Polymorphism."""
import re
from abc import ABC, abstractmethod


class Vehicle(ABC):
    """Abstract class: you cannot create a plain Vehicle, only a Car, Motorcycle or Truck."""

    vehicle_type = "Vehicle"  # each subclass overrides this
    _PLATE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9 -]{1,8}[A-Z0-9]$")  # 3-10 characters

    def __init__(self, plate_number, vehicle_id=None):
        self._vehicle_id = vehicle_id                   # encapsulated (private) data
        self._plate_number = plate_number.strip().upper()

    @property
    def vehicle_id(self):
        return self._vehicle_id

    @property
    def plate_number(self):
        return self._plate_number

    # Polymorphic method: every subclass MUST implement it and charges a different rate.
    @abstractmethod
    def rate_multiplier(self):
        raise NotImplementedError

    # ------------------------------------------------------------ helpers
    @staticmethod
    def is_valid_plate(plate_number):
        """3-10 characters: letters, numbers, spaces or dashes (e.g. ABC-123, ABC 1234)."""
        return bool(Vehicle._PLATE_PATTERN.match(plate_number.strip().upper()))

    @staticmethod
    def create(plate_number, vehicle_type="Car", vehicle_id=None):
        """Factory: return the right Vehicle subclass for a type name."""
        classes = {"Car": Car, "Motorcycle": Motorcycle, "Truck": Truck}
        return classes.get(vehicle_type, Car)(plate_number, vehicle_id)

    @staticmethod
    def find_by_plate(database_manager, plate_number):
        """Return a known Vehicle (right subclass) or None if the plate is new."""
        row = database_manager.fetch_one(
            "SELECT * FROM vehicles WHERE plate_number = ?", (plate_number.strip().upper(),)
        )
        if row is None:
            return None
        return Vehicle.create(row["plate_number"], row["vehicle_type"], row["vehicle_id"])

    @staticmethod
    def is_currently_parked(database_manager, plate_number):
        row = database_manager.fetch_one(
            """SELECT 1 FROM parking_sessions s JOIN vehicles v ON v.vehicle_id = s.vehicle_id
               WHERE v.plate_number = ? AND s.exit_time IS NULL""",
            (plate_number.strip().upper(),),
        )
        return row is not None

    # ------------------------------------------------------------ database
    def register_vehicle(self, database_manager):
        """Save the vehicle (or reuse it if the plate already exists). Returns vehicle_id."""
        existing = Vehicle.find_by_plate(database_manager, self._plate_number)
        if existing:
            self._vehicle_id = existing.vehicle_id
            database_manager.execute_query(
                "UPDATE vehicles SET vehicle_type = ? WHERE vehicle_id = ?",
                (self.vehicle_type, self._vehicle_id),
            )
        else:
            self._vehicle_id = database_manager.save_record(
                "INSERT INTO vehicles (plate_number, vehicle_type) VALUES (?, ?)",
                (self._plate_number, self.vehicle_type),
            )
        return self._vehicle_id

    def get_details(self):
        return {
            "vehicle_id": self._vehicle_id,
            "plate_number": self._plate_number,
            "vehicle_type": self.vehicle_type,
        }

    def update_details(self, database_manager, plate_number):
        """Correct the plate number of a saved vehicle."""
        self._plate_number = plate_number.strip().upper()
        if self._vehicle_id is not None:
            database_manager.execute_query(
                "UPDATE vehicles SET plate_number = ? WHERE vehicle_id = ?",
                (self._plate_number, self._vehicle_id),
            )


class Car(Vehicle):
    vehicle_type = "Car"

    def rate_multiplier(self):
        return 1.0


class Motorcycle(Vehicle):
    vehicle_type = "Motorcycle"

    def rate_multiplier(self):
        return 0.5


class Truck(Vehicle):
    vehicle_type = "Truck"

    def rate_multiplier(self):
        return 2.0
