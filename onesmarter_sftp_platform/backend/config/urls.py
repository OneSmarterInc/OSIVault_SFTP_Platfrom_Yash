"""Root URL routing for OneSmarter SFTP Enterprise Platform + SPA frontend fallback."""

from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse, JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve


def spa_index_view(request):
    index_path = settings.FRONTEND_DIST_DIR / "index.html"
    if index_path.exists():
        return HttpResponse(index_path.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")
    return JsonResponse(
        {
            "platform": "OneSmarter Secure SFTP Enterprise API",
            "status": "running",
            "frontend_hint": "Run 'npm run dev' in frontend/ (port 5173) or 'npm run build' to serve SPA here.",
            "api_endpoints": {
                "releases": "/api/v1/releases/",
                "download_client": "/api/v1/releases/download/windows/",
                "verify_checksum": "/api/v1/releases/verify-checksum/",
                "platform_overview": "/api/v1/platform/overview/",
                "inquiries": "/api/v1/inquiries/",
                "ask_ai": "/api/v1/platform/ask-ai/",
            },
        }
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/releases/", include("apps.releases.urls")),
    path("api/v1/inquiries/", include("apps.leads.urls")),
    path("api/v1/platform/", include("apps.platform_info.urls")),
]

if (settings.FRONTEND_DIST_DIR / "assets").exists():
    urlpatterns += [
        re_path(r"^assets/(?P<path>.*)$", serve, {"document_root": str(settings.FRONTEND_DIST_DIR / "assets")}),
    ]

urlpatterns += [
    re_path(r"^(?!api/|admin/|assets/).*$", spa_index_view),
]
