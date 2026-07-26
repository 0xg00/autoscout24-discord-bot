import discord
from typing import Optional
from discord.ext import commands
from discord import app_commands
from config import CATEGORY_CARS_ID, CATEGORY_MOTOS_ID
from database.crud import create_filter, get_user_filters, delete_filter, pause_filter, resume_filter
from database import SessionLocal
from utils.logger import setup_logger

logger = setup_logger("FiltersCog")


class FiltersCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _create_filter_channel(self, interaction, name: str, category_id: int,
                                     url_autoscout: Optional[str] = None,
                                     url_mobilede: Optional[str] = None):
        if not url_autoscout and not url_mobilede:
            await interaction.response.send_message(
                "❌ Debes proporcionar al menos una URL (autoscout o mobile.de).", ephemeral=True
            )
            return None

        guild = interaction.guild
        category = discord.utils.get(guild.categories, id=category_id)
        if not category:
            await interaction.response.send_message(
                f"❌ Categoría ({category_id}) no encontrada.", ephemeral=True
            )
            return None

        # Defer respuesta primero — las operaciones pueden tardar
        await interaction.response.defer()

        channel = None
        db = SessionLocal()
        try:
            # 1. Crear filtro en DB PRIMERO (sin channel_id todavía)
            db_filter = create_filter(
                db,
                user_id=str(interaction.user.id),
                channel_id="pending",  # temporal
                name=name,
                params={"url_autoscout": url_autoscout, "url_mobilede": url_mobilede}
            )
            filter_id = db_filter.id

            # 2. Crear canal en Discord
            channel_name = name.lower().replace(" ", "-")
            try:
                channel = await guild.create_text_channel(name=channel_name, category=category)
            except Exception as e:
                # Canal falló — rollback del filtro
                logger.error(f"Failed to create channel for filter {filter_id}: {e}")
                delete_filter(db, filter_id, str(interaction.user.id))
                await interaction.followup.send(
                    f"❌ No se pudo crear el canal: {e}", ephemeral=True
                )
                return None

            # 3. Actualizar filtro con channel_id real
            db_filter.channel_id = str(channel.id)
            db.commit()

            await interaction.followup.send(
                f"✅ Filtro '{name}' creado. Canal: {channel.mention}"
            )

            # 4. Ejecutar dispatcher instantáneamente como test
            from core.monitor import dispatcher
            from scrapers.autoscout import AutoScoutScraper
            from scrapers.mobilede import MobileDeScraper

            if url_autoscout:
                await dispatcher(
                    self.bot, filter_id, name, str(channel.id),
                    AutoScoutScraper, {},
                    raw_url=url_autoscout, raw_url_mobilede=None
                )

            if url_mobilede:
                await dispatcher(
                    self.bot, filter_id, name, str(channel.id),
                    MobileDeScraper, {},
                    raw_url=None, raw_url_mobilede=url_mobilede
                )

        except Exception as e:
            logger.error(f"Error creating filter '{name}': {e}", exc_info=True)
            try:
                await interaction.followup.send(
                    f"❌ Error al configurar filtro: {e}", ephemeral=True
                )
            except Exception:
                pass
            # Limpieza: borrar canal si fue creado
            if channel:
                try:
                    await channel.delete(reason="Error al crear filtro")
                except Exception:
                    pass
        finally:
            db.close()

    async def filter_autocomplete(self, interaction: discord.Interaction,
                                  current: str) -> list[app_commands.Choice[str]]:
        db = SessionLocal()
        try:
            filters = get_user_filters(db, str(interaction.user.id))
            choices = []
            for f in filters:
                if current.lower() in f.name.lower():
                    choices.append(
                        app_commands.Choice(
                            name=f"{f.name} (Canal: {f.channel_id})",
                            value=str(f.id)
                        )
                    )
            return choices[:25]
        finally:
            db.close()

    @app_commands.command(
        name="crear_filtro_coche",
        description="Crea un filtro de coche y su canal respectivo"
    )
    async def crear_filtro_coche(self, interaction: discord.Interaction, nombre: str,
                                 url_autoscout: Optional[str] = None,
                                 url_mobilede: Optional[str] = None):
        await self._create_filter_channel(interaction, nombre, CATEGORY_CARS_ID,
                                          url_autoscout, url_mobilede)

    @app_commands.command(
        name="crear_filtro_moto",
        description="Crea un filtro de moto y su canal respectivo"
    )
    async def crear_filtro_moto(self, interaction: discord.Interaction, nombre: str,
                                url_autoscout: Optional[str] = None,
                                url_mobilede: Optional[str] = None):
        await self._create_filter_channel(interaction, nombre, CATEGORY_MOTOS_ID,
                                          url_autoscout, url_mobilede)

    @app_commands.command(name="listfilters", description="List your active filters")
    async def listfilters(self, interaction: discord.Interaction):
        db = SessionLocal()
        try:
            filters = get_user_filters(db, str(interaction.user.id))
            if not filters:
                await interaction.response.send_message(
                    "No tienes filtros activos.", ephemeral=True
                )
                return
            msg = "**Tus Filtros:**\n"
            for f in filters:
                status = "🟢 Activo" if f.is_active else "🔴 Pausado"
                msg += f"- [{f.id}] **{f.name}** en <#{f.channel_id}> ({status})\n"
            await interaction.response.send_message(msg, ephemeral=True)
        finally:
            db.close()

    @app_commands.command(name="removefilter", description="Remove a filter")
    @app_commands.autocomplete(filter_id=filter_autocomplete)
    async def removefilter(self, interaction: discord.Interaction, filter_id: str):
        await interaction.response.defer()
        db = SessionLocal()
        try:
            filter_id_int = int(filter_id)
            channel_id = delete_filter(db, filter_id_int, str(interaction.user.id))
            if channel_id:
                channel = interaction.guild.get_channel(int(channel_id))
                if channel:
                    await channel.delete(reason=f"Filtro {filter_id_int} eliminado")
                await interaction.followup.send("✅ Filtro eliminado y canal borrado.")
            else:
                await interaction.followup.send(
                    "❌ Filtro no encontrado.", ephemeral=True
                )
        except Exception as e:
            logger.error(f"Error removing filter {filter_id}: {e}", exc_info=True)
            await interaction.followup.send(f"❌ Error: {e}", ephemeral=True)
        finally:
            db.close()

    @app_commands.command(name="pausefilter", description="Pause a filter")
    @app_commands.autocomplete(filter_id=filter_autocomplete)
    async def pausefilter(self, interaction: discord.Interaction, filter_id: str):
        db = SessionLocal()
        try:
            success = pause_filter(db, int(filter_id), str(interaction.user.id))
            if success:
                await interaction.response.send_message("⏸ Filtro pausado.")
            else:
                await interaction.response.send_message(
                    "❌ Error al pausar.", ephemeral=True
                )
        except Exception as e:
            logger.error(f"Error pausing filter {filter_id}: {e}", exc_info=True)
            await interaction.response.send_message(
                f"❌ Error: {e}", ephemeral=True
            )
        finally:
            db.close()

    @app_commands.command(name="resumefilter", description="Resume a filter")
    @app_commands.autocomplete(filter_id=filter_autocomplete)
    async def resumefilter(self, interaction: discord.Interaction, filter_id: str):
        db = SessionLocal()
        try:
            success = resume_filter(db, int(filter_id), str(interaction.user.id))
            if success:
                await interaction.response.send_message("▶ Filtro reanudado.")
            else:
                await interaction.response.send_message(
                    "❌ Error al reanudar.", ephemeral=True
                )
        except Exception as e:
            logger.error(f"Error resuming filter {filter_id}: {e}", exc_info=True)
            await interaction.response.send_message(
                f"❌ Error: {e}", ephemeral=True
            )
        finally:
            db.close()
