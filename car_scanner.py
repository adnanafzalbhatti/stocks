"""
Car Scanner Agent
Scans multiple car listing platforms for:
  - Toyota Highlander Hybrid XLE or higher trim
  - Under 100k miles
  - Under $21,000
  - Clean title, no accidents
  - Within 150 miles of 07452 (Ramsey, NJ)

Runs every 6 hours via cron.
Sends new listings to Telegram (+ optional SMS via Twilio).
"""

import requests
import json
import os
import re
import hashlib
from datetime import datetime
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

# ─── Configuration ───────────────────────────────────────────────────────────
ZIP_CODE = "07452"
RADIUS_MILES = 150
MAX_PRICE = 21000
MAX_MILEAGE = 100000
MAKE = "Toyota"
MODEL = "Highlander Hybrid"
TRIMS = ["XLE", "Limited", "Platinum"]  # XLE or better

SEEN_FILE = os.path.join(os.path.dirname(__file__), "signals", "seen_cars.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Cache-Control": "max-age=0",
}


def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r") as f:
            return json.load(f)
    return []


def save_seen(seen):
    os.makedirs(os.path.dirname(SEEN_FILE), exist_ok=True)
    with open(SEEN_FILE, "w") as f:
        json.dump(seen, f, indent=2)


def listing_id(listing):
    """Generate unique ID for a listing to avoid duplicates."""
    raw = f"{listing.get('title','')}{listing.get('price','')}{listing.get('mileage','')}{listing.get('url','')}".lower()
    return hashlib.md5(raw.encode()).hexdigest()


# ═══════════════════════════════════════════════════════════════════════════════
# PLATFORM SCRAPERS
# ═══════════════════════════════════════════════════════════════════════════════

def scrape_autotrader():
    """Scrape Autotrader for Highlander Hybrid listings."""
    listings = []
    try:
        url = (
            f"https://www.autotrader.com/cars-for-sale/all-cars/"
            f"{MAKE.lower()}/{MODEL.lower().replace(' ', '-')}/"
            f"ramsey-nj-{ZIP_CODE}"
            f"?requestId=1&searchRadius={RADIUS_MILES}"
            f"&maxPrice={MAX_PRICE}&maxMileage={MAX_MILEAGE}"
            f"&isNewSearch=true&marketExtension=include"
        )
        print(f"    Autotrader: {url[:80]}...")
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            print(f"    Autotrader: HTTP {resp.status_code}")
            return listings

        soup = BeautifulSoup(resp.text, "html.parser")

        # Find listing cards
        cards = soup.find_all("div", {"data-cmp": "inventoryListing"})
        if not cards:
            cards = soup.find_all("div", class_=re.compile(r"inventory-listing"))

        for card in cards:
            try:
                title_el = card.find("h2") or card.find("a", class_=re.compile(r"title"))
                title = title_el.get_text(strip=True) if title_el else ""

                # Check trim
                if not any(trim.lower() in title.lower() for trim in TRIMS + ["highlander hybrid"]):
                    continue

                price_el = card.find("span", class_=re.compile(r"first-price"))
                price_text = price_el.get_text(strip=True) if price_el else ""
                price = int(re.sub(r'[^\d]', '', price_text)) if price_text else 0

                mileage_el = card.find("span", string=re.compile(r'mi\.|miles', re.I))
                mileage_text = mileage_el.get_text(strip=True) if mileage_el else ""
                mileage = int(re.sub(r'[^\d]', '', mileage_text)) if mileage_text else 0

                link_el = card.find("a", href=True)
                link = link_el["href"] if link_el else ""
                if link and not link.startswith("http"):
                    link = "https://www.autotrader.com" + link

                if price > 0 and price <= MAX_PRICE and mileage <= MAX_MILEAGE:
                    listings.append({
                        "source": "Autotrader",
                        "title": title,
                        "price": price,
                        "mileage": mileage,
                        "url": link,
                    })
            except Exception:
                continue

    except Exception as e:
        print(f"    Autotrader error: {e}")

    print(f"    Autotrader: {len(listings)} matches")
    return listings


