import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Misc."))
import collector as c

STORE = {"name": "Shop", "domain": "shop.test"}


def variant(id, price, was, size="S", color="Red", available=True):
    return {"id": id, "price": price, "compare_at_price": was, "available": available,
            "option1": color, "option2": size}


def product(*variants, **extra):
    return dict({"id": 1, "title": "Cozy Hoodie", "handle": "cozy", "product_type": "", "tags": [],
                 "options": [{"name": "Color"}, {"name": "Size"}], "variants": list(variants),
                 "images": [{"src": "https://x/y.jpg"}]}, **extra)


class Deals(unittest.TestCase):
    def test_ignores_full_price_and_sold_out(self):
        for v in (variant(1, "50", None), variant(1, "50", "50"), variant(1, "60", "50"),
                  variant(1, "0", "50"), variant(1, "25", "50", available=False)):
            self.assertIsNone(c.deal_from_product(product(v), STORE))

    def test_many_brand_shop_options(self):
        shop = dict(STORE, brands=True, skip="sps|test")
        v = variant(1, "20", "40")
        self.assertEqual(c.deal_from_product(product(v, vendor="Varley"), shop)["title"], "Varley Cozy Hoodie")
        self.assertEqual(c.deal_from_product(product(v, vendor="Cozy"), shop)["title"], "Cozy Hoodie")
        self.assertIsNone(c.deal_from_product(product(v, title="SPS Test Hoodie"), shop))
        self.assertEqual(c.deal_from_product(product(v, vendor="Varley"), STORE)["title"], "Cozy Hoodie")

    def test_keeps_womens_items_out_of_mens(self):
        v = variant(1, "20", "40")
        deal = lambda store=STORE, **extra: c.deal_from_product(product(v, **extra), store)
        self.assertEqual(deal()["gender"], "Unisex")
        self.assertEqual(deal(title="Limitless Sports Bra")["gender"], "Women")
        self.assertEqual(deal(title="Booty Short Set")["gender"], "Women")
        self.assertEqual(deal(handle="womens-staple-hoodie")["gender"], "Women")
        self.assertEqual(deal(handle="waffle-hoodie-all-gender")["gender"], "Unisex")
        self.assertEqual(deal(title="Men's Run Tight")["gender"], "Men")
        mens = dict(STORE, gender="Men", women=r"^W\d+\.")
        self.assertEqual(deal(mens, title="W072. Pocket Legging")["gender"], "Women")
        self.assertEqual(deal(mens, title="0747. Pocket Legging")["gender"], "Men")
        shop = dict(STORE, clothes="Women")
        self.assertEqual(deal(shop)["gender"], "Women")
        self.assertEqual(deal(shop, title="Yoga Mat")["gender"], "Unisex")

    def test_best_discount_and_only_its_sizes(self):
        d = c.deal_from_product(product(
            variant(1, "40", "50", "S"), variant(2, "20", "60", "M", "Blue"),
            variant(3, "20", "60", "L", "Blue"), variant(4, "20", "60", "XL", "Blue", False)), STORE)
        self.assertEqual((d["price"], d["was"], d["percent"], d["color"]), (20, 60, 66, "Blue"))
        self.assertEqual(d["sizes"], ["M", "L"])
        self.assertEqual(d["url"], "https://shop.test/products/cozy?variant=2")

    def test_skips_non_workout(self):
        for title in ("Gift Card", "Slim Jeans", "Cloud Slides", "Whey Protein", "Swim Trunk 6\""):
            self.assertIsNone(c.deal_from_product(product(variant(1, "5", "9"), title=title), STORE), title)

    def test_streetwear_store_keeps_everyday_clothes(self):
        street, v = dict(STORE, style="Streetwear"), variant(1, "20", "40")
        self.assertIsNone(c.deal_from_product(product(v, title="Baggy Denim Jeans"), STORE))
        jeans = c.deal_from_product(product(v, title="Baggy Denim Jeans"), street)
        self.assertEqual((jeans["style"], jeans["category"]), ("Streetwear", "Joggers & Pants"))
        self.assertEqual(c.deal_from_product(product(v, title="Wool Coat"), street)["category"], "Hoodies & Jackets")
        self.assertEqual(c.deal_from_product(product(v), STORE)["style"], "Gym")
        for junk in ("Logo Sticker Pack", "Team Skateboard Deck", "Gift Card"):
            self.assertIsNone(c.deal_from_product(product(v, title=junk), street))

    def test_store_limited_to_some_products(self):
        store = dict(STORE, only="dasher|trail")
        self.assertIsNone(c.deal_from_product(product(variant(1, "5", "9"), title="Wool Cruiser"), store))
        self.assertTrue(c.deal_from_product(product(variant(1, "5", "9"), title="Men's Dashers"), store))

    def test_category(self):
        for title, kind, want in (("Airlift Bra Top", "", "Sports Bras"), ("High-Waist Legging - Short Black", "", "Leggings & Tights"),
                                  ("Short-Sleeve Tee", "", "Tops & Tanks"), ("Zephyr 5\" Short", "", "Shorts & Skirts"),
                                  ("Core 1/4 Zip", "", "Hoodies & Jackets"), ("Court Dress", "", "Dresses & Onesies"),
                                  ("Knee Sleeves", "", "Gym Gear & Bags"), ("Lifting Belt", "", "Gym Gear & Bags"),
                                  ("The Flyer", "Women's Shoes", "Shoes"), ("Crew Socks", "", "Socks & Hats"),
                                  ("Tech Jogger in Navy", "", "Joggers & Pants")):
            self.assertEqual(c.category_of(title, kind), want, title)

    def test_gender(self):
        self.assertEqual(c.gender_of("Women's Runner", "", []), "Women")
        self.assertEqual(c.gender_of("Tee", "Mens - Tops", []), "Men")
        self.assertEqual(c.gender_of("Boot", "Kid's Shoes", []), "Kids")
        self.assertEqual(c.gender_of("Tee", "", ["allbirds::gender => womens"]), "Women")
        self.assertEqual(c.gender_of("Tee", "", []), "Unisex")
        self.assertEqual(c.gender_of("RecTrek Pant", "Pants", [], "Women", "m-rectrek-pant-bosc"), "Men")
        self.assertEqual(c.gender_of("RecTrek Pant", "Pants", [], "Women", "w-rectrek-pant-black"), "Women")
        self.assertEqual(c.gender_of("All Gender Tee | Women's Running Division", "", []), "Unisex")
        self.assertEqual(c.gender_of("Staple Hoodie", "Unisex Tops", [], None, "womens-staple-hoodie"), "Women")
        # tags that lean one way decide; a shared "Men's and Women's Deals" tag does not make an item for everyone
        deals = ["Men's and Women's Deals", "Women's", "Women's Deals", "womens tops"]
        self.assertEqual(c.gender_of("Pride Short Sleeve", "WTee", deals), "Women")
        self.assertEqual(c.gender_of("Slash Short Sleeve", "", ["men", "men's", "men's outlet", "Women's"]), "Men")
        self.assertEqual(c.gender_of("Crew Socks", "", ["Gender: Mens", "Gender: Unisex", "Gender: Womens"]), "Unisex")

    def test_store_marks(self):
        deal = lambda store=STORE, **extra: c.deal_from_product(product(variant(1, "20", "40"), **extra), store)
        codes = dict(STORE, women=r"-w[a-z]\d{4}[a-z]-", men=r"-m[a-z]\d{4}[a-z]-")
        self.assertEqual(deal(codes, handle="flex-short-wa7536b-black")["gender"], "Women")
        self.assertEqual(deal(codes, handle="aero-jacket-mr7577a-midnight")["gender"], "Men")
        self.assertEqual(deal(dict(STORE, clothes="Men"))["gender"], "Men")
        self.assertEqual(deal(title="Tempo Biker Short Set")["gender"], "Women")

    def test_sizes(self):
        for raw, want in (("XS - 36", "XS"), ("2/XXS", "XXS"), ("US 6", "6"), ("S-30", "S"), ("Small", "S"),
                          ("M 8 / W 10", "M 8 / W 10"), ("Men's 8", "Men's 8"), ("32B", "32B"), ("8.5", "8.5"),
                          ("XXL", "2XL"), ("2X-Large", "2XL"), ("OS", "One size"), ("XLARGE", "XL"), ("XSmall", "XS"),
                          ("XXSmall", "XXS"), ("XXLarge", "2XL"), ("Extra-Large", "XL"), ("XXXXL", "4XL"), ("LG", "L"),
                          ("SM/MD", "S/M"), ("OSFA", "One size"), ("2X", "2X"), ("One size", "One size"),
                          ("Large", "L"), ("Long 79\" (200cm)", "Long 79\" (200cm)")):
            self.assertEqual(c.clean_size(raw), want, raw)


class Merge(unittest.TestCase):
    def test_keeps_first_seen_and_stale_store(self):
        prev = {"updated": 100, "stores": [{"name": "B", "lastOk": 100}],
                "deals": [{"id": "a1", "store": "A", "firstSeen": 50}, {"id": "b1", "store": "B", "firstSeen": 60}]}
        res = [({"name": "A"}, ([{"id": "a1", "store": "A"}, {"id": "a2", "store": "A"}], 2, True)),
               ({"name": "B"}, OSError("down"))]
        out = c.merge(prev, res, 200)
        self.assertEqual({d["id"]: d["firstSeen"] for d in out["deals"]}, {"a1": 50, "a2": 200, "b1": 60})
        out = c.merge(prev, res, 100 + c.KEEP_STALE_SECONDS + 1)
        self.assertNotIn("b1", [d["id"] for d in out["deals"]])


if __name__ == "__main__":
    unittest.main()
