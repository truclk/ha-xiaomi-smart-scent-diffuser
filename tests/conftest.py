"""Shared fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components in tests."""


@pytest.fixture(autouse=True)
def bluetooth_mock(mock_bluetooth):
    """Home Assistant's Bluetooth stack without real adapters."""
