"""Pulls discounted workout gear from the stores in stores.json into deals.json."""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
STORES_FILE = os.path.join(ROOT, "stores.json")
DEALS_FILE = os.path.join(ROOT, "deals.json")
USER_AGENT = "SaleFinderBot/0.1"
PAGE_SIZE = 250
MAX_PAGES = 12          # up to 3,000 products per store, unless the store's line sets "pages"
DELAY_SECONDS = 1.0     # pause between requests to the same store
KEEP_STALE_SECONDS = 24 * 3600  # keep a failing store's last deals this long
MAX_PERCENT = 95        # bigger "discounts" are nearly always data mistakes

CATEGORIES = [
    ("Sports Bras", r"bras?|bralettes?|bandeaus?"),
    ("Leggings & Tights", r"leggings?|tights?|capris?|7 8|yoga pants?|flares?|bootcut"),
    ("Shorts & Skirts", r"shorts?|skirts?|skorts?|sweatshorts?|bikers?"),
    ("Joggers & Pants", r"joggers?|pants?|sweatpants?|trackpants?|sweats|bottoms?|jeans?|denim|chinos?|trousers?|cargos?|slacks|overalls"),
    ("Tops & Tanks", r"tops?|tees?|t shirts?|shirts?|polos?|tanks?|henleys?|bodysuits?|camis?|crops?|singlets?|jerseys?|raglan|stringers?|long ?sleeves?|short ?sleeves?|turtlenecks?|mock ?necks?|base ?layers?|rash ?guards?|crews?|button ?(?:ups?|downs?)|flannels?"),
    ("Hoodies & Jackets", r"hoodies?|hoody|sweatshirts?|pullovers?|crewnecks?|jackets?|vests?|windbreakers?|bombers?|fleece|outerwear|anoraks?|shells?|parkas?|puffers?|hooded|quarter zip|half zip|full zip|1 4 zip|1 2 zip|3 4 zip|coats?|sweaters?|cardigans?|knits?|blazers?|varsity|truckers? jackets?|overshirts?|shackets?|hoods?"),
    ("Dresses & Onesies", r"dress|dresses|onesies?|jumpsuits?|unitards?|rompers?|playsuits?|trisuits?|wetsuits?"),
    ("Shoes", r"shoes?|sneakers?|trainers?|runners?|footwear|spikes|boots?|sandals?|slides?|loafers?|clogs?|slippers?|mules?|flats|heels?|ballerinas?|pumps"),
    ("Socks & Hats", r"socks?|hats?|caps?|beanies?|headbands?|visors?|headwear|gloves?|no show|quarter sock|snapbacks?|strapbacks?|[56] (?:panel|pnl)|buckets?|balaclavas?"),
    ("Gym Gear & Bags", r"bags?|backpacks?|duffels?|duffles?|totes?|belts?|straps?|wraps?|(?:knee|elbow|arm|calf|leg|compression) sleeves?|guards?|mats?|blocks?|bands?|wristbands?|lifting grips?|bottles?|shakers?|accessories|accessory"),
]
CATEGORIES = [(name, re.compile(r"\b(?:%s)\b" % words, re.I)) for name, words in CATEGORIES]

# Workout brands sell everyday things too. Anything matching here is left off the site.
NOT_WORKOUT = re.compile(
    r"\b(?:gift ?cards?|gift wrap|e-gift|free gift|bundles?|memberships?|stickers?|patch(?:es)?|flags?|keychains?|keyrings?|"
    r"candles?|blankets?|books?|shipping|insurance|donation|cleaning|cleaner|mat wash|detergent|insoles?|laces|"
    r"creatine|protein|pre-?workout|supplements?|phone case|iphone|jewelry|earrings?|necklaces?|bracelets?|sunglasses|"
    r"planners?|testing product|makeup|pendants?|meditation|cleansers?|moisturiz\w+|carabiners?|jorts?|scrunchies?|hair|claw clips?|jeans?|denim|chinos?|trousers?|slacks|blazers?|cardigans?|sweaters?|cashmere|"
    r"faux (?:leather|fur|shearling|suede)|leather|suede|satin|silk|corduroy|linen|flannels?|button[- ](?:ups?|downs?)|one[- ]piece|key chains?|dress shirts?|"
    r"coats?|trench|boots?|booties|sandals?|slides?|heels?|loafers?|slippers?|clogs?|mules?|ballet flats?|"
    r"sleep\w*|pajamas?|pyjamas?|robes?|lingerie|thongs?|briefs?|boxers?|underwear|panty|panties|"
    r"swim\w*|bikinis?|boardshorts?|maxi|gown|scarf|scarves)\b", re.I)
