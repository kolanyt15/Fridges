from rest_framework import serializers

class TelemeryInputSerializer(serializers.Serializer):

    token = serializers.CharField(max_length=64)
    temperature = serializers.FloatField()
    is_door_closed = serializers.BooleanField()

