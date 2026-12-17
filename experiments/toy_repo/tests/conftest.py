import pytest


@pytest.fixture
def book():
    return {"sku": "A1", "price_cents": 1000, "category": "book"}


@pytest.fixture
def pen():
    return {"sku": "B2", "price_cents": 200, "category": "office"}