# Streetwear stores keep everyday clothing, so only things that are not clothing, shoes or bags are left off.
NOT_STREETWEAR = re.compile(
    r"\b(?:gift ?cards?|gift wrap|e-gift|free gift|memberships?|stickers?|decals?|patch(?:es)?|pins?|flags?|keychains?|keyrings?|key chains?|"
    r"candles?|incense|blankets?|pillows?|rugs?|towels?|books?|magazines?|zines?|posters?|prints?|shipping|insurance|donation|"
    r"cleaning|cleaner|insoles?|laces|phone case|iphone|airpods?|jewelry|earrings?|necklaces?|bracelets?|rings?|chains?|pendants?|"
    r"sunglasses|testing product|mugs?|cups?|glass(?:es)?|tumblers?|lighters?|ashtrays?|air fresheners?|toys?|figures?|plush|"
    r"decks?|skateboards?|wheels|trucks|griptape|grip tape|bearings|wax|basketballs?|footballs?|umbrellas?|chairs?|coolers?|"
    r"cases?|chargers?|mirrors?|balls?|watch(?:es)?|masks?|wallets?|lanyards?|ornaments?|puzzles?|cards|magnets?|vinyl|records?|cassettes?|fragrances?|perfume|cologne|soap|lotion|underwear|boxers?|briefs?)\b", re.I)
KIDS = re.compile(r"\b(kids?|boys?|girls|toddlers?|baby|infants?|youth)\b", re.I)
WOMEN = re.compile(r"\b(womens?|ladies|gals|for her)\b", re.I)
MEN = re.compile(r"\b(mens?|guys|for him)\b", re.I)
UNISEX = re.compile(r"\b(unisex|all[- ]gender|gender[- ]neutral)\b", re.I)
HANDLE_CODE = re.compile(r"^([mw])-")
# With no word saying who an item is for, these are still women's, so they stay out of the Men tab.
WOMEN_CATEGORIES = ("Sports Bras", "Dresses & Onesies", "Leggings & Tights")
WOMEN_ITEMS = re.compile(r"\b(skirts?|skorts?|booty|biker|maternity|leotards?|bodysuits?|crop(?:ped)?)\b", re.I)
NOT_CLOTHES = ("Shoes", "Socks & Hats", "Gym Gear & Bags", "Other")


class StoreError(Exception):
    pass


def fetch(url):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as res:
                return res.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
        except (urllib.error.URLError, OSError):
            if attempt == 2:
                raise
            time.sleep(2)


def plain(text):
    """Makes "Women's" and "Womens" look the same to the word rules above."""
    return re.sub(r"['\u2019]s\b", "s", re.sub(r"[:/_>|-]", " ", str(text)), flags=re.I)