def scrape_cargurus():
    """Scrape CarGurus for Highlander Hybrid listings."""
    listings = []
    try:
        url = (
            f"https://www.cargurus.com/Cars/inventorylisting/viewDetailsFilterViewInventoryListing.action"
            f"?sourceContext=carGurusHomePageModel"
            f"&entitySelectingHelper.selectedEntity=d2089"  # Highlander Hybrid entity ID
            f"&zip={ZIP_CODE}"
            f"&distance={RADIUS_MILES}"
            f"&maxPrice={MAX_PRICE}"
            f"&maxMileage={MAX_MILEAGE}"
            f"&sortDir=ASC&sortType=PRICE"
        )
        print(f"    CarGurus: fetching...")
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            print(f"    CarGurus: HTTP {resp.status_code}")
            return listings

        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.find_all("div", class_=re.compile(r"listing-row|result-card", re.I))

        for card in cards:
            try:
                title_el = card.find("h4") or card.find("a", class_=re.compile(r"listing-title"))
                title = title_el.get_text(strip=True) if title_el else ""

                if not any(trim.lower() in title.lower() for trim in TRIMS + ["highlander hybrid"]):
                    continue

                price_el = card.find("span", class_=re.compile(r"price"))
                price_text = price_el.get_text(strip=True) if price_el else ""
                price = int(re.sub(r'[^\d]', '', price_text)) if price_text else 0

                mileage_el = card.find("span", string=re.compile(r'mi\.|miles|k mi', re.I))
                mileage_text = mileage_el.get_text(strip=True) if mileage_el else ""
                mileage = int(re.sub(r'[^\d]', '', mileage_text)) if mileage_text else 0

                link_el = card.find("a", href=True)
                link = link_el["href"] if link_el else ""
                if link and not link.startswith("http"):
                    link = "https://www.cargurus.com" + link

                if price > 0 and price <= MAX_PRICE and mileage <= MAX_MILEAGE:
                    listings.append({
                        "source": "CarGurus",
                        "title": title,
                        "price": price,
                        "mileage": mileage,
                        "url": link,
                    })
            except Exception:
                continue

    except Exception as e:
        print(f"    CarGurus error: {e}")

    print(f"    CarGurus: {len(listings)} matches")
    return listings


def scrape_cars_com():
    """Scrape Cars.com for Highlander Hybrid listings."""
    listings = []
    try:
        url = (
            f"https://www.cars.com/shopping/results/"
            f"?dealer_id=&keyword=highlander+hybrid"
            f"&list_price_max={MAX_PRICE}"
            f"&maximum_distance={RADIUS_MILES}"
            f"&mileage_max={MAX_MILEAGE}"
            f"&stock_type=all"
            f"&zip={ZIP_CODE}"
        )
        print(f"    Cars.com: fetching...")
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            print(f"    Cars.com: HTTP {resp.status_code}")
            return listings

        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.find_all("div", class_=re.compile(r"vehicle-card"))

        for card in cards:
            try:
                title_el = card.find("h2") or card.find("a", class_=re.compile(r"vehicle-card-link"))
                title = title_el.get_text(strip=True) if title_el else ""

                if "highlander" not in title.lower():
                    continue

                price_el = card.find("span", class_=re.compile(r"primary-price"))
                price_text = price_el.get_text(strip=True) if price_el else ""
                price = int(re.sub(r'[^\d]', '', price_text)) if price_text else 0

                mileage_el = card.find("div", class_=re.compile(r"mileage"))
                mileage_text = mileage_el.get_text(strip=True) if mileage_el else ""
                mileage = int(re.sub(r'[^\d]', '', mileage_text)) if mileage_text else 0

                link_el = card.find("a", href=True)
                link = link_el["href"] if link_el else ""
                if link and not link.startswith("http"):
                    link = "https://www.cars.com" + link

                if price > 0 and price <= MAX_PRICE and mileage <= MAX_MILEAGE:
                    listings.append({
                        "source": "Cars.com",
                        "title": title,
                        "price": price,
                        "mileage": mileage,
                        "url": link,
                    })
            except Exception:
                continue

    except Exception as e:
        print(f"    Cars.com error: {e}")

    print(f"    Cars.com: {len(listings)} matches")
    return listings


