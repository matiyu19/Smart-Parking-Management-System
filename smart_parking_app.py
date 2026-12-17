"""SmartParkingApp class: the Tkinter GUI that ties everything together."""
import csv
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from datetime import datetime

from database_manager import DatabaseManager
from user import User
from vehicle import Vehicle
from parking_space import ParkingSpace
from fee_calculator import FeeCalculator
from receipt import Receipt

FMT = "%Y-%m-%d %H:%M"
DATE_FMT = "%Y-%m-%d"
NAV, ACCENT, BG = "#12284c", "#2a6fe8", "#f4f6fa"
GREEN, RED, PURPLE, ORANGE = "#2f9e5b", "#e04444", "#6f4fc4", "#f0922b"
FONT = ("Segoe UI", 10)
TITLE = ("Segoe UI", 20, "bold")
TILE_COLORS = {"Parking Management": ACCENT, "Add Vehicle": GREEN, "Payments": ORANGE,
               "Reports": PURPLE, "Manage Users": "#3b4a6b", "Change Password": "#0f8b8d", "Logout": RED}


class SmartParkingApp:
    def __init__(self, root=None, database_path="parking.db"):
        self.root = root or tk.Tk()
        self.root.title("Smart Parking Management System")
        self.root.geometry("1366x768")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)
        self.database_manager = DatabaseManager(database_path)
        User.seed_default_operators(self.database_manager)  # admin + user
        self.fee_calculator = FeeCalculator(hourly_rate=20.0, minimum_fee=20.0,
                                            grace_minutes=15, daily_max=200.0)
        self.current_user = None
        self.login_role = User.ROLE_USER  # which login tab is showing
        self.content = None
        self.report_area = None
        self.report_from = tk.StringVar(master=self.root)
        self.report_to = tk.StringVar(master=self.root)
        self._current_report = None
        self._last_table = None  # (columns, rows) of the report on screen, for CSV export
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    # ------------------------------------------------------------ helpers
    def run(self):
        self.show_start()
        self.root.mainloop()

    def close(self):
        self.database_manager.close()
        self.root.destroy()

    def _clear_root(self):
        self.root.unbind("<Return>")
        for widget in self.root.winfo_children():
            widget.destroy()

    def _nav_items(self):
        """Menu entries depend on what the logged-in role is allowed to do."""
        u = self.current_user
        items = [("Home", self.show_dashboard)]
        if u.can("view_parking"):
            items.append(("Parking Management", self.open_parking_window))
        if u.can("add_vehicle"):
            items.append(("Add Vehicle", self.add_vehicle))
        if u.can("payments"):
            items.append(("Payments", self.payment))
        if u.can("reports"):
            items.append(("Reports", self.report))
        if u.can("manage_users"):
            items.append(("Manage Users", self.manage_users))
        if u.can("change_password"):
            items.append(("Change Password", self.change_password))
        items.append(("Logout", self.logout))
        return items

    def _require(self, feature):
        """Return True if the current user may use `feature`; otherwise warn and go Home."""
        if self.current_user and self.current_user.can(feature):
            return True
        messagebox.showwarning("Access denied", "Your account is not allowed to open this section.")
        if self.current_user:
            self.show_dashboard()
        return False

    def _build_layout(self, active):
        self._clear_root()
        sidebar = tk.Frame(self.root, bg=NAV, width=210)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text="P  Smart Parking\nManagement System", bg=NAV, fg="white",
                 font=("Segoe UI", 12, "bold"), pady=18).pack(fill="x")
        tk.Label(sidebar, text=f"{self.current_user.role.title()} account", bg=NAV, fg="#9fb3d9",
                 font=("Segoe UI", 9)).pack(pady=(0, 12))
        for name, command in self._nav_items():
            tk.Button(sidebar, text=name, anchor="w", padx=18, pady=9, bd=0, relief="flat",
                      bg=ACCENT if name == active else NAV, fg="white",
                      activebackground=ACCENT, activeforeground="white",
                      font=FONT, cursor="hand2", command=command).pack(fill="x", padx=8, pady=2)
        self.content = tk.Frame(self.root, bg=BG, padx=28, pady=22)
        self.content.pack(side="left", fill="both", expand=True)

    def _header(self, title, subtitle=""):
        tk.Label(self.content, text=title, bg=BG, fg=NAV, font=TITLE).pack(anchor="w")
        if subtitle:
            tk.Label(self.content, text=subtitle, bg=BG, fg="#4a5a78", font=FONT).pack(anchor="w", pady=(0, 14))

    def _stat_card(self, parent, title, value, color):
        card = tk.Frame(parent, bg="white", highlightbackground=color, highlightthickness=1, padx=16, pady=10)
        tk.Label(card, text=title, bg="white", fg="#4a5a78", font=FONT).pack(anchor="w")
        tk.Label(card, text=str(value), bg="white", fg=color, font=("Segoe UI", 18, "bold")).pack(anchor="w")
        return card

    def _counts(self):
        spaces = ParkingSpace.get_all(self.database_manager)
        occupied = sum(1 for s in spaces if s.get_status() == ParkingSpace.OCCUPIED)
        return len(spaces) - occupied, occupied, len(spaces)

    def _revenue(self, use_period=False):
        sql = "SELECT COALESCE(SUM(t.parking_fee), 0) AS total FROM transactions t WHERE t.payment_status = 'Paid'"
        params = []
        if use_period:
            extra, params = self._period_sql()
            sql += extra
        return self.database_manager.fetch_one(sql, params)["total"]

    # ------------------------------------------------- start / login / register
    def show_start(self):
        """Situational start: no accounts yet -> first-time admin setup, otherwise login."""
        if self.database_manager.has_users():
            self.show_login(self.login_role)
        else:
            self.show_register(first_run=True)

    def _auth_box(self, heading, subheading):
        self._clear_root()
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True)
        box = tk.Frame(outer, bg=BG)
        box.place(relx=0.5, rely=0.45, anchor="center")
        tk.Label(box, text="Smart Parking Management System", bg=BG, fg=NAV,
                 font=("Segoe UI", 22, "bold")).grid(row=0, column=0, columnspan=2, pady=(0, 6))
        tk.Label(box, text=heading, bg=BG, font=("Segoe UI", 16)).grid(row=1, column=0, columnspan=2)
        tk.Label(box, text=subheading, bg=BG, fg="#4a5a78", font=FONT).grid(row=2, column=0, columnspan=2, pady=(2, 16))
        return box

    def _field(self, box, row, label, show=None):
        tk.Label(box, text=label, bg=BG, font=FONT).grid(row=row, column=0, sticky="e", padx=(8, 2), pady=6)
        entry = ttk.Entry(box, width=32, show=show or "")
        entry.grid(row=row, column=1, pady=6, sticky="w")  # stick to the label side, not centered
        if show:
            self._eye_button(entry, show)
        return entry

    @staticmethod
    def _eye_button(entry, hidden_char="*"):
        """Eye button placed INSIDE the entry, on its right edge (same line). Click to show/hide."""
        button = tk.Button(entry, text="\U0001F441", bd=0, bg="white", activebackground="white",
                           cursor="hand2", font=("Segoe UI Emoji", 9), padx=2, pady=0)
        button.place(relx=1.0, x=-3, rely=0.5, anchor="e")

        def toggle():
            if str(entry.cget("show")) == "":
                entry.config(show=hidden_char)
                button.config(text="\U0001F441")      # eye = click to show
            else:
                entry.config(show="")
                button.config(text="\U0001F648")      # covered eyes = click to hide

        button.config(command=toggle)
        return button

    def show_login(self, role=None, message=""):
        """Two logins: an Admin tab and a User tab."""
        if role:
            self.login_role = role
        role = self.login_role
        is_admin = role == User.ROLE_ADMIN
        box = self._auth_box("Admin Login" if is_admin else "User Login",
                             message or ("Administrators only." if is_admin else "Sign in to continue."))
        tabs = tk.Frame(box, bg=BG)
        tabs.grid(row=3, column=0, columnspan=2, pady=(0, 10))
        for label, tab_role in (("Admin Login", User.ROLE_ADMIN), ("User Login", User.ROLE_USER)):
            active = tab_role == role
            tk.Button(tabs, text=label, bd=0, padx=22, pady=6, font=FONT, cursor="hand2",
                      bg=ACCENT if active else "#dfe6f3", fg="white" if active else NAV,
                      command=lambda r=tab_role: self.show_login(r)).pack(side="left", padx=2)
        username = self._field(box, 4, "Username:")
        password = self._field(box, 5, "Password:", show="*")
        login = lambda *_: self._do_login(username.get().strip(), password.get(), role)
        tk.Button(box, text="Login", bg=ACCENT, fg="white", bd=0, padx=40, pady=7,
                  font=FONT, cursor="hand2", command=login).grid(row=6, column=1, pady=(16, 8), sticky="w")
        if is_admin:
            tk.Button(box, text="No account yet? Register as Admin", fg=ACCENT, bg=BG, bd=0, font=FONT,
                      cursor="hand2", activebackground=BG,
                      command=lambda: self.show_register(False, User.ROLE_ADMIN)).grid(row=7, column=1, sticky="w")
        else:  # user accounts are created only by an admin (Manage Users)
            tk.Label(box, text="No account? Ask an administrator to create one for you.", bg=BG,
                     fg="#7a869e", font=("Segoe UI", 9)).grid(row=7, column=1, sticky="w")
        self.root.bind("<Return>", login)
        username.focus()

    def show_register(self, first_run=False, role=None):
        """Admin sign-up (users cannot self-register; an admin creates their account)."""
        role = User.ROLE_ADMIN if first_run else (role or self.login_role)
        if role != User.ROLE_ADMIN:
            self.show_login(User.ROLE_USER)
            return
        if first_run:
            box = self._auth_box("Create Administrator Account",
                                 "First-time setup: you will be the administrator and choose the admin access code.")
        else:
            box = self._auth_box("Register Admin Account", "Ask an existing admin for the admin access code.")
        username = self._field(box, 3, "Username:")
        password = self._field(box, 4, "Password:", show="*")
        confirm = self._field(box, 5, "Confirm Password:", show="*")
        code = self._field(box, 6, "Create Admin Code:" if first_run else "Admin Access Code:", show="*")
        tk.Label(box, text=f"Username {User.MIN_USERNAME}+ characters, password {User.MIN_PASSWORD}+ characters.",
                 bg=BG, fg="#7a869e", font=("Segoe UI", 9)).grid(row=7, column=1, sticky="w")
        submit = lambda *_: self._do_register(username.get(), password.get(), confirm.get(),
                                              first_run, role, code.get())
        tk.Button(box, text="Create Account" if first_run else "Register", bg=GREEN, fg="white", bd=0,
                  padx=30, pady=7, font=FONT, cursor="hand2", command=submit
                  ).grid(row=8, column=1, pady=(14, 8), sticky="w")
        if not first_run:  # situational: nothing to go back to during first-time setup
            tk.Button(box, text="Back to Login", fg=ACCENT, bg=BG, bd=0, font=FONT, cursor="hand2",
                      activebackground=BG, command=lambda: self.show_login(role)
                      ).grid(row=9, column=1, sticky="w")
        self.root.bind("<Return>", submit)
        username.focus()

    def _do_register(self, username, password, confirm, first_run, role, admin_code=None):
        if first_run:
            if len(admin_code or "") < User.MIN_ADMIN_CODE:
                messagebox.showwarning("Cannot register",
                                       f"Create an admin access code of at least {User.MIN_ADMIN_CODE} characters.")
                return
            ok, result = User.register(self.database_manager, username, password, confirm, None)
            if ok:
                User.set_admin_code(self.database_manager, admin_code)
        else:
            ok, result = User.register(self.database_manager, username, password, confirm, role, admin_code)
        if not ok:
            messagebox.showwarning("Cannot register", result)
            return
        self.show_login(result, f"Account created ({result}). Please log in.")

    def _do_login(self, username, password, role):
        user = User(self.database_manager)
        if user.login(username, password, role):
            self.current_user = user
            if User.is_default_password(username, password):
                messagebox.showwarning("Change your password",
                                       "You are using a default password. Please change it now.")
                self.change_password()
            else:
                self.show_dashboard()
        else:
            messagebox.showerror("Login failed", user.last_error)

    def logout(self):
        if self.current_user:
            self.current_user.logout()
        self.current_user = None
        self.show_start()

    # ---------------------------------------------------------- dashboard
    def show_dashboard(self):
        self._build_layout("Home")
        u = self.current_user
        self._header("Welcome to Smart Parking Management System",
                     f"Logged in as {u.username} ({u.role.title()})")
        available, occupied, total = self._counts()
        cards = [("Available", available, GREEN), ("Occupied", occupied, RED), ("Total Spaces", total, NAV)]
        if u.can("reports"):  # revenue is only shown to admins
            cards.append(("Revenue", f"P{self._revenue():,.2f}", PURPLE))
        row = tk.Frame(self.content, bg=BG)
        row.pack(fill="x", pady=(0, 18))
        for i, (t, v, c) in enumerate(cards):
            self._stat_card(row, t, v, c).grid(row=0, column=i, padx=6, sticky="ew")
            row.columnconfigure(i, weight=1)
        grid = tk.Frame(self.content, bg=BG)
        grid.pack(pady=10)
        tiles = [(name, cmd) for name, cmd in self._nav_items() if name != "Home"]
        for i, (text, cmd) in enumerate(tiles):
            tk.Button(grid, text=text, bg=TILE_COLORS.get(text, ACCENT), fg="white", bd=0, width=20, height=4,
                      font=("Segoe UI", 11, "bold"), cursor="hand2", command=cmd
                      ).grid(row=i // 3, column=i % 3, padx=8, pady=8)

    def open_parking_window(self):
        if not self._require("view_parking"):
            return
        self._build_layout("Parking Management")
        self._header("Parking Management", "View and manage parking slots.")
        available, occupied, total = self._counts()
        row = tk.Frame(self.content, bg=BG)
        row.pack(fill="x")
        for i, (t, v, c) in enumerate([("Available", available, GREEN), ("Occupied", occupied, RED), ("Total Slots", total, NAV)]):
            self._stat_card(row, t, v, c).grid(row=0, column=i, padx=6, sticky="ew")
            row.columnconfigure(i, weight=1)
        grid = tk.Frame(self.content, bg=BG)
        grid.pack(pady=18, anchor="w")
        for i, space in enumerate(ParkingSpace.get_all(self.database_manager)):
            free = space.get_status() == ParkingSpace.AVAILABLE
            tile = tk.Label(grid, text=f"{space.space_number}\n{space.get_status()}", width=12, height=4,
                            bg="#dff3e6" if free else "#f9dcdc", fg="#1d6b3c" if free else "#a52020",
                            font=("Segoe UI", 10, "bold"), cursor="hand2", relief="flat")
            tile.grid(row=i // 5, column=i % 5, padx=6, pady=6)
            tile.bind("<Button-1>", lambda _e, s=space: self._show_space_info(s))
        if self.current_user.can("add_space"):  # admin only
            tk.Button(self.content, text="+ Add Parking Space", bg=ACCENT, fg="white", bd=0, padx=14, pady=6,
                      font=FONT, cursor="hand2", command=self._add_space).pack(anchor="w")

    def _add_space(self):
        if not self._require("add_space"):
            return
        ParkingSpace.add_space(self.database_manager)
        self.open_parking_window()

    def _show_space_info(self, space):
        if space.get_status() == ParkingSpace.AVAILABLE:
            messagebox.showinfo(f"Slot {space.space_number}", "This slot is available.")
            return
        row = self.database_manager.fetch_one(
            """SELECT v.plate_number, v.vehicle_type, s.entry_time FROM parking_sessions s
               JOIN vehicles v ON v.vehicle_id = s.vehicle_id
               WHERE s.space_id = ? AND s.exit_time IS NULL""", (space.space_id,))
        if row:
            messagebox.showinfo(f"Slot {space.space_number}",
                                f"Vehicle: {row['plate_number']} ({row['vehicle_type']})\nEntry: {row['entry_time']}")

    def add_vehicle(self):
        if not self._require("add_vehicle"):
            return
        self._build_layout("Add Vehicle")
        self._header("Add Vehicle", "Register a new vehicle to the parking system.")
        is_admin = self.current_user.is_admin()
        form = tk.Frame(self.content, bg="white", padx=24, pady=20, highlightbackground="#d5dbe8", highlightthickness=1)
        form.pack(anchor="w")
        plate, vtype = tk.StringVar(), tk.StringVar(value="Car")
        entry, slot = tk.StringVar(value=datetime.now().strftime(FMT)), tk.StringVar()
        hint = tk.StringVar()
        free_slots = [s.space_number for s in ParkingSpace.get_available(self.database_manager)]

        plate_entry = ttk.Entry(form, textvariable=plate, width=36)
        type_box = ttk.Combobox(form, textvariable=vtype, values=["Car", "Motorcycle", "Truck"], state="readonly", width=34)
        hint_label = tk.Label(form, textvariable=hint, bg="white", fg="#4a5a78", font=("Segoe UI", 9))

        def check_plate(*_):
            """Situational: bad format / already parked / returning plate (reuse type) / new plate."""
            text = plate.get().strip()
            if len(text) < 3:
                hint.set("")
                return
            if not Vehicle.is_valid_plate(text):
                hint.set("Use 3-10 letters or numbers (spaces and dashes allowed), e.g. ABC-123.")
                hint_label.config(fg=ORANGE)
                return
            if Vehicle.is_currently_parked(self.database_manager, text):
                hint.set("This vehicle is already parked.")
                hint_label.config(fg=RED)
                return
            known = Vehicle.find_by_plate(self.database_manager, text)
            if known:
                vtype.set(known.vehicle_type)
                hint.set(f"Returning vehicle - saved type: {known.vehicle_type}.")
                hint_label.config(fg=GREEN)
            else:
                hint.set("New vehicle - it will be registered.")
                hint_label.config(fg=ACCENT)

        plate_entry.bind("<FocusOut>", check_plate)
        plate_entry.bind("<KeyRelease>", check_plate)

        bold = ("Segoe UI", 10, "bold")
        tk.Label(form, text="Vehicle Number", bg="white", font=bold).grid(row=0, column=0, sticky="w", pady=(8, 0))
        plate_entry.grid(row=1, column=0, sticky="w")
        hint_label.grid(row=2, column=0, sticky="w")
        tk.Label(form, text="Vehicle Type", bg="white", font=bold).grid(row=3, column=0, sticky="w", pady=(8, 0))
        type_box.grid(row=4, column=0, sticky="w")
        # Situational: only admins may change the entry time; for users it is the current time, locked.
        tk.Label(form, text="Entry Time (YYYY-MM-DD HH:MM)" if is_admin else "Entry Time (automatic)",
                 bg="white", font=bold).grid(row=5, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(form, textvariable=entry, width=36,
                  state="normal" if is_admin else "readonly").grid(row=6, column=0, sticky="w")
        tk.Label(form, text="Parking Slot", bg="white", font=bold).grid(row=7, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(form, textvariable=slot, values=free_slots, state="readonly", width=34).grid(row=8, column=0, sticky="w")

        buttons = tk.Frame(form, bg="white")
        buttons.grid(row=9, column=0, sticky="w", pady=(16, 0))
        tk.Button(buttons, text="Register Vehicle", bg=ACCENT, fg="white", bd=0, padx=16, pady=6, font=FONT,
                  cursor="hand2", command=lambda: self._register(plate.get(), vtype.get(), entry.get(), slot.get())).pack(side="left")
        tk.Button(buttons, text="Clear", bd=0, padx=16, pady=6, font=FONT, cursor="hand2",
                  command=self.add_vehicle).pack(side="left", padx=8)
        if not free_slots:  # situational: no free slot -> explain instead of silently failing
            tk.Label(self.content, text="No parking slots are available. Free one up in Payments, or add a space in Parking Management.",
                     bg=BG, fg=RED, font=FONT).pack(anchor="w", pady=8)

    def _register(self, plate, vehicle_type, entry_time, slot_number):
        plate = plate.strip().upper()
        if not plate or not slot_number:
            messagebox.showwarning("Missing data", "Enter a vehicle number and choose a parking slot.")
            return
        if not Vehicle.is_valid_plate(plate):
            messagebox.showwarning("Invalid vehicle number",
                                   "Use 3-10 letters or numbers (spaces and dashes allowed), e.g. ABC-123.")
            return
        if self.current_user.is_admin():
            try:
                entry = datetime.strptime(entry_time.strip(), FMT)
            except ValueError:
                messagebox.showwarning("Invalid time", f"Entry time must look like {datetime.now().strftime(FMT)}.")
                return
            if entry > datetime.now():
                messagebox.showwarning("Invalid time", "Entry time cannot be in the future.")
                return
        else:
            entry = datetime.now().replace(second=0, microsecond=0)
        if Vehicle.is_currently_parked(self.database_manager, plate):
            messagebox.showwarning("Already parked", f"{plate} is already parked.")
            return
        space = ParkingSpace.get_by_number(self.database_manager, slot_number)
        if space is None or space.get_status() != ParkingSpace.AVAILABLE:
            messagebox.showwarning("Slot unavailable", "That slot is no longer available.")
            return
        vehicle = Vehicle.create(plate, vehicle_type)
        vehicle_id = vehicle.register_vehicle(self.database_manager)
        self.database_manager.save_record(
            "INSERT INTO parking_sessions (vehicle_id, space_id, entry_time) VALUES (?, ?, ?)",
            (vehicle_id, space.space_id, entry.strftime(FMT)))
        space.mark_occupied()
        messagebox.showinfo("Registered", f"{plate} parked at slot {slot_number}.")
        self.open_parking_window()

    def payment(self):
        if not self._require("payments"):
            return
        self._build_layout("Payments")
        self._header("Payment", "Calculate parking fee and record payment.")
        calc = self.fee_calculator
        rows = self.database_manager.fetch_records(
            """SELECT s.session_id, s.space_id, s.entry_time, v.plate_number, v.vehicle_type, p.space_number
               FROM parking_sessions s JOIN vehicles v ON v.vehicle_id = s.vehicle_id
               JOIN parking_spaces p ON p.space_id = s.space_id
               WHERE s.exit_time IS NULL ORDER BY s.entry_time""")
        active = {f"{r['plate_number']} (Slot {r['space_number']})": r for r in rows}
        v = {k: tk.StringVar() for k in ("vehicle", "type", "slot", "entry", "duration", "rate", "total")}
        method, status = tk.StringVar(value="Cash"), tk.StringVar(value="Pending")
        state = {"row": None}

        def on_select(*_):
            row = active.get(v["vehicle"].get())
            if row is None:
                return
            entry, now = datetime.strptime(row["entry_time"], FMT), datetime.now()
            fee = calc.calculate_fee(entry, now, row["vehicle_type"])
            minutes = calc.minutes_parked(entry, now)
            note = "free - grace period" if fee == 0 else f"{calc.billable_hours(entry, now)} hr billed"
            state["row"] = row
            v["type"].set(row["vehicle_type"])
            v["slot"].set(row["space_number"])
            v["entry"].set(row["entry_time"])
            v["duration"].set(f"{calc.format_minutes(minutes)} ({note})")
            v["rate"].set(f"P{calc.get_rate(row['vehicle_type']):.2f}")
            v["total"].set(f"P{fee:.2f}")
            status.set("Pending")

        def pay():
            row = state["row"]
            if row is None:
                messagebox.showwarning("No vehicle", "Select a parked vehicle first.")
                return
            entry, now = datetime.strptime(row["entry_time"], FMT), datetime.now()
            fee = calc.calculate_fee(entry, now, row["vehicle_type"])  # recomputed at the moment of payment
            if not messagebox.askyesno("Confirm payment",
                                       f"Vehicle: {row['plate_number']}\nTotal amount: P{fee:.2f}\n\nRecord this payment?"):
                return
            now_text = now.strftime(FMT)
            transaction_id = self.database_manager.save_record(
                """INSERT INTO transactions (session_id, parking_fee, payment_method, payment_status,
                                             payment_time, processed_by)
                   VALUES (?, ?, ?, 'Paid', ?, ?)""",
                (row["session_id"], fee, method.get(), now_text, self.current_user.username))
            self.database_manager.execute_query(
                "UPDATE parking_sessions SET exit_time = ? WHERE session_id = ?", (now_text, row["session_id"]))
            ParkingSpace(self.database_manager, row["space_id"], row["space_number"]).mark_available()
            receipt = Receipt(transaction_id, now_text, row["plate_number"], row["vehicle_type"],
                              row["space_number"], row["entry_time"], now_text,
                              calc.format_minutes(calc.minutes_parked(entry, now)),
                              calc.get_rate(row["vehicle_type"]), fee, method.get(),
                              self.current_user.username)
            try:
                saved_path = receipt.save_to_record()
            except OSError:
                saved_path = None
            self.payment()
            self._show_receipt(receipt, saved_path)

        body = tk.Frame(self.content, bg=BG)
        body.pack(fill="x")
        left = tk.LabelFrame(body, text=" Vehicle Details ", bg="white", padx=14, pady=10, font=("Segoe UI", 10, "bold"))
        right = tk.LabelFrame(body, text=" Payment Details ", bg="white", padx=14, pady=10, font=("Segoe UI", 10, "bold"))
        left.grid(row=0, column=0, padx=(0, 10), sticky="nsew")
        right.grid(row=0, column=1, sticky="nsew")
        combo = ttk.Combobox(left, textvariable=v["vehicle"], values=list(active), state="readonly", width=28)
        combo.bind("<<ComboboxSelected>>", on_select)
        tk.Label(left, text="Parked Vehicle", bg="white").grid(row=0, column=0, sticky="w", pady=4)
        combo.grid(row=0, column=1, pady=4)
        for i, (label, key) in enumerate([("Vehicle Type", "type"), ("Parking Slot", "slot"), ("Entry Time", "entry")], start=1):
            tk.Label(left, text=label, bg="white").grid(row=i, column=0, sticky="w", pady=4)
            ttk.Entry(left, textvariable=v[key], state="readonly", width=31).grid(row=i, column=1, pady=4)
        for i, (label, key) in enumerate([("Parking Duration", "duration"), ("Rate per Hour", "rate"), ("Total Amount", "total")]):
            tk.Label(right, text=label, bg="white").grid(row=i, column=0, sticky="w", pady=4)
            ttk.Entry(right, textvariable=v[key], state="readonly", width=30).grid(row=i, column=1, pady=4)
        tk.Label(right, text="Payment Method", bg="white").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Combobox(right, textvariable=method, values=["Cash", "Card"], state="readonly", width=27).grid(row=3, column=1, pady=4)
        tk.Label(right, text="Payment Status", bg="white").grid(row=4, column=0, sticky="w", pady=4)
        ttk.Entry(right, textvariable=status, state="readonly", width=30).grid(row=4, column=1, pady=4)
        tk.Button(self.content, text="Pay", bg=ACCENT, fg="white", bd=0, padx=30, pady=7, font=FONT,
                  cursor="hand2", command=pay).pack(anchor="e", pady=14)
        tk.Label(self.content, text=f"First {calc.grace_minutes} minutes are free. Daily maximum: P{calc.daily_max:,.2f} (cars).",
                 bg=BG, fg="#7a869e", font=("Segoe UI", 9)).pack(anchor="w")
        if not active:
            tk.Label(self.content, text="No vehicles are currently parked.", bg=BG, fg="#4a5a78", font=FONT).pack(anchor="w")

    def _show_receipt(self, receipt, saved_path=None):
        """Receipt window. The receipt is already saved automatically; the button saves an extra copy."""
        text = receipt.to_text()
        win = tk.Toplevel(self.root)
        win.title("Receipt")
        win.configure(bg="white")
        win.resizable(False, False)
        box = tk.Text(win, width=42, height=text.count("\n") + 2, font=("Consolas", 10), bd=0, bg="white")
        box.insert("1.0", text)
        box.config(state="disabled")
        box.pack(padx=16, pady=(16, 6))
        if saved_path:
            tk.Label(win, text=f"Saved automatically: {saved_path}", bg="white", fg=GREEN,
                     font=("Segoe UI", 8), wraplength=330, justify="left").pack(padx=16)
        else:
            tk.Label(win, text="Could not save the receipt record automatically.", bg="white", fg=RED,
                     font=("Segoe UI", 8)).pack(padx=16)

        def save_copy():
            path = filedialog.asksaveasfilename(
                parent=win, defaultextension=".txt", filetypes=[("Text file", "*.txt")],
                initialfile=f"receipt_{receipt.transaction_id:06d}_{receipt.plate}.txt")
            if path:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text + "\n")
                messagebox.showinfo("Receipt", "Copy saved.", parent=win)

        bar = tk.Frame(win, bg="white")
        bar.pack(pady=(8, 14))
        tk.Button(bar, text="Save a Copy", bg=ACCENT, fg="white", bd=0, padx=14, pady=6, font=FONT,
                  cursor="hand2", command=save_copy).pack(side="left", padx=4)
        tk.Button(bar, text="Close", bd=0, padx=14, pady=6, font=FONT, cursor="hand2",
                  command=win.destroy).pack(side="left", padx=4)
        win.transient(self.root)
        win.grab_set()

    def change_password(self):
        if not self._require("change_password"):
            return
        self._build_layout("Change Password")
        self._header("Change Password", f"Account: {self.current_user.username}")
        form = tk.Frame(self.content, bg="white", padx=24, pady=20, highlightbackground="#d5dbe8", highlightthickness=1)
        form.pack(anchor="w")
        fields = []
        for i, label in enumerate(("Current Password", "New Password", "Confirm New Password")):
            tk.Label(form, text=label, bg="white", font=("Segoe UI", 10, "bold")).grid(row=i * 2, column=0, sticky="w", pady=(8, 0))
            entry = ttk.Entry(form, width=36, show="*")
            entry.grid(row=i * 2 + 1, column=0, sticky="w")
            self._eye_button(entry, "*")
            fields.append(entry)
        tk.Label(form, text=f"At least {User.MIN_PASSWORD} characters.", bg="white", fg="#7a869e",
                 font=("Segoe UI", 9)).grid(row=6, column=0, sticky="w", pady=(6, 0))

        def save(*_):
            ok, message = self.current_user.change_password(*(f.get() for f in fields))
            if not ok:
                messagebox.showwarning("Change password", message)
                return
            messagebox.showinfo("Change password", "Your password was changed.")
            self.show_dashboard()

        tk.Button(form, text="Save Password", bg=ACCENT, fg="white", bd=0, padx=16, pady=6, font=FONT,
                  cursor="hand2", command=save).grid(row=7, column=0, sticky="w", pady=(14, 0))
        self.root.bind("<Return>", save)
        fields[0].focus()

    def manage_users(self):
        if not self._require("manage_users"):
            return
        self._build_layout("Manage Users")
        self._header("Manage Users", "Create and remove Admin and User accounts.")
        tree = ttk.Treeview(self.content, columns=("ID", "Username", "Role"), show="headings", height=5)
        for c, w in (("ID", 60), ("Username", 220), ("Role", 140)):
            tree.heading(c, text=c)
            tree.column(c, anchor="w", width=w)
        for r in User.get_all_users(self.database_manager):
            tree.insert("", "end", values=(r["user_id"], r["username"], r["role"].title()))
        tree.pack(fill="x")

        def delete_selected():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("No selection", "Select an account to delete.")
                return
            user_id, name, _role = tree.item(selected[0], "values")
            if int(user_id) == self.current_user.user_id:
                messagebox.showwarning("Not allowed", "You cannot delete the account you are logged in with.")
                return
            if not messagebox.askyesno("Delete account", f"Delete account '{name}'?"):
                return
            ok, msg = User.delete_user(self.database_manager, int(user_id))
            (messagebox.showinfo if ok else messagebox.showwarning)("Delete account", msg)
            self.manage_users()

        def reset_selected():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("No selection", "Select an account to reset.")
                return
            user_id, name, _role = tree.item(selected[0], "values")
            new_password = simpledialog.askstring("Reset password", f"New password for '{name}':",
                                                  show="*", parent=self.root)
            if new_password is None:
                return
            ok, msg = User.reset_password(self.database_manager, int(user_id), new_password, new_password)
            (messagebox.showinfo if ok else messagebox.showwarning)("Reset password", msg)

        buttons = tk.Frame(self.content, bg=BG)
        buttons.pack(anchor="w", pady=(8, 14))
        tk.Button(buttons, text="Delete Selected", bg=RED, fg="white", bd=0, padx=14, pady=6,
                  font=FONT, cursor="hand2", command=delete_selected).pack(side="left")
        tk.Button(buttons, text="Reset Password", bg=NAV, fg="white", bd=0, padx=14, pady=6,
                  font=FONT, cursor="hand2", command=reset_selected).pack(side="left", padx=8)

        forms = tk.Frame(self.content, bg=BG)
        forms.pack(anchor="w", fill="x")
        form = tk.LabelFrame(forms, text=" New Account ", bg="white", padx=14, pady=10,
                             font=("Segoe UI", 10, "bold"))
        form.grid(row=0, column=0, sticky="n")
        code_box = tk.LabelFrame(forms, text=" Admin Access Code ", bg="white", padx=14, pady=10,
                                 font=("Segoe UI", 10, "bold"))
        code_box.grid(row=0, column=1, sticky="n", padx=(12, 0))
        new_code, confirm_code = tk.StringVar(), tk.StringVar()
        for i, (label, var) in enumerate([("New Code", new_code), ("Confirm Code", confirm_code)]):
            tk.Label(code_box, text=label, bg="white").grid(row=i, column=0, sticky="w", pady=4)
            code_field = ttk.Entry(code_box, textvariable=var, show="*", width=22)
            code_field.grid(row=i, column=1, pady=4, padx=8, sticky="w")
            self._eye_button(code_field, "*")

        def save_code():
            ok, msg = User.set_admin_code(self.database_manager, new_code.get(), confirm_code.get())
            (messagebox.showinfo if ok else messagebox.showwarning)("Admin access code", msg)
            if ok:
                new_code.set("")
                confirm_code.set("")

        tk.Button(code_box, text="Save Access Code", bg=ACCENT, fg="white", bd=0, padx=14, pady=6, font=FONT,
                  cursor="hand2", command=save_code).grid(row=2, column=1, sticky="w", padx=8, pady=(8, 0))
        tk.Label(code_box, text="Share it only with people who\nshould become administrators.", bg="white",
                 fg="#7a869e", font=("Segoe UI", 9), justify="left").grid(row=3, column=0, columnspan=2,
                                                                         sticky="w", pady=(8, 0))

        username, password, confirm = tk.StringVar(), tk.StringVar(), tk.StringVar()
        role = tk.StringVar(value=User.ROLE_USER)
        for i, (label, var, show) in enumerate([("Username", username, None), ("Password", password, "*"),
                                                ("Confirm Password", confirm, "*")]):
            tk.Label(form, text=label, bg="white").grid(row=i, column=0, sticky="w", pady=4)
            field = ttk.Entry(form, textvariable=var, show=show or "", width=30)
            field.grid(row=i, column=1, pady=4, padx=8, sticky="w")
            if show:
                self._eye_button(field, show)
        tk.Label(form, text="Role", bg="white").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Combobox(form, textvariable=role, values=[User.ROLE_ADMIN, User.ROLE_USER], state="readonly",
                     width=27).grid(row=3, column=1, pady=4, padx=8)

        def create():
            ok, result = User.register(self.database_manager, username.get(), password.get(), confirm.get(),
                                       role.get(), skip_code_check=True)
            if not ok:
                messagebox.showwarning("Cannot create account", result)
                return
            messagebox.showinfo("Account created", f"{username.get().strip()} was created as {result}.")
            self.manage_users()

        tk.Button(form, text="Create Account", bg=GREEN, fg="white", bd=0, padx=16, pady=6, font=FONT,
                  cursor="hand2", command=create).grid(row=4, column=1, sticky="w", pady=(8, 0), padx=8)

    def report(self):
        if not self._require("reports"):
            return
        self._build_layout("Reports")
        self._header("Reports", "View, filter and export system reports.")
        self.report_from.set("")
        self.report_to.set("")
        bar = tk.Frame(self.content, bg=BG)
        bar.pack(fill="x", pady=(0, 8))
        reports = [("Vehicle Report", ACCENT, self._vehicle_report), ("Parking Slot Report", GREEN, self._slot_report),
                   ("Payment Report", PURPLE, self._payment_report), ("Summary Report", ORANGE, self._summary_report)]
        for text, color, cmd in reports:
            tk.Button(bar, text=text, bg=color, fg="white", bd=0, padx=14, pady=8, font=FONT, cursor="hand2",
                      command=lambda fn=cmd: self._open_report(fn)).pack(side="left", padx=(0, 8))

        filters = tk.Frame(self.content, bg=BG)
        filters.pack(fill="x", pady=(0, 8))
        tk.Label(filters, text="From (YYYY-MM-DD)", bg=BG, font=("Segoe UI", 9)).pack(side="left")
        ttk.Entry(filters, textvariable=self.report_from, width=12).pack(side="left", padx=(4, 10))
        tk.Label(filters, text="To", bg=BG, font=("Segoe UI", 9)).pack(side="left")
        ttk.Entry(filters, textvariable=self.report_to, width=12).pack(side="left", padx=(4, 10))
        tk.Button(filters, text="Apply", bg=NAV, fg="white", bd=0, padx=12, pady=4, font=FONT, cursor="hand2",
                  command=self._apply_filter).pack(side="left", padx=2)
        tk.Button(filters, text="Clear", bd=0, padx=12, pady=4, font=FONT, cursor="hand2",
                  command=self._clear_filter).pack(side="left", padx=2)
        tk.Button(filters, text="Backup Database", bd=0, padx=12, pady=4, font=FONT, cursor="hand2",
                  command=self._backup_database).pack(side="right", padx=2)
        tk.Button(filters, text="Export CSV", bg=GREEN, fg="white", bd=0, padx=12, pady=4, font=FONT,
                  cursor="hand2", command=self._export_csv).pack(side="right", padx=2)
        tk.Label(self.content, text="The date filter applies to the Payment and Summary reports.", bg=BG,
                 fg="#7a869e", font=("Segoe UI", 9)).pack(anchor="w")

        self.report_area = tk.Frame(self.content, bg=BG)
        self.report_area.pack(fill="both", expand=True, pady=(6, 0))
        self._open_report(self._summary_report)

    def _open_report(self, report_function):
        self._current_report = report_function
        report_function()

    def _apply_filter(self):
        for text in (self.report_from.get().strip(), self.report_to.get().strip()):
            if text:
                try:
                    datetime.strptime(text, DATE_FMT)
                except ValueError:
                    messagebox.showwarning("Invalid date", "Dates must look like 2026-12-31.")
                    return
        if self._current_report:
            self._current_report()

    def _clear_filter(self):
        self.report_from.set("")
        self.report_to.set("")
        if self._current_report:
            self._current_report()

    def _period_sql(self, column="t.payment_time"):
        """SQL fragment + parameters for the From/To date filter."""
        clauses, params = [], []
        start, end = self.report_from.get().strip(), self.report_to.get().strip()
        if start:
            clauses.append(f"substr({column}, 1, 10) >= ?")
            params.append(start)
        if end:
            clauses.append(f"substr({column}, 1, 10) <= ?")
            params.append(end)
        return ("".join(f" AND {c}" for c in clauses)), params

    def _show_table(self, columns, rows, footer=""):
        for w in self.report_area.winfo_children():
            w.destroy()
        data = [[r[k] for k in range(len(columns))] for r in rows]
        self._last_table = (columns, data)
        tree = ttk.Treeview(self.report_area, columns=columns, show="headings", height=12)
        for c in columns:
            tree.heading(c, text=c)
            tree.column(c, anchor="w", width=max(80, 760 // len(columns)))
        for r in data:
            tree.insert("", "end", values=r)
        tree.pack(fill="both", expand=True)
        if footer:
            tk.Label(self.report_area, text=footer, bg=BG, fg=NAV, font=("Segoe UI", 11, "bold")).pack(anchor="e", pady=8)

    def _vehicle_report(self):
        rows = self.database_manager.fetch_records(
            "SELECT vehicle_id, plate_number, vehicle_type FROM vehicles ORDER BY vehicle_id")
        self._show_table(("ID", "Plate Number", "Type"), rows)

    def _slot_report(self):
        rows = self.database_manager.fetch_records(
            """SELECT p.space_number, p.status, COALESCE(v.plate_number, '-') FROM parking_spaces p
               LEFT JOIN parking_sessions s ON s.space_id = p.space_id AND s.exit_time IS NULL
               LEFT JOIN vehicles v ON v.vehicle_id = s.vehicle_id ORDER BY p.space_number""")
        self._show_table(("Slot", "Status", "Vehicle"), rows)

    def _payment_report(self):
        extra, params = self._period_sql()
        rows = self.database_manager.fetch_records(
            f"""SELECT t.transaction_id, v.plate_number, printf('P%.2f', t.parking_fee), t.payment_method,
                       t.payment_status, t.payment_time, COALESCE(t.processed_by, '-')
                FROM transactions t
                JOIN parking_sessions s ON s.session_id = t.session_id
                JOIN vehicles v ON v.vehicle_id = s.vehicle_id
                WHERE 1 = 1 {extra} ORDER BY t.transaction_id DESC""", params)
        self._show_table(("ID", "Vehicle", "Fee", "Method", "Status", "Time", "Processed By"), rows,
                         f"Total Revenue: P{self._revenue(use_period=True):,.2f}")

    def _summary_report(self):
        available, occupied, total = self._counts()
        extra, params = self._period_sql()
        vehicles = self.database_manager.fetch_one("SELECT COUNT(*) AS n FROM vehicles")["n"]
        payments = self.database_manager.fetch_one(
            f"SELECT COUNT(*) AS n FROM transactions t WHERE 1 = 1 {extra}", params)["n"]
        rows = [("Total Parking Spaces", total), ("Available", available), ("Occupied", occupied),
                ("Registered Vehicles", vehicles), ("Completed Payments", payments),
                ("Total Revenue", f"P{self._revenue(use_period=True):,.2f}")]
        start, end = self.report_from.get().strip(), self.report_to.get().strip()
        if start or end:
            rows.append(("Period", f"{start or 'beginning'} to {end or 'today'}"))
        self._show_table(("Item", "Value"), rows)

    def _export_csv(self):
        if not self._last_table:
            messagebox.showwarning("Export CSV", "Open a report first.")
            return
        columns, data = self._last_table
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV file", "*.csv")],
            initialfile=f"report_{datetime.now():%Y%m%d_%H%M}.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(data)
        messagebox.showinfo("Export CSV", "Report exported.")

    def _backup_database(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".db", filetypes=[("SQLite database", "*.db")],
            initialfile=f"parking_backup_{datetime.now():%Y%m%d_%H%M}.db")
        if not path:
            return
        try:
            self.database_manager.backup(path)
        except OSError as error:
            messagebox.showerror("Backup failed", str(error))
            return
        messagebox.showinfo("Backup Database", "Backup saved.")
