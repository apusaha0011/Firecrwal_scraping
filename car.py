import os
import requests
import json
import re
from bs4 import BeautifulSoup
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class BMWCarScraper:
    def __init__(self):
        self.firecrawl_api_key = os.getenv('FIRECRAWL_API_KEY')
        if not self.firecrawl_api_key:
            raise ValueError("FIRECRAWL_API_KEY not found in environment variables")
        
        self.api_url = "https://api.firecrawl.dev/v1/scrape"
        self.headers = {
            'Authorization': f'Bearer {self.firecrawl_api_key}',
            'Content-Type': 'application/json'
        }
    
    def scrape_bmw_cars(self, url):
        """
        Scrape BMW car listings from the given URL
        """
        payload = {
            "url": url,
            "formats": ["markdown", "html"],
            "onlyMainContent": False,  # Get all content including dynamic parts
            "waitFor": 5000,  # Wait longer for dynamic content to load
            "timeout": 60000  # 60 second timeout
        }
        
        try:
            print(f"Fetching data from: {url}")
            response = requests.post(
                self.api_url,
                headers=self.headers,
                json=payload,
                timeout=60
            )
            
            response.raise_for_status()
            data = response.json()
            
            return data
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching data: {e}")
            return None
    
    def extract_car_info(self, scraped_data):
        """
        Extract car information from scraped data
        """
        if not scraped_data or not scraped_data.get('success'):
            print("Failed to scrape data")
            return None
        data = scraped_data.get('data', {})
        url = data.get('url')
        title = data.get('title')
        markdown = data.get('markdown')
        html = data.get('html')
        metadata = data.get('metadata', {})
        listings = []
        
        # First, try parsing markdown for BMW model listings
        if markdown:
            # Pattern: [BMW MODEL](url) followed by pricing info
            lines = markdown.split('\n')
            i = 0
            while i < len(lines):
                line = lines[i]
                # Look for BMW model links with full URL
                bmw_match = re.search(r'\[BMW\s+([^\]]+)\]\((https://www\.bmw\.de/de-de/sl/neuwagensuche/details/[^\)]+)\)', line)
                if bmw_match:
                    model_name = f"BMW {bmw_match.group(1).strip()}"
                    url = bmw_match.group(2)
                    
                    # Collect all lines until next car listing (up to 60 lines)
                    section_lines = []
                    for j in range(i+1, min(i+60, len(lines))):
                        if re.search(r'\[BMW\s+[^\]]+\]\(https://www\.bmw\.de/de-de/sl/neuwagensuche/details/', lines[j]):
                            break
                        section_lines.append(lines[j])
                    
                    section_text = '\n'.join(section_lines)
                    
                    # Extract monthly rate
                    monthly_rate = None
                    rate_match = re.search(r'\*\*(\d+[,\.\d]*\s*€/Monat)\s*¹?\*\*', section_text)
                    if rate_match:
                        monthly_rate = rate_match.group(1)
                    
                    # Extract offer price with more flexible pattern
                    offer_price = None
                    # Pattern 1: Look for standalone price in bold after "Angebotspreis"
                    offer_match = re.search(r'Angebotspreis[^\*]*\*\*(\d+[\.,\d]+\s*€)\*\*', section_text, re.DOTALL)
                    if offer_match:
                        offer_price = offer_match.group(1)
                    
                    # Extract fuel type, transmission, power
                    fuel_type = None
                    transmission = None
                    power = None
                    
                    if re.search(r'\b(Benzin|Diesel|Elektro|Hybrid)\b', section_text):
                        fuel_match = re.search(r'\b(Benzin|Diesel|Elektro|Hybrid)\b', section_text)
                        fuel_type = fuel_match.group(1) if fuel_match else None
                    
                    if re.search(r'\b(Automatik|Manuell)\b', section_text):
                        trans_match = re.search(r'\b(Automatik|Manuell)\b', section_text)
                        transmission = trans_match.group(1) if trans_match else None
                    
                    power_match = re.search(r'(\d+\s*kW\s*\(\d+\s*PS\))', section_text)
                    if power_match:
                        power = power_match.group(1)
                    
                    if model_name:
                        listings.append({
                            'title': model_name,
                            'price': offer_price if offer_price else monthly_rate,  # Prioritize offer_price
                            'monthly_rate': monthly_rate,
                            'offer_price': offer_price,
                            'Url': url,
                            'car_specification': {
                                'fuel_type': fuel_type,
                                'transmission': transmission,
                                'power': power
                            }
                        })
                i += 1

        # Fallback: Parse HTML if markdown didn't yield good results
        if html and len(listings) < 5:
            soup = BeautifulSoup(html, 'html.parser')

            # Candidate card selectors (heuristic for BMW listings pages)
            card_selectors = [
                lambda s: s.find_all(class_=re.compile(r'(result|card|product|vehicle|offer|teaser|listing)', re.I)),
                lambda s: s.find_all('article'),
                lambda s: s.find_all(class_=re.compile(r'model-card|model-listing', re.I))
            ]

            seen = set()

            # Helper: extract key/value attributes from a card
            def extract_attributes(card):
                attrs = {}
                # common patterns: list items, dl dt/dd, tables
                for li in card.find_all('li'):
                    txt = li.get_text(' ', strip=True)
                    if ':' in txt:
                        k, v = map(str.strip, txt.split(':', 1))
                        attrs[k] = v
                for dl in card.find_all('dl'):
                    dts = dl.find_all('dt')
                    dds = dl.find_all('dd')
                    for k, v in zip(dts, dds):
                        attrs[k.get_text(strip=True)] = v.get_text(' ', strip=True)
                # fallback: rows in tables
                for tr in card.find_all('tr'):
                    tds = tr.find_all('td')
                    if len(tds) >= 2:
                        k = tds[0].get_text(' ', strip=True)
                        v = tds[1].get_text(' ', strip=True)
                        attrs[k] = v
                return attrs

            # Price/date regexes
            price_regex = re.compile(r'\d+[\.\d\s]*,\d{2}\s*€|\d+[\.\d\s]*€', re.I)
            date_regexes = [
                re.compile(r'\b\d{1,2}\.\d{1,2}\.\d{4}\b'),
                re.compile(r'\b\d{4}-\d{2}-\d{2}\b'),
            ]

            def find_price_near_keyword(text, keywords):
                # find price matches and check nearby words for any keyword
                for m in price_regex.finditer(text):
                    start, end = m.start(), m.end()
                    window = text[max(0, start-60):min(len(text), end+60)].lower()
                    for kw in keywords:
                        if kw in window:
                            return m.group(0)
                return None

            # Iterate candidate cards
            for get_cards in card_selectors:
                try:
                    cards = get_cards(soup)
                except Exception:
                    cards = []
                for card in cards:
                    try:
                        # compact text for dedup
                        card_text = card.get_text(' ', strip=True)
                        if not card_text or len(card_text) < 20:
                            continue

                        # avoid duplicates
                        key_hash = hash(card_text[:300])
                        if key_hash in seen:
                            continue
                        seen.add(key_hash)

                        # title heuristics
                        title = None
                        for tag in ['h1', 'h2', 'h3', 'h4', 'h5', 'strong']:
                            el = card.find(tag)
                            if el and el.get_text(strip=True):
                                title = el.get_text(strip=True)
                                break
                        if not title:
                            # class-based
                            name_tag = card.find(class_=re.compile(r'(model-name|headline|name|title)', re.I))
                            if name_tag:
                                title = name_tag.get_text(strip=True)

                        # price heuristics
                        price = None
                        # look for direct class price
                        price_el = card.find(class_=re.compile(r'(price|euro|offer-price|angebot|monthly-rate|amount)', re.I))
                        if price_el:
                            price = price_el.get_text(' ', strip=True)
                        if not price:
                            m = price_regex.search(card_text)
                            if m:
                                price = m.group(0)

                        # detect monthly rate and offer price separately
                        monthly_rate = None
                        offer_price = None
                        # keywords in German/English
                        monthly_rate = find_price_near_keyword(card_text, ['monat', 'monatl', 'per month', '/month', 'monatliche'])
                        offer_price = find_price_near_keyword(card_text, ['angebot', 'angebotspreis', 'offer price', 'inklusive', 'inkl.'])
                        # fallback: if offer_price not found but price looks like a full price (>= 1000 €), prefer it
                        if not offer_price and price:
                            # remove non-digits
                            numeric = re.sub(r'[^\d]', '', price)
                            try:
                                if len(numeric) >= 4:
                                    offer_price = price
                            except Exception:
                                pass

                        # release/posted date
                        release_date = None
                        for rx in date_regexes:
                            m = rx.search(card_text)
                            if m:
                                release_date = m.group(0)
                                break
                        # also try metadata keys
                        attrs = extract_attributes(card)
                        # merge common German keys
                        for k in list(attrs.keys()):
                            kl = k.lower()
                            if 'datum' in kl or 'release' in kl or 'veröff' in kl:
                                release_date = release_date or attrs.get(k)

                        # gather additional info: mileage, color, fuel, link
                        info = {}
                        # common fields
                        for field in ['Kilometer', 'km', 'Farbe', 'Leistung', 'Hubraum', 'Kraftstoff', 'Baujahr']:
                            for k, v in attrs.items():
                                if field.lower() in k.lower() or field.lower() in v.lower():
                                    info[k] = v

                        # link
                        link = None
                        a = card.find('a', href=True)
                        if a:
                            link = a['href']
                            # make absolute if needed
                            if link.startswith('/'):
                                link = 'https://www.bmw.de' + link

                        listing = {
                            'title': title,
                            'price': price,
                            'monthly_rate': monthly_rate,
                            'offer_price': offer_price,
                            'release_date': release_date,
                            'attributes': attrs,
                            'car_specification': attrs,  # structured specification
                            'info': info,
                            'Url': link,
                            'context': card_text[:800]
                        }

                        listings.append(listing)
                        if len(listings) >= 200:
                            break
                    except Exception:
                        continue
                if len(listings) >= 200:
                    break

        result = {
            'url': url,
            'page_title': title,
            'markdown_content': markdown,
            'html_content': html,
            'metadata': metadata,
            'listings': listings
        }

        return result
    
    def save_to_file(self, data, filename='bmw_cars.json'):
        """
        Save scraped data to a JSON file
        """
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"Data saved to {filename}")
        except Exception as e:
            print(f"Error saving file: {e}")
    
    def run(self, url):
        """
        Main method to run the scraper
        """
        print("Starting BMW car scraper...")
        
        # Scrape the website
        scraped_data = self.scrape_bmw_cars(url)
        
        if scraped_data:
            # Extract car information
            car_info = self.extract_car_info(scraped_data)
            
            if car_info:
                print("\n" + "="*50)
                print("SCRAPED DATA SUMMARY")
                print("="*50)
                print(f"URL: {car_info['url']}")
                print(f"Title: {car_info.get('page_title')}")
                print(f"\nMetadata: {json.dumps(car_info.get('metadata', {}), indent=2)}")
                print("\nMarkdown content preview (first 500 chars):")
                print(car_info.get('markdown_content')[:500] if car_info.get('markdown_content') else "No markdown content")
                print("="*50)
                
                # Save to file
                self.save_to_file(car_info)
                
                return car_info
        
        return None


