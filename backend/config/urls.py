from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from django.db import connection, DatabaseError

from fleet import dashboard_api

admin.site.site_header = "Administración"
admin.site.site_title = "ROMEX"
admin.site.index_title = "Panel de administración"
# The backend has no public site, so hide the "View site" link
admin.site.site_url = None


import logging

logger = logging.getLogger(__name__)

def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()

        return JsonResponse({
            "status": "ok",
            "database": "connected"
        })

    except Exception:
        logger.exception("Error al conectar con la base de datos")

        return JsonResponse({
            "status": "error",
            "database": "disconnected",
            "message": "Database connection failed. Check Render logs."
        }, status=503)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/auth/", include("accounts.urls")),
    path("api/ubicaciones/", include("locations.urls")),
    path("api/trabajadores/", include("accounts.workers_urls")),
    path("api/unidades/", include("fleet.units_urls")),
    path("api/reportes-fallas/", include("fleet.reports_urls")),
    path("api/diagnosticos/", include("fleet.diagnoses_urls")),
    path("api/mantenimientos/", include("fleet.maintenances_urls")),
    path("api/checklists/", include("fleet.checklists_urls")),
    path("api/kardex/", include("fleet.kardex_urls")),
    path("api/refacciones/", include("fleet.spare_parts_urls")),
    path("api/preventivo/", include("fleet.preventive_urls")),
    path("api/bitacora/", include("audit.urls")),
    path("api/dashboard/", dashboard_api.dashboard),
    path("api/notificaciones/", include("notifications.urls")),
]
