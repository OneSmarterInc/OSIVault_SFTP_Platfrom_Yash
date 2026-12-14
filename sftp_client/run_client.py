#!/usr/bin/env python3
"""Standalone launcher for OneSmarter Secure SFTP Desktop Client."""

import os
import sys

root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

from sftp_client.ui.app import launch_app

if __name__ == "__main__":
    launch_app()
