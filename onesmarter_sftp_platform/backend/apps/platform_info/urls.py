from django.urls import path
from .views import (
    AskAiView,
    ConfigGeneratorView,
    PlatformHealthView,
    PlatformOverviewView,
    PlatformStatusSummaryView,
)

urlpatterns = [
    path("overview/", PlatformOverviewView.as_view(), name="platform-overview"),
    path("health/", PlatformHealthView.as_view(), name="platform-health"),
    path("status-summary/", PlatformStatusSummaryView.as_view(), name="platform-status-summary"),
    path("config-generator/", ConfigGeneratorView.as_view(), name="platform-config-generator"),
    path("ask-ai/", AskAiView.as_view(), name="platform-ask-ai"),
]