if __name__ == "__main__":
    # BMW new car search URL with filters
    bmw_url = "https://www.bmw.de/de-de/sl/neuwagensuche/results?filters=%257B%2522IS_INSTALLMENT%2522%253Atrue%252C%2522PRODUCT_CATEGORY_TYPE%2522%253A%255B%2522LEASE%2522%252C%2522LOAN%2522%255D%252C%2522PURCHASE_ONLINE%2522%253A%255Btrue%255D%257D"
    
    try:
        scraper = BMWCarScraper()
        result = scraper.run(bmw_url)
        
        if result and result.get('listings'):
            print("\n✓ Scraping completed successfully!")
            print(f"\nFound {len(result['listings'])} car listings\n")
            
            # Format as requested: list of {car_name, car_price, monthly_rate, Url, car_specification}
            formatted_cars = []
            for listing in result['listings']:
                formatted_cars.append({
                    "car_name": listing.get('title') or 'N/A',
                    "car_price": listing.get('offer_price') or listing.get('price') or 'N/A',
                    "monthly_rate": listing.get('monthly_rate') or 'N/A',
                    "Url": listing.get('Url') or listing.get('link') or 'N/A',
                    "car_specification": listing.get('car_specification') or listing.get('attributes') or {}
                })
            
            # Print formatted JSON
            print("="*50)
            print("NEW CAR LISTINGS (JSON FORMAT)")
            print("="*50)
            print(json.dumps(formatted_cars, indent=2, ensure_ascii=False))
            
            # Save formatted version
            with open('bmw_new_cars_formatted.json', 'w', encoding='utf-8') as f:
                json.dump(formatted_cars, f, indent=2, ensure_ascii=False)
            print(f"\n✓ Formatted listings saved to bmw_new_cars_formatted.json")
            
        else:
            print("\n✗ Scraping failed or no listings found!")
            
    except ValueError as e:
        print(f"Configuration error: {e}")
        print("\nPlease create a .env file with your FIRECRAWL_API_KEY:")
        print("FIRECRAWL_API_KEY=your_api_key_here")
    except Exception as e:
        print(f"Unexpected error: {e}")
