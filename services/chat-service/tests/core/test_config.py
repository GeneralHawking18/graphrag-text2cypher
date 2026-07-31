from src.core.config import AppSettings


def test_default_mongodb_uri():
    settings = AppSettings(_env_file=None)
    assert settings.MONGODB_URI == "mongodb://localhost:27017"
