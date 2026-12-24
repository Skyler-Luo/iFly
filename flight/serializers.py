from rest_framework import serializers
from .models import Flight
from .pricing import CABIN_MULTIPLIERS, cabin_fare


class FlightSerializer(serializers.ModelSerializer):
    cabin_fares = serializers.SerializerMethodField()

    def get_cabin_fares(self, obj):
        return {cabin: cabin_fare(obj, cabin) for cabin in CABIN_MULTIPLIERS}

    class Meta:
        model = Flight
        fields = '__all__'
