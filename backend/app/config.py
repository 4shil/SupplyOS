from pathlib import Path
from pydantic_settings import BaseSettings


BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
MODELS_DIR = BACKEND_DIR / "models"


class Settings(BaseSettings):
    app_name: str = "SupplyOS API"
    app_version: str = "3.0.0"
    database_url: str = f"sqlite:///{(DATA_DIR / 'supplyos.db').as_posix()}"
    models_dir: Path = MODELS_DIR
    copilot_config_path: Path = DATA_DIR / "copilot_config.json"
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ]
    min_training_days: int = 30
    forecast_horizon_days: int = 30
    max_budget_amount: float = 100_000_000.0
    auth_required: bool = False
    admin_passcode: str = ""
    secret_key: str = ""

    model_config = {"env_prefix": "SUPPLYOS_", "env_file": ".env", "extra": "ignore"}


settings = Settings()
DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
