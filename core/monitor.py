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
    Each dispatcher creates its own DB session and its own scraper instance.
    Receives primitive filter data (not the ORM object) to avoid detached state.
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

        # Check whether this is the first run of this filter FOR THIS PLATFORM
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
                    # On the first run we only notify the first one and DO NOT mark
                    # the rest as seen — that way no listings get lost
                    if len(new_cars_to_notify) == 0:
                        mark_car_seen(db, car['platform'], car['id'], db_filter_id)
                        new_cars_to_notify.append(car)
                    # The rest stay unmarked: they'll be notified on the next cycle
                else:
                    mark_car_seen(db, car['platform'], car['id'], db_filter_id)
                    new_cars_to_notify.append(car)

        # Send notifications to Discord
        for idx, car in enumerate(new_cars_to_notify):
            logger.info(f"New car found: {car['title']} for filter {db_filter_id}")
            channel = bot.get_channel(int(db_filter_channel_id))
            if not channel:
                try:
                    channel = await bot.fetch_channel(int(db_filter_channel_id))
                except Exception as e:
                    logger.error(f"Cannot fetch channel {db_filter_channel_id}: {e}")
                    break  # No point in continuing if the channel can't be found

            if not channel:
                logger.error(f"Channel {db_filter_channel_id} not found, skipping notifications")
                break

            embed = discord.Embed(
                title="🚗 " + car['title'],
                url=car['url'],
                color=0x00ff00 if car['platform'] == "autoscout" else 0xff9900
            )
            embed.add_field(name="💰 Price", value=car['price'], inline=True)
            embed.add_field(name="🏎 Km", value=car['km'], inline=True)
            embed.add_field(name="📅 Year", value=car['year'], inline=True)

            if is_first_run:
                embed.set_footer(text="🟢 Test mode | Sample vehicle — filter set up correctly")
                await channel.send("Filter is live! Here's the most recent vehicle for your search:", embed=embed)
            else:
                embed.set_footer(text=f"Source: {car['platform'].capitalize()} | Filter: {db_filter_name}")
                if car.get('image'):
                    embed.set_image(url=car['image'])
                await channel.send("New vehicle detected!", embed=embed)

    except Exception as e:
        logger.error(f"Error processing filter {db_filter_id}: {e}", exc_info=True)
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

            # Snapshot primitive data to avoid detached ORM objects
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

            # Legacy filters without any URL → skip with a warning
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
