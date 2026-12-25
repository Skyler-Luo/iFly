"""按机型布局统一计算选座范围和舱位余量。"""
import re
from math import ceil


class SeatLayout:
    def __init__(self, capacity, seat_rows, seats_per_row):
        self.columns = seats_per_row or 6
        # 未配置排数的旧航班沿用默认的 30 排机舱，售票仍受总库存限制。
        self.size = capacity if seat_rows else max(capacity, 30 * self.columns)
        self.rows = ceil(self.size / self.columns)
        first_end = min(3, max(0, self.rows - 2))
        business_end = min(9, max(0, self.rows - 1))
        self.zones = {
            'first': (1, first_end),
            'business': (first_end + 1, business_end),
            'economy': (business_end + 1, self.rows),
        }

    @classmethod
    def for_flight(cls, flight):
        return cls(flight.capacity, flight.seat_rows, flight.seats_per_row)

    def seats_in_row(self, row):
        return max(0, min(self.columns, self.size - (row - 1) * self.columns))

    def capacity(self, cabin):
        start, end = self.zones[cabin]
        return max(0, min(end * self.columns, self.size) - (start - 1) * self.columns)

    def contains(self, seat, cabin=None):
        match = re.fullmatch(r'([1-9][0-9]{0,8})([A-Z])', seat)
        if not match:
            return False
        row = int(match[1])
        start, end = self.zones[cabin] if cabin else (1, self.rows)
        return start <= row <= end and ord(match[2]) - ord('A') < self.seats_in_row(row)
