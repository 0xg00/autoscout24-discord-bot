import discord
import asyncio
from database import SessionLocal
from database.crud import get_active_filters, is_car_seen, mark_car_seen
from database.models import CarSeen
from utils.logger import setup_logger

logger = setup_logger("MonitorLoop")


async def dispatcher(bot, db_filter_id: int, db_filter_name: str,
                     db_filter_channel_id: str, scraper_cls, scraper_kwargs: dict,
                     raw_url: str | None, raw_url_mobilede: str | None):
    """
    Cada dispatcher crea su propia sesión de DB y su propia instancia de scraper.
    Recibe datos primitivos del filtro (no el ORM object) para evitar detached state.
    """
    db = SessionLocal()
    scraper = scraper_cls(**scraper_kwargs)
    try:
        # Build a lightweight filter-like object for the scraper
        filter_snapshot = _FilterSnapshot(
            id=db_filter_id,
            name=db_filter_name,
            channel_id=db_filter_channel_id,
            raw_url=raw_url,
            raw_url_mobilede=raw_url_mobilede,
        )

        logger.info(f"Checking filter {db_filter_id}: {db_filter_name}")
        cars = await scraper.fetch_cars(filter_snapshot)
        if not cars:
            return

        # Comprobar si es la primera vez que corre este filtro PARA ESTA PLATAFORMA
        platform_of_these_cars = cars[0]['platform']
        is_first_run = db.query(CarSeen).filter(
            CarSeen.filter_id == db_filter_id,
            CarSeen.platform == platform_of_these_cars
        ).count() == 0

        new_cars_to_notify = []
        for car in cars:
            seen = is_car_seen(db, car['platform'], car['id'], db_filter_id)
            if not seen:
                if is_first_run:
                    # En primer run, solo notificamos el primero pero NO marcamos
                    # los demás como vistos — así no se pierden anuncios
                    if len(new_cars_to_notify) == 0:
                        mark_car_seen(db, car['platform'], car['id'], db_filter_id)
                        new_cars_to_notify.append(car)
                    # Los demás se dejan sin marcar: se notificarán en el próximo ciclo
                else:
                    mark_car_seen(db, car['platform'], car['id'], db_filter_id)
                    new_cars_to_notify.append(car)

        # Enviar notificaciones a Discord
        for idx, car in enumerate(new_cars_to_notify):
            logger.info(f"New car found: {car['title']} for filter {db_filter_id}")
            channel = bot.get_channel(int(db_filter_channel_id))
            if not channel:
                try:
                    channel = await bot.fetch_channel(int(db_filter_channel_id))
                except Exception as e:
                    logger.error(f"Cannot fetch channel {db_filter_channel_id}: {e}")
                    break  # No tiene sentido seguir si no encontramos el canal

            if not channel:
                logger.error(f"Channel {db_filter_channel_id} not found, skipping notifications")
                break

            embed = discord.Embed(
                title="🚗 " + car['title'],
                url=car['url'],
                color=0x00ff00 if car['platform'] == "autoscout" else 0xff9900
            )
            embed.add_field(name="💰 Precio", value=car['price'], inline=True)
            embed.add_field(name="🏎 Km", value=car['km'], inline=True)
            embed.add_field(name="📅 Año", value=car['year'], inline=True)

            if is_first_run:
                embed.set_footer(text="🟢 Modo Test | Vehículo de muestra configurado correctamente")
                await channel.send("¡Filtro activo! Aquí tienes el vehículo más reciente de tu búsqueda:", embed=embed)
            else:
                embed.set_footer(text=f"Fuente: {car['platform'].capitalize()} | Filtro: {db_filter_name}")
                if car.get('image'):
                    embed.set_image(url=car['image'])
                await channel.send("¡Nuevo vehículo detectado!", embed=embed)

    except Exception as e:
        logger.error(f"Error procesando el filtro {db_filter_id}: {e}", exc_info=True)
    finally:
        await scraper.close()
        db.close()


async def monitor_loop(bot):
    db = SessionLocal()
    try:
        filters = get_active_filters(db)
        if not filters:
            return

        logger.info(f"Starting polling cycle for {len(filters)} filters...")

        # Import scraper classes (not instances — each dispatcher creates its own)
        from scrapers.autoscout import AutoScoutScraper
        from scrapers.mobilede import MobileDeScraper

        tasks = []
        for f in filters:
            as_url = f.raw_url
            md_url = f.raw_url_mobilede

            # Snapshot de datos primitivos para evitar detached ORM objects
            f_id = f.id
            f_name = f.name
            f_channel = f.channel_id

            if as_url:
                tasks.append(dispatcher(
                    bot, f_id, f_name, f_channel,
                    AutoScoutScraper, {},
                    raw_url=as_url, raw_url_mobilede=None
                ))
            if md_url:
                tasks.append(dispatcher(
                    bot, f_id, f_name, f_channel,
                    MobileDeScraper, {},
                    raw_url=None, raw_url_mobilede=md_url
                ))

            # Filtros legacy sin ninguna URL → skip con warning
            if not as_url and not md_url:
                logger.warning(
                    f"Filter {f_id} ({f_name}) has no URLs configured, skipping."
                )

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        logger.info("Polling cycle ended.")
    except Exception as e:
        logger.error(f"Error in monitor_loop: {e}", exc_info=True)
    finally:
        db.close()


class _FilterSnapshot:
    """Lightweight snapshot of a Filter ORM object with only the fields scrapers need."""
    def __init__(self, id, name, channel_id, raw_url, raw_url_mobilede,
                 brand=None, model=None):
        self.id = id
        self.name = name
        self.channel_id = channel_id
        self.raw_url = raw_url
        self.raw_url_mobilede = raw_url_mobilede
        self.brand = brand
        self.model = model