def scrape_facebook_marketplace():
    """
    Facebook Marketplace search URL (opens in browser, can't scrape directly).
    We provide the search link for manual check.
    """
    url = (
        f"https://www.facebook.com/marketplace/{ZIP_CODE}/search/"
        f"?query=toyota%20highlander%20hybrid%20xle"
        f"&maxPrice={MAX_PRICE}"
        f"&maxMileage={MAX_MILEAGE}"
        f"&radius={RADIUS_MILES}"
    )
    return url


def scrape_craigslist():
    """Scrape Craigslist North Jersey for Highlander Hybrid."""
    listings = []
    try:
        url = (
            f"https://newjersey.craigslist.org/search/cta"
            f"?query=toyota+highlander+hybrid+xle"
            f"&max_price={MAX_PRICE}"
            f"&max_auto_miles={MAX_MILEAGE}"
            f"&auto_title_status=1"  # Clean title
            f"&search_distance={RADIUS_MILES}"
            f"&postal={ZIP_CODE}"
        )
        print(f"    Craigslist: fetching...")
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            print(f"    Craigslist: HTTP {resp.status_code}")
            return listings

        soup = BeautifulSoup(resp.text, "html.parser")
        results = soup.find_all("li", class_=re.compile(r"cl-search-result|result-row"))

        for item in results:
            try:
                title_el = item.find("a", class_=re.compile(r"posting-title|cl-app-anchor")) or item.find("a")
                title = title_el.get_text(strip=True) if title_el else ""
                link = title_el["href"] if title_el and title_el.get("href") else ""

                price_el = item.find("span", class_=re.compile(r"priceinfo|result-price"))
                price_text = price_el.get_text(strip=True) if price_el else ""
                price = int(re.sub(r'[^\d]', '', price_text)) if price_text else 0

                if price > 0 and price <= MAX_PRICE:
                    listings.append({
                        "source": "Craigslist",
                        "title": title if title else "Toyota Highlander Hybrid",
                        "price": price,
                        "mileage": 0,  # Craigslist doesn't always show mileage in search
                        "url": link,
                    })
            except Exception:
                continue

    except Exception as e:
        print(f"    Craigslist error: {e}")

    print(f"    Craigslist: {len(listings)} matches")
    return listings


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN AGENT
# ═══════════════════════════════════════════════════════════════════════════════

def send_car_telegram(message):
    """Send car listing to Telegram."""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    if not bot_token or not chat_id:
        print("  [!] Telegram not configured")
        return
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        chunks = [message[i:i+4000] for i in range(0, len(message), 4000)]
        for chunk in chunks:
            requests.post(url, json={"chat_id": chat_id, "text": chunk}, timeout=10)
        print("  [✓] Telegram sent!")
    except Exception as e:
        print(f"  [!] Telegram error: {e}")


def send_sms(message):
    """Send SMS via Twilio (optional — configure in .env)."""
    account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
    from_number = os.getenv("TWILIO_FROM_NUMBER", "")
    to_number = os.getenv("TWILIO_TO_NUMBER", "")

    if not all([account_sid, auth_token, from_number, to_number]):
        return  # SMS not configured, skip silently

    try:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
        resp = requests.post(url, auth=(account_sid, auth_token), data={
            "From": from_number,
            "To": to_number,
            "Body": message[:1600],  # SMS limit
        }, timeout=10)
        if resp.status_code == 201:
            print("  [✓] SMS sent!")
        else:
            print(f"  [!] SMS error: {resp.text[:100]}")
    except Exception as e:
        print(f"  [!] SMS error: {e}")


