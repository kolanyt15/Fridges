from rest_framework import serializers


class GPSInputSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=64)

    latitude = serializers.FloatField(
        min_value=-90,
        max_value=90
    )

    longitude = serializers.FloatField(
        min_value=-180,
        max_value=180
    )