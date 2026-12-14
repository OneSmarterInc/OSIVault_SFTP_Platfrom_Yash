from django.urls import path
from .views import ReleaseCatalogView, ReleaseChecksumVerifyView, ReleaseDownloadView

urlpatterns = [
    path("", ReleaseCatalogView.as_view(), name="release-catalog"),
    path("verify-checksum/", ReleaseChecksumVerifyView.as_view(), name="release-verify-checksum"),
    path("download/<str:platform_key>/", ReleaseDownloadView.as_view(), name="release-download"),
]
