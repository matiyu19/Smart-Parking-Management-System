"""DatabaseManager class: all SQLite access."""
import sqlite3


class DatabaseManager:
    def __init__(self, database_path="parking.db", total_spaces=10):
        self.database_path = database_path
        self.connection = None
        self.connect()
        self.create_tables()
        self.seed_spaces(total_spaces)

    def connect(self):
        self.connection = sqlite3.connect(self.database_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

    def execute_query(self, query, params=()):
        cursor = self.connection.execute(query, params)
        self.connection.commit()
        return cursor

    def save_record(self, query, params=()):
        """Run an INSERT and return the new row id."""
        return self.execute_query(query, params).lastrowid

    def fetch_records(self, query, params=()):
        return self.connection.execute(query, params).fetchall()

    def fetch_one(self, query, params=()):
        return self.connection.execute(query, params).fetchone()

    def has_users(self):
        return self.fetch_one("SELECT 1 FROM users LIMIT 1") is not None

    def close(self):
        if self.connection:
            self.connection.close()
            self.connection = None

    def backup(self, destination_path):
        """Copy the whole database to another file (safe even while the program is running)."""
        target = sqlite3.connect(destination_path)
        try:
            self.connection.backup(target)
        finally:
            target.close()

    def create_tables(self):
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS vehicles (
                vehicle_id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT UNIQUE NOT NULL,
                vehicle_type TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS parking_spaces (
                space_id INTEGER PRIMARY KEY AUTOINCREMENT,
                space_number TEXT UNIQUE NOT NULL,
                status TEXT NOT NULL DEFAULT 'Available'
            );
            CREATE TABLE IF NOT EXISTS parking_sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                vehicle_id INTEGER NOT NULL REFERENCES vehicles(vehicle_id),
                space_id INTEGER NOT NULL REFERENCES parking_spaces(space_id),
                entry_time TEXT NOT NULL,
                exit_time TEXT
            );
            CREATE TABLE IF NOT EXISTS transactions (
                transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL REFERENCES parking_sessions(session_id),
                parking_fee REAL NOT NULL,
                payment_method TEXT NOT NULL DEFAULT 'Cash',
                payment_status TEXT NOT NULL,
                payment_time TEXT NOT NULL,
                processed_by TEXT
            );
            """
        )
        # Older databases: add the 'processed_by' column to transactions.
        columns = [r["name"] for r in self.connection.execute("PRAGMA table_info(transactions)")]
        if "processed_by" not in columns:
            self.connection.execute("ALTER TABLE transactions ADD COLUMN processed_by TEXT")
        # Older versions used the role name 'attendant'; it is now called 'user'.
        self.connection.execute("UPDATE users SET role = 'user' WHERE role = 'attendant'")
        self.connection.commit()

    def seed_spaces(self, total_spaces):
        """First run only: create the default parking spaces."""
        if self.fetch_one("SELECT 1 FROM parking_spaces LIMIT 1") is None:
            for i in range(1, total_spaces + 1):
                self.save_record(
                    "INSERT INTO parking_spaces (space_number, status) VALUES (?, 'Available')",
                    (f"{i:02d}",),
                )
