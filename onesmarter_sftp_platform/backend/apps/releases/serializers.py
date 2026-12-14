from rest_framework import serializers
from .services import ALLOWED_PLATFORMS


class ChecksumVerifySerializer(serializers.Serializer):
    platform = serializers.ChoiceField(choices=ALLOWED_PLATFORMS)
    sha256 = serializers.CharField(max_length=128)
