#!/usr/bin/env python
"""Django management utility for OneSmarter SFTP Enterprise Website & API."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
        from django.core.management.commands.runserver import Command as runserver
        runserver.default_port = "8002"
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Install dependencies from backend/requirements.txt."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
