"""
Pytest configuration for Dota 2 Helper tests.
Sets up headless Qt platform offscreen so GUI tests can run in any environment.
"""

import os
import sys
import pytest
from PyQt5.QtWidgets import QApplication

os.environ["QT_QPA_PLATFORM"] = "offscreen"


@pytest.fixture(scope="session")
def qapp():
    """Session-wide QApplication instance in offscreen mode."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(["--platform", "offscreen"])
    return app
