import hashlib
import hmac
import os


class User:
    ROLE_ADMIN = "admin"
    ROLE_USER = "user"
    MIN_USERNAME = 3
    MIN_PASSWORD = 6

    # Admin sign-up needs an access code. Admins set their own code in Manage Users (stored hashed
    # in the database). Until an admin does that, this default code is used.
    DEFAULT_ADMIN_CODE = "ADMIN2026"
    MIN_ADMIN_CODE = 4

    # What each role may do. The GUI asks user.can("feature") before showing/opening anything.
    PERMISSIONS = {
        ROLE_ADMIN: {"view_parking", "add_space", "add_vehicle", "payments", "reports", "manage_users",
                     "change_password"},
        ROLE_USER: {"view_parking", "add_vehicle", "payments", "change_password"},
    }

    # Ready-made operators created on the very first run (change these passwords afterwards).
    DEFAULT_OPERATORS = (
        ("admin", "admin123", ROLE_ADMIN),
        ("user", "user123", ROLE_USER),
    )

    def __init__(self, database_manager, user_id=None, username=None, role=None):
        self.database_manager = database_manager
        self._user_id = user_id               # encapsulated (private) data
        self._username = username
        self._password_hash = None
        self._role = role
        self.last_error = ""

    @property
    def user_id(self):
        return self._user_id

    @property
    def username(self):
        return self._username

    @property
    def role(self):
        return self._role

    @property
    def password_hash(self):
        return self._password_hash

    @staticmethod
    def hash_password(password, salt=None):
        """Return 'salt$hash' using PBKDF2-SHA256."""
        salt = salt or os.urandom(16).hex()
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), 100_000
        ).hex()
        return f"{salt}${digest}"

    # ------------------------------------------------------ login / logout
    def check_credentials(self, username, password):

        row = self.database_manager.fetch_one(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)
        )
        if row is None:
            return None
        salt = row["password_hash"].split("$")[0]
        if hmac.compare_digest(self.hash_password(password, salt), row["password_hash"]):
            return row
        return None

    def login(self, username, password, role=None):

        row = self.check_credentials(username, password)
        if row is None:
            self.last_error = "Invalid username or password."
            return False
        if role and row["role"] != role:
            if role == self.ROLE_ADMIN:
                self.last_error = "This is not an Administrator account. Use the User Login."
            else:
                self.last_error = "This is an Administrator account. Use the Admin Login."
            return False
        self._user_id = row["user_id"]
        self._username = row["username"]
        self._password_hash = row["password_hash"]
        self._role = row["role"]
        self.last_error = ""
        return True

    def logout(self):
        self._user_id = None
        self._username = None
        self._password_hash = None
        self._role = None

    def is_logged_in(self):
        return self.user_id is not None

    def is_admin(self):
        return self.role == self.ROLE_ADMIN

    def can(self, feature):
        return feature in self.PERMISSIONS.get(self.role, set())

    # ---------------------------------------------------------- registration
    @classmethod
    def count_users(cls, database_manager):
        return database_manager.fetch_one("SELECT COUNT(*) AS n FROM users")["n"]

    @classmethod
    def username_exists(cls, database_manager, username):
        row = database_manager.fetch_one(
            "SELECT 1 FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)
        )
        return row is not None

    @classmethod
    def role_for_new_account(cls, database_manager):

        return cls.ROLE_ADMIN if cls.count_users(database_manager) == 0 else cls.ROLE_USER

    @classmethod
    def validate_registration(cls, database_manager, username, password, confirm):

        username = username.strip()
        if len(username) < cls.MIN_USERNAME:
            return f"Username must be at least {cls.MIN_USERNAME} characters."
        if " " in username:
            return "Username must not contain spaces."
        if len(password) < cls.MIN_PASSWORD:
            return f"Password must be at least {cls.MIN_PASSWORD} characters."
        if password != confirm:
            return "Passwords do not match."
        if cls.username_exists(database_manager, username):
            return "That username is already taken."
        return None

    @classmethod
    def register(cls, database_manager, username, password, confirm, role=None,
                 admin_code=None, skip_code_check=False):
        """Create an account. Returns (success, message_or_role).

        role=None            -> situational role (first account = admin, later ones = user)
        role="admin"         -> needs the admin access code, unless skip_code_check=True
                                (used when a logged-in admin creates the account).
        """
        if role is None:
            role = cls.role_for_new_account(database_manager)
        elif role == cls.ROLE_ADMIN and not skip_code_check:
            if not cls.verify_admin_code(database_manager, admin_code):
                return False, "Invalid admin access code."
        if role not in cls.PERMISSIONS:
            return False, "Invalid role."
        error = cls.validate_registration(database_manager, username, password, confirm)
        if error:
            return False, error
        cls.create_user(database_manager, username.strip(), password, role)
        return True, role

    @classmethod
    def create_user(cls, database_manager, username, password, role=ROLE_USER):
        return database_manager.save_record(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, cls.hash_password(password), role),
        )

    @classmethod
    def seed_default_operators(cls, database_manager):
        """Create the default admin and user accounts, but only if no accounts exist yet."""
        if cls.count_users(database_manager) > 0:
            return False
        for username, password, role in cls.DEFAULT_OPERATORS:
            cls.create_user(database_manager, username, password, role)
        return True

    # -------------------------------------------------------- passwords
    @classmethod
    def validate_new_password(cls, password, confirm):

        if len(password) < cls.MIN_PASSWORD:
            return f"Password must be at least {cls.MIN_PASSWORD} characters."
        if password != confirm:
            return "Passwords do not match."
        return None

    @classmethod
    def is_default_password(cls, username, password):

        return any(username.strip().lower() == u and password == p for u, p, _ in cls.DEFAULT_OPERATORS)

    def change_password(self, current_password, new_password, confirm):

        if not self.is_logged_in():
            return False, "You are not logged in."
        if self.check_credentials(self._username, current_password) is None:
            return False, "Current password is incorrect."
        error = self.validate_new_password(new_password, confirm)
        if error:
            return False, error
        if new_password == current_password:
            return False, "The new password must be different from the current one."
        new_hash = self.hash_password(new_password)
        self.database_manager.execute_query(
            "UPDATE users SET password_hash = ? WHERE user_id = ?", (new_hash, self._user_id)
        )
        self._password_hash = new_hash
        return True, "Password changed."

    @classmethod
    def reset_password(cls, database_manager, user_id, new_password, confirm):

        row = database_manager.fetch_one("SELECT username FROM users WHERE user_id = ?", (user_id,))
        if row is None:
            return False, "Account not found."
        error = cls.validate_new_password(new_password, confirm)
        if error:
            return False, error
        database_manager.execute_query(
            "UPDATE users SET password_hash = ? WHERE user_id = ?", (cls.hash_password(new_password), user_id)
        )
        return True, f"Password for '{row['username']}' was reset."

    # ---------------------------------------------------- admin access code
    @classmethod
    def verify_admin_code(cls, database_manager, code):
        row = database_manager.fetch_one("SELECT value FROM settings WHERE key = 'admin_code'")
        code = code or ""
        if row is None:  # no custom code set yet -> default code
            return hmac.compare_digest(code.encode(), cls.DEFAULT_ADMIN_CODE.encode())
        salt = row["value"].split("$")[0]
        return hmac.compare_digest(cls.hash_password(code, salt), row["value"])

    @classmethod
    def set_admin_code(cls, database_manager, new_code, confirm=None):
        """Let an admin choose their own access code. Returns (success, message)."""
        if len(new_code) < cls.MIN_ADMIN_CODE:
            return False, f"The access code must be at least {cls.MIN_ADMIN_CODE} characters."
        if confirm is not None and new_code != confirm:
            return False, "The codes do not match."
        database_manager.execute_query(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_code', ?)",
            (cls.hash_password(new_code),),
        )
        return True, "Admin access code saved."

    # ------------------------------------------------------ account management
    @classmethod
    def get_all_users(cls, database_manager):
        return database_manager.fetch_records(
            "SELECT user_id, username, role FROM users ORDER BY role, username"
        )

    @classmethod
    def delete_user(cls, database_manager, user_id):
        row = database_manager.fetch_one("SELECT * FROM users WHERE user_id = ?", (user_id,))
        if row is None:
            return False, "Account not found."
        if row["role"] == cls.ROLE_ADMIN:
            admins = database_manager.fetch_one(
                "SELECT COUNT(*) AS n FROM users WHERE role = ?", (cls.ROLE_ADMIN,)
            )["n"]
            if admins <= 1:
                return False, "You cannot delete the last administrator."
        database_manager.execute_query("DELETE FROM users WHERE user_id = ?", (user_id,))
        return True, f"Account '{row['username']}' deleted."
