"""航班报价、出票和改签共用的人民币计价规则。"""
from decimal import Decimal, ROUND_HALF_UP

CABIN_MULTIPLIERS = {
    'economy': Decimal('1'),
    'business': Decimal('2.5'),
    'first': Decimal('4'),
}
AIRPORT_FEE = Decimal('50')
FUEL_FEE = Decimal('30')


def cabin_fare(flight, cabin_class):
    price = Decimal(str(flight.price)) * CABIN_MULTIPLIERS[cabin_class] * Decimal(str(flight.discount))
    return price.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def refund_fee(ticket_price, rate):
    return (Decimal(str(ticket_price)) * Decimal(str(rate))).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP
    )
