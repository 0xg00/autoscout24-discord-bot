import httpx
from scrapers.base import BaseScraper, logger
from bs4 import BeautifulSoup
import re
import json
import urllib.parse as urlparse
from urllib.parse import urlencode


class AutoScoutScraper(BaseScraper):
    def __init__(self):
        super().__init__()
        self.client = httpx.AsyncClient(
            http2=True, headers=self.headers, timeout=15.0
        )

    async def close(self):
        await self.client.aclose()

    async def fetch_cars(self, filter_model) -> list[dict]:
        url = filter_model.raw_url
        if not url:
            brand = filter_model.brand or ""
            model = filter_model.model or ""
            if not brand:
                logger.warning(f"Filter {filter_model.id} has no URL and no brand, skipping AutoScout")
                return []
            url = f"https://www.autoscout24.es/lst/{brand}/{model}?sort=age&desc=1"
        else:
            # Force sort=age to get the newest, not relevance
            parsed = list(urlparse.urlparse(url))
            query = dict(urlparse.parse_qsl(parsed[4]))
            query['sort'] = 'age'
            if 'desc' not in query:
                query['desc'] = '1'
            parsed[4] = urlencode(query)
            url = urlparse.urlunparse(parsed)

        try:
            logger.info(f"AutoScout24 Fetching: {url}")
            response = await self.client.get(url)

            if response.status_code != 200:
                logger.error(f"AutoScout24 HTTP {response.status_code} for filter {filter_model.id}")
                return []

            soup = BeautifulSoup(response.text, 'html.parser')
            next_data = soup.find('script', id='__NEXT_DATA__')
            cars = []

            if not next_data or not next_data.string:
                logger.warning(f"AutoScout24: __NEXT_DATA__ not found for filter {filter_model.id}. "
                               "Site structure may have changed.")
                return []

            data = json.loads(next_data.string)
            listings = data.get('props', {}).get('pageProps', {}).get('listings', [])

            if not listings:
                logger.info(f"AutoScout24: 0 listings found for filter {filter_model.id}")
                return []

            for item in listings:
                if not isinstance(item, dict):
                    continue

                car_id = item.get('id')
                if not car_id:
                    continue

                url_path = item.get('url', '')
                full_url = "https://www.autoscout24.es" + url_path if url_path else url

                # make/model are nested under 'vehicle'
                vehicle = item.get('vehicle', {})
                make = vehicle.get('make', '')
                model_name = vehicle.get('model', '')
                variant = vehicle.get('modelVersionInput') or vehicle.get('variant') or ''
                title = f"{make} {model_name} {variant}".strip()
                if not title:
                    title = "AutoScout24 Vehículo"

                # Price
                price_obj = item.get('price', {})
                price = price_obj.get('priceFormatted', 'No disp.')

                # km and year from vehicleDetails array
                details = item.get('vehicleDetails', [])
                km = "No disp."
                year = "No disp."
                if isinstance(details, list):
                    for d in details:
                        label = d.get('ariaLabel', '')
                        val = d.get('data', '')
                        if 'iletraje' in label or 'ilometraj' in label or 'ileage' in label:
                            km = val
                        elif 'ño' in label or 'ear' in label or 'egistration' in label:
                            year = val

                # Images
                images = item.get('images', [])
                image_url = ""
                if images:
                    first = images[0]
                    if isinstance(first, str):
                        image_url = first
                    elif isinstance(first, dict):
                        image_url = first.get('url', '') or first.get('src', '')
                if image_url and image_url.startswith('//'):
                    image_url = "https:" + image_url

                cars.append({
                    "id": str(car_id),
                    "title": title,
                    "price": price,
                    "km": km,
                    "year": year,
                    "location": item.get('location', {}).get('city', '-') if isinstance(item.get('location'), dict) else '-',
                    "url": full_url,
                    "platform": "autoscout",
                    "image": image_url
                })

            logger.info(f"AutoScout24 extracted {len(cars)} cars for filter {filter_model.id}")
            return cars

        except json.JSONDecodeError as e:
            logger.error(f"AutoScout24 JSON parse error: {e}")
            return []
        except Exception as e:
            logger.error(f"AutoScout24 connection error: {e}", exc_info=True)
            return []
