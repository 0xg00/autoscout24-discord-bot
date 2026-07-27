from abc import ABC, abstractmethod
from typing import List, Dict
from utils.logger import setup_logger

logger = setup_logger("BaseScraper")


class BaseScraper(ABC):
    """Base scraper class. Each subclass must implement fetch_cars() and create its own HTTP client."""

    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1"
        }

    @abstractmethod
    async def close(self):
        """Close any HTTP clients / resources."""
        pass

    @abstractmethod
    async def fetch_cars(self, filter_model) -> List[Dict]:
        """
        Must return a list of dictionaries with the format:
        {
            "id": "12345",
            "title": "Audi A4",
            "price": "20.000 €",
            "km": "50.000 km",
            "year": "2020",
            "location": "Madrid",
            "url": "https://...",
            "platform": "autoscout24",  # or "mobilede"
            "image": "https://..."
        }
        """
        pass
