from scrapers.base import BaseScraper, logger
from bs4 import BeautifulSoup
import re
import urllib.parse as urlparse
from urllib.parse import urlencode

# curl_cffi provides TLS fingerprint impersonation to bypass Cloudflare
from curl_cffi.requests import AsyncSession


class MobileDeScraper(BaseScraper):
    def __init__(self):
        super().__init__()
        # curl_cffi impersonates a real browser TLS fingerprint
        self.session = AsyncSession(
            impersonate="chrome120",
            headers=self.headers,
            timeout=15
        )

    async def close(self):
        await self.session.close()

    async def fetch_cars(self, filter_model) -> list[dict]:
        url = filter_model.raw_url_mobilede
        if not url:
            # Fallback: try raw_url if it looks like mobile.de
            fallback = getattr(filter_model, 'raw_url', None)
            if fallback and 'mobile.de' in fallback:
                url = fallback
            else:
                brand = getattr(filter_model, 'brand', None) or ""
                model_name = getattr(filter_model, 'model', None) or ""
                if not brand:
                    logger.warning(f"Filter {filter_model.id} has no Mobile.de URL and no brand, skipping")
                    return []
                url = f"https://www.mobile.de/es/vehiculo/{brand}-{model_name}?sb=doc&sd=desc"

        # Force sort by newest
        parsed = list(urlparse.urlparse(url))
        query = dict(urlparse.parse_qsl(parsed[4]))
        query['sb'] = 'doc'
        query['sd'] = 'desc'
        parsed[4] = urlencode(query)
        url = urlparse.urlunparse(parsed)

        try:
            logger.info(f"MobileDe Fetching: {url}")
            response = await self.session.get(url)

            if response.status_code != 200:
                logger.error(f"MobileDe HTTP {response.status_code} for filter {filter_model.id}")
                return []

            soup = BeautifulSoup(response.text, 'html.parser')
            items = soup.find_all('a', class_=re.compile(
                r"result-item|BaseListing_containerLink", re.I
            ))

            if not items:
                logger.warning(
                    f"MobileDe: 0 result items found for filter {filter_model.id}. "
                    "Selectors may be outdated or Cloudflare may be blocking."
                )
                return []

            cars = []
            for item in items:
                try:
                    href = item.get('href', "")
                    match_id = re.search(r'id=(\d+)', href)
                    car_id = match_id.group(1) if match_id else None
                    if not car_id:
                        continue

                    title_elem = item.find(['h2', 'h3'])
                    if title_elem:
                        raw_title = title_elem.find(string=True, recursive=False)
                        title = (raw_title.strip() if raw_title
                                 else title_elem.get_text(separator=' ', strip=True).split('\n')[0].strip())
                    else:
                        title = "Sin Título"

                    price_elem = item.find(string=re.compile(r'€|EUR'))
                    price = price_elem.strip() if price_elem else "No disponible"

                    full_url = href if href.startswith("http") else "https://www.mobile.de" + href

                    cars.append({
                        "id": str(car_id),
                        "title": title,
                        "price": price,
                        "km": "Ver en anuncio",
                        "year": "Ver en anuncio",
                        "location": "-",
                        "url": full_url,
                        "platform": "mobilede",
                        "image": ""
                    })
                except Exception as e:
                    logger.warning(f"Error parsing MobileDe item: {e}")

            logger.info(f"MobileDe extracted {len(cars)} cars for filter {filter_model.id}")
            return cars

        except Exception as e:
            logger.error(f"MobileDe connection error: {e}", exc_info=True)
            return []
