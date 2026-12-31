import pytest


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    yield


@pytest.fixture(name="mock_bluetooth_adapters", scope="session")
def _no_bluetooth():
    yield
