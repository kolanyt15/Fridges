from math import isfinite

from rest_framework import serializers


class FiniteFloatField(serializers.FloatField):
    """JSON-показания должны быть конечными числами."""

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if not isfinite(value):
            raise serializers.ValidationError("Ожидается конечное число.")
        return value


class TelemeryInputSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=64)
    temperature = FiniteFloatField()
    is_door_closed = serializers.BooleanField()
    humidity = FiniteFloatField(min_value=0, max_value=100, required=False)
