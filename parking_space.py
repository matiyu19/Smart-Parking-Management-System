"""ParkingSpace class (encapsulated attributes exposed through read-only properties)."""


class ParkingSpace:
    AVAILABLE = "Available"
    OCCUPIED = "Occupied"

    def __init__(self, database_manager, space_id=None, space_number=None, status=AVAILABLE):
        self._database_manager = database_manager
        self._space_id = space_id   #private data
        self._space_number = space_number
        self._status = status

    @property
    def space_id(self):
        return self._space_id

    @property
    def space_number(self):
        return self._space_number

    @property
    def status(self):
        return self._status

    def mark_occupied(self):
        self._set_status(self.OCCUPIED)

    def mark_available(self):
        self._set_status(self.AVAILABLE)

    def get_status(self): #GETTERS
        return self._status

    def _set_status(self, status): #SETTERS
        self._status = status
        self._database_manager.execute_query(
            "UPDATE parking_spaces SET status = ? WHERE space_id = ?", (status, self._space_id)
        )

    @classmethod
    def _from_row(cls, database_manager, row):
        return cls(database_manager, row["space_id"], row["space_number"], row["status"])

    @classmethod
    def get_all(cls, database_manager):
        rows = database_manager.fetch_records("SELECT * FROM parking_spaces ORDER BY space_number")
        return [cls._from_row(database_manager, r) for r in rows]

    @classmethod
    def get_available(cls, database_manager):
        rows = database_manager.fetch_records(
            "SELECT * FROM parking_spaces WHERE status = ? ORDER BY space_number", (cls.AVAILABLE,)
        )
        return [cls._from_row(database_manager, r) for r in rows]

    @classmethod
    def get_by_number(cls, database_manager, space_number):
        row = database_manager.fetch_one(
            "SELECT * FROM parking_spaces WHERE space_number = ?", (space_number,)
        )
        return cls._from_row(database_manager, row) if row else None

    @classmethod
    def add_space(cls, database_manager):
        """Create the next numbered space (01, 02, ...). Returns the new ParkingSpace."""
        row = database_manager.fetch_one("SELECT COUNT(*) AS n FROM parking_spaces")
        number = f"{row['n'] + 1:02d}"
        space_id = database_manager.save_record(
            "INSERT INTO parking_spaces (space_number, status) VALUES (?, ?)",
            (number, cls.AVAILABLE),
        )
        return cls(database_manager, space_id, number, cls.AVAILABLE)
