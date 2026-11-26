from django.contrib import admin
from .models import Refrigerator,TemperatureLog,Incident,Medication

admin.site.register(Refrigerator)
admin.site.register(TemperatureLog)
admin.site.register(Incident)
admin.site.register(Medication)
