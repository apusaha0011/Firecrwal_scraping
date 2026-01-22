# firecrwal

BMW scraping utility that fetches BMW new-car listings and writes both raw and
formatted JSON outputs.

**What `car.py` does:**
- Loads `FIRECRAWL_API_KEY` from a `.env` file (uses `python-dotenv`).
- Calls the Firecrawl scraping API to request the target BMW new-car search URL
	and retrieve both `markdown` and `html` content.
- Parses the returned content in `extract_car_info()`:
	- Prefers parsing the `markdown` for BMW model links, prices and rates.
	- Falls back to HTML parsing with `BeautifulSoup` when markdown parsing
		doesn't find enough listings. HTML parsing uses heuristics to find
		listing cards, extract titles, prices, monthly rates, specs and links.
	- Normalizes information into a `listings` array containing title, price,
		monthly_rate, offer_price, Url and `car_specification`.
- Saves full scraped result to `bmw_cars.json` and a simplified/normalized
	list to `bmw_new_cars_formatted.json`.

**Outputs (files created):**
- `bmw_cars.json`: raw result object produced by `extract_car_info()`; includes
	page title, markdown/html content, metadata and the full `listings` array.
- `bmw_new_cars_formatted.json`: an array of simplified car objects each with
	the keys: `car_name`, `car_price`, `monthly_rate`, `Url`, `car_specification`.

**How to run:**
1. Create a `.env` file in the project root containing your Firecrawl API key:

	 FIRECRAWL_API_KEY=your_api_key_here

2. Install requirements:

	 pip install -r requirements.txt

3. Run the scraper:

	 python car.py

4. After a successful run you'll see console output and the two JSON files in
	 the project root.

**Notes & implementation details:**
- The scraper waits up to 5s for dynamic content to load and uses a 60s HTTP
	timeout when calling the Firecrawl API (see payload `waitFor` and `timeout`).
- Price and rate extraction use regex heuristics and German/English keywords
	(e.g. `Angebotspreis`, `Monat`, `€/Monat`).
- HTML parsing attempts to be resilient by inspecting card-like elements,
	extracting `li`, `dl`, table rows and nearby text for attributes.
- The script prints progress and a JSON preview to the console for inspection.



