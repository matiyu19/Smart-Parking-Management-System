"""FeeCalculator class: hourly rate, grace period and daily maximum."""
import math

from vehicle import Vehicle


class FeeCalculator:
    def __init__(self, hourly_rate=20.0, minimum_fee=20.0, grace_minutes=15, daily_max=200.0):
        self.hourly_rate = hourly_rate
        self.minimum_fee = minimum_fee
        self.grace_minutes = grace_minutes   # parked this long or less = free
        self.daily_max = daily_max           # most a car pays for one 24-hour block

    def _multiplier(self, vehicle_type):
        """Polymorphism: each Vehicle subclass supplies its own multiplier."""
        return Vehicle.create("XXX", vehicle_type).rate_multiplier()

    def get_rate(self, vehicle_type="Car"):
        return self.hourly_rate * self._multiplier(vehicle_type)

    def get_daily_max(self, vehicle_type="Car"):
        return self.daily_max * self._multiplier(vehicle_type)

    @staticmethod
    def minutes_parked(entry_time, exit_time):
        return max(int((exit_time - entry_time).total_seconds() // 60), 0)

    @staticmethod
    def billable_hours(entry_time, exit_time):
        """Round any started hour up; at least 1 hour."""
        seconds = max((exit_time - entry_time).total_seconds(), 0)
        return max(1, math.ceil(seconds / 3600))

    @staticmethod
    def format_minutes(minutes):
        hours, mins = divmod(minutes, 60)
        if hours and mins:
            return f"{hours}h {mins}m"
        return f"{hours}h" if hours else f"{mins}m"

    def calculate_fee(self, entry_time, exit_time, vehicle_type="Car"):
        minutes = self.minutes_parked(entry_time, exit_time)
        if minutes <= self.grace_minutes:
            return 0.0
        rate = self.get_rate(vehicle_type)
        cap = self.get_daily_max(vehicle_type)
        days, remaining_hours = divmod(math.ceil(minutes / 60), 24)
        fee = days * cap + min(remaining_hours * rate, cap)
        return max(self.minimum_fee * self._multiplier(vehicle_type), fee)
