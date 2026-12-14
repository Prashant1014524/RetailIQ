import secrets
from pathlib import Path

destination = Path(__file__).resolve().parents[1] / ".env"
try:
    with destination.open("x", encoding="utf-8") as settings:
        settings.write(
            f"POSTGRES_PASSWORD={secrets.token_hex(24)}\n"
            "POSTGRES_PORT=55432\n"
            "RETAILIQ_PORT=8080\n"
            f"RETAILIQ_ADMIN_KEY={secrets.token_hex(24)}\n",
        )
    print("Created local .env settings.")
except FileExistsError:
    print("Local .env settings already exist.")
