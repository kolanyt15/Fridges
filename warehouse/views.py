
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from .models import Refrigerator, TemperatureLog, Incident
from .serializers import TelemeryInputSerializer

OFFLINE_TIMEOUT_SECONDS = 90

class TelemetryReceiver(APIView):
    """Принимает телеметрию и регистрирует нарушения."""

    @transaction.atomic
    def post(self, request):

        # 1. Валидация входящих данных
        serializer = TelemeryInputSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        data = serializer.validated_data

        # 2. Поиск активного холодильника
        fridge = Refrigerator.objects.select_for_update().filter(
            device_token=data["token"],
            is_active=True
        ).first()

        if fridge is None:
            return Response(
                {"error": "Неверный токен или камера отключена"},
                status=status.HTTP_404_NOT_FOUND
            )

        now = timezone.now()

        new_temp = data["temperature"]
        new_door = data["is_door_closed"]
        new_humidity = data.get("humidity")

        # 3. Обновление актуального состояния
        fridge.last_seen_at = now
        fridge.current_temperature = new_temp
        fridge.current_humidity = new_humidity
        fridge.is_door_closed = new_door

        # 4. Определение текущего нарушения
        is_temp_bad = (
            new_temp < fridge.min_temp
            or new_temp > fridge.max_temp
        )

        is_door_bad = not new_door
        is_bad = is_temp_bad or is_door_bad

        # 5. Получение последней записи истории
        last_log = fridge.logs.order_by(
            "-recorded_at", "-id"
        ).first()

        was_temp_bad = False
        temperature_changed = False

        if last_log is not None:

            was_temp_bad = (
                last_log.temperature < fridge.min_temp
                or last_log.temperature > fridge.max_temp
            )

            temp_delta = abs(
                Decimal(str(new_temp))
                - Decimal(str(last_log.temperature))
            )

            temperature_changed = (
                temp_delta
                >= Decimal(str(fridge.temp_delta_threshold))
            )

        # 6. Фильтрация исторических показаний
        need_new_log = (
            last_log is None
            or new_door != last_log.is_door_closed
            or temperature_changed
            or is_temp_bad != was_temp_bad
        )

        if need_new_log:
            TemperatureLog.objects.create(
                refrigerator=fridge,
                temperature=new_temp,
                is_door_closed=new_door
            )

        # 7. Обработка нарушений
        if is_bad:

            if fridge.bad_since is None:
                fridge.bad_since = now

            bad_duration = (
                now - fridge.bad_since
            ).total_seconds()

            has_active_incident = fridge.incidents.filter(
                recovered_at__isnull=True
            ).exists()

            if (
                bad_duration >= fridge.alert_delay_seconds
                and not has_active_incident
            ):
                reasons = []

                if is_temp_bad:
                    reasons.append(
                        f"Температура вне нормы: {new_temp}°C"
                    )

                if is_door_bad:
                    reasons.append("Дверца открыта")

                Incident.objects.create(
                    refrigerator=fridge,
                    reason="; ".join(reasons),
                    temperature=new_temp
                )

        # 8. Возвращение в нормальное состояние
        else:

            fridge.bad_since = None

            fridge.incidents.filter(
                recovered_at__isnull=True
            ).update(
                recovered_at=now
            )

        # 9. Сохранение актуального состояния
        fridge.save(update_fields=[
            "last_seen_at",
            "current_temperature",
            "current_humidity",
            "is_door_closed",
            "bad_since",
        ])

        return Response(
            {"status": "ok"},
            status=status.HTTP_200_OK
        )

class RefrigeratorList(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        now = timezone.now()

        active_incidents = Incident.objects.filter(
            refrigerator_id=OuterRef("pk"),
            recovered_at__isnull=True
        )

        refrigerators = Refrigerator.objects.annotate(
            has_active_incident=Exists(active_incidents)
        ).order_by("id")

        result = []

        for fridge in refrigerators:

            # Определяем состояние холодильника
            if not fridge.is_active:
                fridge_status = "disabled"

            elif (
                fridge.last_seen_at is None
                or (now - fridge.last_seen_at).total_seconds()
                >= OFFLINE_TIMEOUT_SECONDS
            ):
                fridge_status = "offline"

            elif fridge.has_active_incident:
                fridge_status = "alarm"

            elif fridge.bad_since is not None:
                fridge_status = "warning"

            else:
                fridge_status = "normal"

            result.append({
                "id": fridge.id,
                "name": fridge.name,
                "temperature": fridge.current_temperature,
                "humidity": fridge.current_humidity,
                "is_door_closed": fridge.is_door_closed,
                "min_temp": fridge.min_temp,
                "max_temp": fridge.max_temp,
                "last_seen_at": fridge.last_seen_at,
                "bad_since": fridge.bad_since,
                "status": fridge_status,
            })

        return Response(result)

class RefrigeratorHistory(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        fridge = get_object_or_404(Refrigerator, pk=pk)

        logs = fridge.logs.order_by(
            "-recorded_at", "-id"
        )[:200]

        result = [
            {
                "temperature": log.temperature,
                "is_door_closed": log.is_door_closed,
                "recorded_at": log.recorded_at,
            }
            for log in reversed(list(logs))
        ]

        return Response(result)

class IncidentList(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        incidents = Incident.objects.select_related(
            "refrigerator"
        ).order_by("-created_at", "-id")[:200]

        result = []

        for incident in incidents:

            if incident.is_resolved:
                incident_status = "resolved"

            elif incident.recovered_at is not None:
                incident_status = "recovered"

            else:
                incident_status = "active"

            result.append({
                "id": incident.id,
                "refrigerator_id": incident.refrigerator_id,
                "refrigerator_name": incident.refrigerator.name,
                "reason": incident.reason,
                "temperature": incident.temperature,
                "created_at": incident.created_at,
                "recovered_at": incident.recovered_at,
                "is_resolved": incident.is_resolved,
                "status": incident_status,
            })

        return Response(result)

@login_required(login_url="/admin/login/")
def dashboard(request):
    return render(request, "warehouse/dashboard.html")