import pytest
from unittest.mock import patch
import mongomock
from fastapi.testclient import TestClient
from backend.app.main import app

@pytest.fixture(scope="session", autouse=True)
def mock_mongo():
    """
    Autouse fixture that patches the pymongo client with mongomock.MongoClient
    to avoid connecting to real databases during tests.
    """
    mock_client = mongomock.MongoClient()
    with patch("backend.app.core.db.client", mock_client):
        yield mock_client

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
