from django_filters import rest_framework as filters
from .models import Flight

class FlightFilter(filters.FilterSet):
    departure_date = filters.DateFilter(field_name='departure_time', lookup_expr='date')
    flight_number = filters.CharFilter(lookup_expr='iexact')
    flight_digits = filters.CharFilter(field_name='flight_number', lookup_expr='iendswith')
    subscribed = filters.BooleanFilter(method='filter_subscribed')
    departure_time = filters.DateTimeFromToRangeFilter(field_name='departure_time')
    arrival_time = filters.DateTimeFromToRangeFilter(field_name='arrival_time')
    price = filters.RangeFilter(field_name='price')
    discount = filters.RangeFilter(field_name='discount')
    capacity = filters.RangeFilter(field_name='capacity')
    available_seats = filters.RangeFilter(field_name='available_seats')

    def filter_subscribed(self, queryset, name, value):
        if not self.request.user.is_authenticated:
            return queryset.none() if value else queryset
        if value:
            return queryset.filter(subscriptions__user=self.request.user)
        return queryset.exclude(subscriptions__user=self.request.user)

    class Meta:
        model = Flight
        fields = ['flight_number', 'departure_city', 'arrival_city', 'status', 'departure_time', 'arrival_time'] 