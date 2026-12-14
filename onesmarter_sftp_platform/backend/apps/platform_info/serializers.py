from rest_framework import serializers


class AskAiSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=500, trim_whitespace=True)


class ConfigGeneratorSerializer(serializers.Serializer):
    host = serializers.CharField(max_length=160, trim_whitespace=True)
    port = serializers.IntegerField(min_value=1, max_value=65535, default=2222)
    username = serializers.CharField(max_length=80, trim_whitespace=True)
    auth_method = serializers.ChoiceField(
        choices=("interactive", "key", "password"),
        default="interactive",
    )
    target = serializers.ChoiceField(
        choices=("desktop_profile", "openssh_cli", "docker_env"),
        default="desktop_profile",
    )
