import os
import discord
from discord.ext import commands
from discord.ext import tasks

from config import DISCORD_TOKEN
from database import init_db
from bot.cogs.filters_cog import FiltersCog
from core.monitor import monitor_loop

class MonitorBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="/", intents=intents)

    async def setup_hook(self):
        init_db()
        await self.add_cog(FiltersCog(self))
        # Sincronizamos los slash commands para este guild especifico o global
        guild = discord.Object(id=int(os.getenv("GUILD_ID", 0)))
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        # Start background polling task
        self.polling_task.start()

    async def on_ready(self):
        print(f"Bot connected as {self.user}")

    @tasks.loop(seconds=int(os.getenv("POLLING_INTERVAL", 300)))
    async def polling_task(self):
        await monitor_loop(self)

    @polling_task.before_loop
    async def before_polling(self):
        await self.wait_until_ready()

if __name__ == "__main__":
    if DISCORD_TOKEN == "tu_token_aqui":
        print("Please configure DISCORD_TOKEN in .env")
    else:
        bot = MonitorBot()
        bot.run(DISCORD_TOKEN)
