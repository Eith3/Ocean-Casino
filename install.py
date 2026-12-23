"""Stage a fresh installation. Does not start services or overwrite a live instance."""
import argparse, json, os, shutil, sqlite3
from pathlib import Path

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--prefix", type=Path, default=Path("/opt"))
parser.add_argument("--config", type=Path, default=root / ".env")
args = parser.parse_args()
os.umask(0o077)
app, bot = (args.prefix / name for name in ("casino-app", "casino-bot"))
if app.exists() or bot.exists():
    raise SystemExit("Install only into an empty destination")
cfg = json.loads((root / "opt/casino-app/authbot.json.example").read_text())
if args.config.exists():
    for line in args.config.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        key = key.strip().lower()
        if key == "bot_token":
            key = "token"
        if key not in cfg:
            raise SystemExit("Unknown configuration option")
        cfg[key] = int(value) if key in ("admin_id", "stock_owner_id") else value.strip()
for dest in (app, bot):
    shutil.copytree(root / "opt" / dest.name, dest, ignore=shutil.ignore_patterns(
        "__pycache__", "*.db*", "*.bak*", "*.env", "authbot.json", "keeper.json", "business.json"))
(app / "authbot.json").write_text(json.dumps(cfg, indent=2))
shutil.copyfile(bot / "keeper.json.example", bot / "keeper.json")
db = sqlite3.connect(bot / "casino.db")
try:
    db.executescript((root / "schema.sql").read_text())
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("SELECT COUNT(*) FROM players").fetchone()[0]:
        raise RuntimeError("Invalid database template")
finally:
    db.close()
print("Files ready. Review authbot.json and keeper.json before enabling services.")