def run_car_scanner():
    """Main car scanning function."""
    print(f"\n{'='*60}")
    print(f"  🚗 Car Scanner - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Looking: Highlander Hybrid XLE+ | <100k mi | <$21k")
    print(f"  Area: 150mi from {ZIP_CODE}")
    print(f"{'='*60}\n")

    # Scrape all platforms
    print("  [1/5] Scanning platforms...\n")
    all_listings = []
    all_listings.extend(scrape_autotrader())
    all_listings.extend(scrape_cargurus())
    all_listings.extend(scrape_cars_com())
    all_listings.extend(scrape_craigslist())

    fb_url = scrape_facebook_marketplace()

    # Filter for correct trims
    filtered = []
    for l in all_listings:
        title_lower = l["title"].lower()
        # Must be Highlander Hybrid
        if "highlander" not in title_lower:
            continue
        # Accept XLE or better trims, or generic "highlander hybrid" listings
        is_good_trim = any(t.lower() in title_lower for t in TRIMS)
        is_generic = not any(bad in title_lower for bad in ["le ", " le,", " l ", "(le)"])
        if is_good_trim or is_generic:
            filtered.append(l)

    # Deduplicate & check for new listings
    seen = load_seen()
    new_listings = []
    for l in filtered:
        lid = listing_id(l)
        if lid not in seen:
            new_listings.append(l)
            seen.append(lid)

    save_seen(seen)

    print(f"\n  Total found: {len(filtered)} | New: {len(new_listings)}")

    # Notify
    if new_listings:
        msg = f"""🚗 NEW CAR ALERT! ({len(new_listings)} found)
{'═' * 40}
Search: Highlander Hybrid XLE+
Max: $21,000 | <100k miles | 150mi of 07452
"""
        for i, car in enumerate(new_listings, 1):
            msg += f"""
{'─' * 40}
#{i} {car['title']}
  💰 ${car['price']:,}
  📏 {car['mileage']:,} miles
  📍 {car['source']}
  🔗 {car['url']}
"""
        msg += f"""
{'─' * 40}
Also check Facebook Marketplace:
{fb_url}

{'═' * 40}
⏰ Next scan in 6 hours
"""
        send_car_telegram(msg)
        send_sms(f"🚗 {len(new_listings)} new Highlander Hybrid found! Check Telegram for details.")
        print(f"\n  ✅ Sent {len(new_listings)} new listing(s)")
    else:
        print("\n  No new listings since last scan")

    # Always send direct search links so user can manually check
    search_links = f"""
🔍 DIRECT SEARCH LINKS (check manually):

Autotrader:
https://www.autotrader.com/cars-for-sale/all-cars/toyota/highlander-hybrid/ramsey-nj-{ZIP_CODE}?searchRadius={RADIUS_MILES}&maxPrice={MAX_PRICE}&maxMileage={MAX_MILEAGE}

CarGurus:
https://www.cargurus.com/Cars/l-Used-Toyota-Highlander-Hybrid-d2089?zip={ZIP_CODE}&distance={RADIUS_MILES}&maxPrice={MAX_PRICE}&maxMileage={MAX_MILEAGE}

Cars.com:
https://www.cars.com/shopping/results/?keyword=highlander+hybrid&list_price_max={MAX_PRICE}&maximum_distance={RADIUS_MILES}&mileage_max={MAX_MILEAGE}&zip={ZIP_CODE}

Facebook Marketplace:
{fb_url}

Craigslist:
https://newjersey.craigslist.org/search/cta?query=toyota+highlander+hybrid&max_price={MAX_PRICE}&max_auto_miles={MAX_MILEAGE}&auto_title_status=1&search_distance={RADIUS_MILES}&postal={ZIP_CODE}
"""
    if not new_listings:
        send_car_telegram(f"🚗 Car scan complete — no new listings found.\n{search_links}")


if __name__ == "__main__":
    run_car_scanner()
