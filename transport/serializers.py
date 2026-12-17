from rest_framework import serializers
from warehouse.serializers import FiniteFloatField


class GPSInputSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=64)
    latitude = FiniteFloatField(min_value=-90, max_value=90)
    longitude = FiniteFloatField(min_value=-180, max_value=180)
