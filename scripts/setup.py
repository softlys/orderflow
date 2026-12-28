"""Generate independent local secrets, preserving any existing configuration."""
from pathlib import Path
from secrets import token_hex

root = Path(__file__).resolve().parents[1]
env = root / ".env"
if not env.exists():
    content = (root / ".env.example").read_text(encoding="utf-8")
    for key in ("POSTGRES_PASSWORD", "REDIS_PASSWORD", "METRICS_TOKEN", "DEMO_PASSWORD"):
        content = content.replace(key + "=\n", key + "=" + token_hex(32) + "\n")
    with env.open("x", encoding="utf-8") as file:
        file.write(content)
    env.chmod(0o600)
    print("Created local .env")
else:
    print("Keeping existing .env")
