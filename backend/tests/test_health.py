from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app


def test_health_ok():
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_prod_blocks_synthetic_data():
    s = Settings(env="prod", allow_synthetic_data=True, s3_secret_key="x")
    assert "ALLOW_SYNTHETIC_DATA must be false in prod" in s.validate_for_prod()
    good = Settings(env="prod", allow_synthetic_data=False, s3_secret_key="x", notify_channel_push="fcm",
                    jwt_secret="j" * 40, phone_pepper="p" * 40, phone_enc_key="k" * 40,
                    cors_origins="https://admin.agrimind.in")
    assert good.validate_for_prod() == []
    assert any("CORS" in p for p in Settings(env="prod", cors_origins="http://localhost:3001").validate_for_prod())


def test_example_env_file_loads(tmp_path):
    """Copying .env.example as-is must give working settings (a blank number once broke startup)."""
    from tests.conftest import ROOT
    s = Settings(_env_file=str(ROOT / ".env.example"))
    assert s.export_fx_usd_inr == 0.0
    assert Settings(_env_file=None, export_fx_usd_inr="").export_fx_usd_inr == 0.0
