from django.urls import path
from .views import InquiryEndpointView

urlpatterns = [
    path("", InquiryEndpointView.as_view(), name="enterprise-inquiries"),
]
