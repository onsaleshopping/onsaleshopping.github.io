# On Sale Shopping

Shows workout gear that is marked down right now, gathered from many activewear brands.

**Start it:** double-click `start.command`, or run `python3 server.py` and open http://localhost:8000.
Nothing to install. Deals refresh every hour while it is running.

**Add a store:** add a line to `stores.json` with its name and domain (and `"gender"` if it only
sells to one, and `"only"` to take just the products whose names contain certain words, or `"category"` for items whose names don't say what they are).
For a shop that sells many brands, add `"brands": true` to put the brand in front of each product name, `"skip"` to leave out
products whose names contain certain words, and `"pages"` to read more than 3,000 products.
If a store's items land in the wrong Women or Men tab, add `"women"` or `"men"` with a pattern found in the names or web
addresses of that group (2XU's `-wr7505b-` codes), or `"clothes"` to say who its unlabelled clothing is for.
Everyday items such as jeans and swimwear are left out by `NOT_WORKOUT` in `collector.py`. It works for stores built on Shopify whose prices are in US dollars and which allow
automated reading. To check one, open `https://STORE/products.json`; you should see product data.

- `collector.py` reads the stores and saves deals to `deals.json` (run it alone to see per-store results)
- `server.py` serves the site and runs the collector hourly
- `../Mockup Websites/index.html` is the website
- `python3 ../tests/test_collector.py` runs the tests

**Online version:** `.github/workflows/publish.yml` runs on GitHub. It collects fresh deals every hour
and publishes the site to GitHub Pages, so no computer of yours needs to be on.
