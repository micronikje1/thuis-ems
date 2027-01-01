import custom_components  # noqa: F401  eerst deze map laden, niet de voorbeeldmap van het testpakket
import pytest


@pytest.fixture(autouse=True)
def eigen_integratie(enable_custom_integrations):
    """Laat Home Assistant custom_components uit deze map laden."""
