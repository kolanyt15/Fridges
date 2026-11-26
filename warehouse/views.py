from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .models import Refrigerator, TemperatureLog, Incident
from .serializers import TelemeryInputSerializer


class TelemetryReceiver(APIView):
    """Принимает JSON-телеметрию от микроконтроллера и фиксирует нарушения."""

    def post(self, request):
        serializer = TelemeryInputSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        now = timezone.now()

        fridge = Refrigerator.objects.filter(device_token=data["token"], is_active=True).first()
        if not fridge:
            return Response({"error": "Неверный токен или камера отключена"}, status=status.HTTP_404_NOT_FOUND)


        fridge.last_seen_at = now
        fridge.save(update_fields=["last_seen_at"])

        new_temp = data["temperature"]
        new_door = data["is_door_closed"]

        last_log = fridge.logs.order_by("-recorded_at").first()

        need_new_log = (
            last_log is None
            or new_door != last_log.is_door_closed
            or abs(new_temp - last_log.temperature) >= fridge.temp_delta_threshold
        )

        if need_new_log:
            TemperatureLog.objects.create(
                refrigerator=fridge,
                temperature=new_temp,
                is_door_closed=new_door,
            )

        is_temp_bad = new_temp < fridge.min_temp or new_temp > fridge.max_temp
        is_door_bad = not new_door

        if is_temp_bad or is_door_bad:
            last_good_log = fridge.logs.filter(
                temperature__gte=fridge.min_temp,
                temperature__lte=fridge.max_temp,
                is_door_closed=True
            ).order_by("-recorded_at").first()

            bad_logs_query = fridge.logs.order_by("recorded_at")
            if last_good_log:
                bad_logs_query = bad_logs_query.filter(recorded_at__gt=last_good_log.recorded_at)

            first_bad_log = bad_logs_query.first()

            if first_bad_log:
                bad_duration = (now - first_bad_log.recorded_at).total_seconds()
                has_active_incident = fridge.incidents.filter(is_resolved=False).exists()

                if bad_duration >= fridge.alert_delay_seconds and not has_active_incident:
                    reason = "Холодильник открыт" if is_door_bad else f"Температура вне нормы: {new_temp}°C"
                    Incident.objects.create(
                        refrigerator=fridge,
                        reason=reason,
                        temperature=new_temp,
                    )

        return Response({"status": "ok"}, status=status.HTTP_200_OK)