import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
DB_PATH = os.getenv("DB_PATH", "sqlite:///cars.db")
POLLING_INTERVAL = int(os.getenv("POLLING_INTERVAL", "300")) # 5 minutes default
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
GUILD_ID = int(os.getenv("GUILD_ID", 0))
CATEGORY_CARS_ID = int(os.getenv("CATEGORY_CARS_ID", 0))
CATEGORY_MOTOS_ID = int(os.getenv("CATEGORY_MOTOS_ID", 0))