def money(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def category_of(title, product_type, default=None):
    """The last matching word names the item: a "Shirt Dress" is a dress, "Denim Shorts" are shorts."""
    item = re.split(r"\s+[-|(]|\s+(?:in|with)\s+", title, flags=re.I)[0]
    for text in (item, title, product_type):
        text = re.sub(r"[-/:]", " ", plain(text))
        if CATEGORIES[0][1].search(text):  # a "Bra Top" is a bra
            return CATEGORIES[0][0]
        best, best_end = None, -1
        for name, pattern in CATEGORIES:
            for m in pattern.finditer(text):
                if m.end() > best_end:
                    best, best_end = name, m.end()
        if best:
            return best
        if "sock" in text.lower():
            return "Socks & Hats"
    return default or "Other"


def tags_gender(tags):
    """Who the tags say an item is for, or None when they don't settle it."""
    women = men = 0
    for tag in tags:
        tag = plain(tag)
        if UNISEX.search(tag):
            return "Unisex"
        w, m = WOMEN.search(tag), MEN.search(tag)
        if w and not m:
            women += 1
        elif m and not w:
            men += 1
    # A stray tag such as "Women's" on a men's outlet item should not make it show for everyone.
    if women and women >= 3 * men:
        return "Women"
    if men and men >= 3 * women:
        return "Men"
    return None


def gender_of(title, product_type, tags, default=None, handle=""):
    texts = [plain(t) for t in (title, product_type, handle)]  # the web address often says "womens-" when the name does not
    for i, text in enumerate(texts):
        if KIDS.search(text):
            return "Kids"
        if i == 0 and UNISEX.search(text):
            return "Unisex"  # "All Gender Tee | Women's Running Division" is for everyone
        women, men = WOMEN.search(text), MEN.search(text)
        if women and not men:
            return "Women"
        if men and not women:
            return "Men"
        if men and women:
            return "Unisex"
    if any(UNISEX.search(text) for text in texts):
        return "Unisex"
    code = HANDLE_CODE.match(handle)  # "m-rectrek-pant" and "w-rectrek-pant"
    if code:
        return "Men" if code.group(1) == "m" else "Women"
    return default or tags_gender(tags) or "Unisex"


LETTER = re.compile(r"(?<![\w.])(XXXS|XXS|XS|S|M|L|XL|XXL|XXXL|[2-6]XL)(?![\w.])", re.I)
WORDS = {"extra small": "XS", "x-small": "XS", "xx-small": "XXS", "small": "S", "medium": "M",
         "large": "L", "extra large": "XL", "x-large": "XL", "xx-large": "2XL", "xxl": "2XL", "xxxl": "3XL"}


SHORT = {"xs": "XS", "sm": "S", "md": "M", "lg": "L", "xlg": "XL"}


def x_size(count, letter):
    """x_size(2, "L") is "2XL"; x_size(2, "S") is "XXS"."""
    if letter == "L" and count > 1:
        return "%dXL" % count
    return "X" * count + letter


def clean_size(raw):
    raw = str(raw).strip()
    low = raw.lower()
    if low in WORDS:
        return WORDS[low]
    big = re.match(r"^([2-6])\s*x[- ]?large$", low)
    if big:
        return big.group(1) + "XL"
    worded = re.match(r"^(x{0,5}|extra)[- ]?(small|large)$", low)  # XSmall, XXLARGE, Extra-Large
    if worded:
        return x_size(1 if worded.group(1) == "extra" else len(worded.group(1)), worded.group(2)[0].upper())
    many = re.match(r"^(x{2,5})l$", low)  # XXXXL
    if many:
        return x_size(len(many.group(1)), "L")
    parts = [part.strip() for part in low.split("/")]
    if all(part in SHORT for part in parts):  # LG, SM/MD
        return "/".join(SHORT[part] for part in parts)
    if re.search(r"one ?size|^os$|^one$|^onesz$|^o/s$|^osf[am]$", low):
        return "One size"
    if not re.search(r"\b[mw]\s*\d", low):  # "M 8 / W 10" is a shoe size, not Medium
        found = LETTER.search(re.sub(r"['\u2019]s\b", "", raw))
        if found:
            size = found.group(1).upper()
            return WORDS.get(size.lower(), size)
    return re.sub(r"^(us|size)\s*", "", raw, flags=re.I)


def deal_from_product(product, store):
    """Returns a deal for the best in-stock discount on this product, or None."""
    title = product.get("title") or ""
    kind = product.get("product_type") or ""
    tags = product.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    style = store.get("style", "Gym")
    left_off = NOT_STREETWEAR if style == "Streetwear" else NOT_WORKOUT
    if not title or not product.get("handle") or left_off.search(title + " " + kind):
        return None
    if store.get("only") and not re.search(r"\b(?:%s)" % store["only"], title, re.I):
        return None
    if store.get("skip") and re.search(r"\b(?:%s)\b" % store["skip"], title, re.I):
        return None
    # A shop that sells many brands often leaves the brand out of the product name.
    vendor = (product.get("vendor") or "").strip()
    if store.get("brands") and vendor and not title.lower().startswith(vendor.lower()):
        title = "%s %s" % (vendor, title)
    if any("hidden on site" == t.lower() for t in tags):
        return None

    best, best_pct = None, 0
    for v in product.get("variants") or []:
        price, was = money(v.get("price")), money(v.get("compare_at_price"))
        if not v.get("available") or price <= 0 or was <= price:
            continue
        pct = (was - price) / was * 100
        if best_pct < pct <= MAX_PERCENT:
            best, best_pct = v, pct
    if best is None or round(best_pct) < 1:
        return None

    size_key = color_key = None
    for i, opt in enumerate(product.get("options") or [], 1):
        name = (opt.get("name") or "").lower()
        if size_key is None and re.search(r"size|waist", name):
            size_key = "option%d" % i
        if color_key is None and name in ("color", "colour"):
            color_key = "option%d" % i
    color = best.get(color_key) if color_key else None
    sizes = []
    if size_key:
        for v in product["variants"]:
            same = (v.get("available") and v.get("price") == best.get("price")
                    and v.get("compare_at_price") == best.get("compare_at_price")
                    and (not color_key or v.get(color_key) == color))
            if same and v.get(size_key):
                size = clean_size(v[size_key])
                if size not in sizes:
                    sizes.append(size)

    category = category_of(title, kind, store.get("category"))
    gender = gender_of(title, kind, tags, store.get("gender"), product["handle"])
    # A store's own marks: ASRV's "W072." names, or 2XU's "-wr7505b-" product codes in the web address.
    for who, key in (("Women", "women"), ("Men", "men")):
        if store.get(key) and any(re.search(store[key], text, re.I) for text in (product["title"], product["handle"])):
            gender = who
    if gender == "Unisex" and (category in WOMEN_CATEGORIES or WOMEN_ITEMS.search(title)):
        gender = "Women"
    if gender == "Unisex" and store.get("clothes") and category not in NOT_CLOTHES:
        gender = store["clothes"]  # a mostly-women's shop: unlabelled clothing is women's, mats and socks are for anyone

    images = product.get("images") or []
    image = (best.get("featured_image") or {}).get("src") or (images[0].get("src") if images else "")
    return {
        "id": "%s:%s" % (store["domain"], product["id"]),
        "title": title.strip(),
        "store": store["name"],
        "url": "https://%s/products/%s?variant=%s" % (
            store["domain"], urllib.parse.quote(product["handle"]), best["id"]),
        "image": image if str(image).startswith("https://") else "",
        "price": money(best["price"]),
        "was": money(best["compare_at_price"]),
        "percent": int(best_pct),  # round down, never overstate
        "color": color or "",
        "sizes": sizes,
        "category": category,
        "gender": gender,
        "style": style,
    }


def check_allowed(domain):
    robots = urllib.robotparser.RobotFileParser()
    try:
        robots.parse(fetch("https://%s/robots.txt" % domain).decode("utf-8", "ignore").splitlines())
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return
    if not robots.can_fetch(USER_AGENT, "https://%s/products.json?limit=250" % domain):
        raise StoreError("store does not allow automated reading")


def collect_store(store):
    domain = store["domain"]
    check_allowed(domain)
    currency = json.loads(fetch("https://%s/meta.json" % domain)).get("currency")
    if currency != "USD":
        raise StoreError("prices are in %s, not USD" % currency)
    deals, scanned, complete = {}, 0, False
    for page in range(1, store.get("pages", MAX_PAGES) + 1):
        time.sleep(DELAY_SECONDS)
        url = "https://%s/products.json?limit=%d&page=%d" % (domain, PAGE_SIZE, page)
        products = json.loads(fetch(url))["products"]
        scanned += len(products)
        for product in products:
            deal = deal_from_product(product, store)
            if deal:
                deals[deal["id"]] = deal
        if len(products) < PAGE_SIZE:
            complete = True
            break
    return list(deals.values()), scanned, complete


def load_deals():
    try:
        with open(DEALS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {"updated": 0, "stores": [], "deals": []}


def merge(previous, results, now):
    """Combines fresh results with what we had, keeping when each deal was first seen."""
    old_deals = {d["id"]: d for d in previous["deals"]}
    old_status = {s["name"]: s for s in previous["stores"]}
    deals, stores = [], []
    for store, outcome in results:
        name = store["name"]
        if isinstance(outcome, Exception):
            last_ok = old_status.get(name, {}).get("lastOk", 0)
            kept = [d for d in previous["deals"] if d["store"] == name] if now - last_ok < KEEP_STALE_SECONDS else []
            deals += kept
            stores.append({"name": name, "ok": False, "error": str(outcome), "lastOk": last_ok, "deals": len(kept)})
            continue
        fresh, scanned, complete = outcome
        for d in fresh:
            d["firstSeen"] = old_deals.get(d["id"], {}).get("firstSeen", now)
        deals += fresh
        stores.append({"name": name, "ok": True, "lastOk": now, "deals": len(fresh),
                       "scanned": scanned, "complete": complete})
    return {"updated": now, "stores": stores, "deals": deals}


def refresh():
    with open(STORES_FILE, encoding="utf-8") as f:
        stores = json.load(f)

    def attempt(store):
        try:
            return store, collect_store(store)
        except Exception as e:  # one broken store must not stop the others
            return store, e

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(attempt, stores))
    data = merge(load_deals(), results, int(time.time()))
    os.makedirs(os.path.dirname(DEALS_FILE), exist_ok=True)
    temp = DEALS_FILE + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(temp, DEALS_FILE)
    return data


if __name__ == "__main__":
    result = refresh()
    for s in result["stores"]:
        note = "" if s["ok"] else "  FAILED: " + s["error"]
        if s["ok"]:
            note = "  (%d products checked%s)" % (s["scanned"], "" if s["complete"] else ", more not checked")
        print("%-24s %5d deals%s" % (s["name"], s["deals"], note))
    print("Total: %d deals" % len(result["deals"]))
    if sum(s["ok"] for s in result["stores"]) < len(result["stores"]) / 2:
        raise SystemExit("More than half the stores failed, so this result should not be published.")
