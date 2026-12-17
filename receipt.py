"""Receipt class: builds the receipt text and saves it automatically to a monthly record file."""
import os

# Receipts are saved in a "receipts" folder next to the program files.
RECEIPT_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "receipts")


class Receipt:
    WIDTH = 40

    def __init__(self, transaction_id, date, plate, vehicle_type, slot, entry_time,
                 exit_time, duration, rate, fee, method, processed_by):
        self._transaction_id = transaction_id   # encapsulated (private) data
        self._date = date
        self._plate = plate
        self._vehicle_type = vehicle_type
        self._slot = slot
        self._entry_time = entry_time
        self._exit_time = exit_time
        self._duration = duration
        self._rate = rate
        self._fee = fee
        self._method = method
        self._processed_by = processed_by

    @property
    def transaction_id(self):
        return self._transaction_id

    @property
    def plate(self):
        return self._plate

    @property
    def fee(self):
        return self._fee

    def to_text(self):
        line, double = "-" * self.WIDTH, "=" * self.WIDTH
        return "\n".join([
            "    SMART PARKING MANAGEMENT SYSTEM",
            "           OFFICIAL RECEIPT",
            double,
            f"Receipt No   : {self._transaction_id:06d}",
            f"Date         : {self._date}",
            f"Vehicle      : {self._plate} ({self._vehicle_type})",
            f"Slot         : {self._slot}",
            f"Entry        : {self._entry_time}",
            f"Exit         : {self._exit_time}",
            f"Duration     : {self._duration}",
            f"Rate per hour: P{self._rate:.2f}",
            line,
            f"AMOUNT PAID  : P{self._fee:.2f}",
            f"Method       : {self._method}",
            f"Processed by : {self._processed_by}",
            double,
            "      Thank you and drive safe!",
        ])

    @staticmethod
    def record_path(date_text, folder=RECEIPT_FOLDER):
        """One record file per month, e.g. receipts/receipts_2026-12.txt (date_text = 'YYYY-MM-DD HH:MM')."""
        return os.path.join(folder, f"receipts_{date_text[:7]}.txt")

    def save_to_record(self, folder=RECEIPT_FOLDER):
        """Append this receipt to the monthly record file. Returns the file path.

        All receipts of a month share ONE small text file (about 1 KB per receipt),
        so this never fills up the laptop's storage with thousands of separate files.
        """
        os.makedirs(folder, exist_ok=True)
        path = self.record_path(self._date, folder)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(self.to_text() + "\n\n")
        return path
