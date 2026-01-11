from playwright.sync_api import sync_playwright

# robust scrape_amazon with ASIN fallback
def scrape_amazon(query):
    from playwright.sync_api import sync_playwright
    url = f"https://www.amazon.in/s?k={query.replace(' ', '+')}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)   # set False for visual debug
            page = browser.new_page()
            page.goto(url, timeout=30000)
            page.wait_for_timeout(6000)

            products = []
            cards = page.query_selector_all("div.s-result-item[data-component-type='s-search-result']")

            for i, card in enumerate(cards[:8]):   # take first 8 to be safe
                try:
                    # Get data-asin (very reliable)
                    asin = card.get_attribute("data-asin")
                    # Try common title, price, rating selectors
                    title_elem = card.query_selector("h2 span") or card.query_selector("h2 a span")
                    price_elem = card.query_selector("span.a-price > span.a-offscreen")
                    rating_elem = card.query_selector("span.a-icon-alt")
                    img_elem = card.query_selector("img.s-image")  # Primary selector
                    if not img_elem:
                        img_elem = card.query_selector("div.s-product-image-container img")

                    # Try to find an anchor under the card and extract href in several ways
                    href = None
                    anchor = card.query_selector("h2 a") or card.query_selector("a.a-link-normal")
                    if anchor:
                        # try get_attribute first
                        href = anchor.get_attribute("href")
                        # fallback: evaluate JS to get resolved href property
                        if not href:
                            try:
                                href = anchor.evaluate("node => node.href")
                            except Exception:
                                href = None

                    # If still no href, try searching all anchors in card and pick the first with href
                    if not href:
                        anchors = card.query_selector_all("a")
                        for a in anchors:
                            try:
                                h = a.get_attribute("href")
                                if not h:
                                    h = a.evaluate("node => node.href")
                                if h:
                                    href = h
                                    break
                            except Exception:
                                continue

                    # If still no href, but we have ASIN, build canonical product URL
                    if not href and asin:
                        href = f"https://www.amazon.in/dp/{asin}"

                    # Normalize final URL (some hrefs are relative)
                    full_url = "N/A"
                    if href:
                        if href.startswith("/"):
                            full_url = f"https://www.amazon.in{href}"
                        elif href.startswith("http"):
                            full_url = href
                        else:
                            # last resort: prefix domain
                            full_url = f"https://www.amazon.in{href}"

                    # Text fields
                    title = title_elem.inner_text().strip() if title_elem else "N/A"
                    price = price_elem.inner_text().strip() if price_elem else "N/A"
                    rating = rating_elem.inner_text().strip() if rating_elem else "N/A"
                    img_url = img_elem.get_attribute("src") if img_elem else "N/A"
                    if img_url == "N/A":
                        print(f"[Debug] No image found for card {i}, trying data attributes...")
                        img_data = card.query_selector("img[data-image-source]")
                        img_url = img_data.get_attribute("data-image-source") if img_data else "N/A"
                    print(f"[Debug] Image URL for {title}: {img_url}")

                    print(f"[{i}] asin={asin} title={title!r} url={full_url}")
                    products.append({
                        "platform": "Amazon",
                        "title": title,
                        "price": price,
                        "rating": rating,
                        "url": full_url,
                        "img_url": img_url
                    })

                except Exception as inner:
                    print(f"Error parsing card {i}: {inner}")
                    continue

            browser.close()
            print("Scraped Amazon products:", products)
            return products

    except Exception as e:
        print("Amazon scrape error:", e)
        return []

def scrape_flipkart(query: str, headless: bool = False, max_results: int = 8):
    from playwright.sync_api import sync_playwright
    import random

    url = f"https://www.flipkart.com/search?q={query.replace(' ', '+')}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=headless)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800},
            )
            context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => false});"
                "window.chrome = window.chrome || {};"
            )
            page = context.new_page()
            page.goto(url, timeout=40000)
            page.wait_for_timeout(1500)

            # Close login popup if it appears
            try:
                page.locator("button._2KpZ6l._2doB4z").click(timeout=3000)
            except:
                pass

            # Ensure product links are present
            try:
                page.wait_for_selector("a[href*='/p/']", timeout=20000)
            except:
                for _ in range(5):
                    page.evaluate("window.scrollBy(0, 1000);")
                    page.wait_for_timeout(800)
                try:
                    page.wait_for_selector("a[href*='/p/']", timeout=8000)
                except:
                    print("Flipkart: no product links detected")
                    browser.close()
                    return []

            # Scroll more to load dynamic content
            for _ in range(8):
                page.evaluate(f"window.scrollBy(0, {random.randint(800, 1500)});")
                page.wait_for_timeout(random.randint(600, 1200))

            js = r"""(max_results) => {
                    const out = [];
                    const anchors = Array.from(document.querySelectorAll("a[href*='/p/']"));
                    const seen = new Set();
                    for (const a of anchors) {
                        const href = a.getAttribute('href') || '';
                        if (!href || seen.has(href)) continue;
                        seen.add(href);

                        const container = a.closest('div._1AtVbE') || a.closest('div._13oc-S') || a.closest('div._2kHMtA') || a;

                        // Title selectors
                        const titleSelectors = [
                            'div._4rR01T', // grid view
                            'a.s1Q9rs',    // list view small products
                            'div.KzDlHZ',
                            'div.IRpwTa',
                            'div._2WkVRV'
                        ];
                        let title = null;
                        for (const s of titleSelectors) {
                            const e = container.querySelector(s);
                            if (e && e.innerText.trim()) { title = e.innerText.trim(); break; }
                        }
                        if (!title) title = a.innerText.split('\\n')[0].trim() || 'N/A';

                        // Price selectors (multiple layouts)
                        // Price selectors (expanded + regex fallback)
                        let price = null;
                        const priceSelectors = [
                            'div._30jeq3',  // main price
                            'div.Nx9bqj',   // alt price
                            'div._25b18c',  // old variant
                            'div.yRaY8j',   // alt layout
                            'div.COxkcm'
                        ];
                        for (const s of priceSelectors) {
                            const e = container.querySelector(s);
                            if (e && e.innerText.trim()) { price = e.innerText.trim(); break; }
                        }
                        if (!price) {
                            const match = container.innerText.match(/₹\s?[\d,]+/);
                            if (match) price = match[0];
                        }
                        if (!price) price = 'N/A';

                        // Rating selectors (expanded)
                       // Rating selectors (expanded)
                       // Rating selectors (expanded with attribute check)
                        let rating = null;
                        const ratingSelectors = [
                            'div._3LWZlK',           // Standard star rating
                            'span._2_R_DZ span',     // Review count style
                            'span.tC0Z0A',           // Alternate style
                            'div.XQDdHH',            // Sometimes for newer layout
                            'span[class*="rating"]'  // Any span with 'rating' in class
                        ];

                        for (const s of ratingSelectors) {
                            const e = container.querySelector(s);
                            if (e) {
                                let val = e.innerText.trim() || e.getAttribute("aria-label") || "";
                                val = val.replace(/[^0-9.]/g, ""); // Keep only numbers & dot
                                if (val) { rating = val; break; }
                            }
                        }

                        if (!rating) rating = 'N/A';
                        // ------------------- IMAGE -------------------
                        let img = null;
                        const imgSelectors = [
                            'img._396cs4',   // grid view
                            'img._2r_T1I',   // alternate grid
                            'img[src*="http"]' // fallback
                        ];
                        for (const s of imgSelectors) {
                            const e = container.querySelector(s);
                            if (e) { 
                                img = e.getAttribute("src") || e.getAttribute("data-src"); 
                                break; 
                            }
                        }
                        if (!img) img = "N/A";
                        const fullUrl = href.startsWith('http') ? href : ('https://www.flipkart.com' + href);
                        out.push({ title: title, price: price, rating: rating, url: fullUrl, img_url: img });

                        if (out.length >= max_results) break;
                    }
                    return out;
                }"""

            items = page.evaluate(js, max_results)
            results = [{"platform": "Flipkart",
                        "title": it.get("title", "N/A"),
                        "price": it.get("price", "N/A"),
                        "rating": it.get("rating", "N/A"),
                        "url": it.get("url", "N/A"),
                        "img_url": it.get("img_url", "N/A")} for it in items]

            browser.close()
            return results

    except Exception as e:
        print("Flipkart scrape error:", e)
        return []

def scrape_ebay(query, max_results=8):
    from playwright.sync_api import sync_playwright
    import random

    url = f"https://www.ebay.com/sch/i.html?_nkw={query.replace(' ', '+')}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)  # Set to True later
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/115.0.0.0 Safari/537.36"
            )
            page = context.new_page()
            page.goto(url, timeout=40000)

            # Handle cookie/consent popup if it appears
            try:
                page.click("button:has-text('Accept')", timeout=3000)
            except:
                pass

            # Wait until products are visible
            page.wait_for_selector("li.s-item", timeout=10000)

            # Scroll to load more
            for _ in range(3):
                page.mouse.wheel(0, random.randint(800, 1200))
                page.wait_for_timeout(1000)

            products = []
            items = page.query_selector_all(".s-item")

            for item in items:
                title_elem = (
                    item.query_selector("h3.s-item__title") or
                    item.query_selector("div.s-item__title span") or
                    item.query_selector("span[role='heading']")
                )
                title = title_elem.inner_text().strip() if title_elem else "N/A"

                if not title or title.lower().startswith("shop on ebay"):
                    continue

                price_elem = item.query_selector(".s-item__price")
                rating_elem = item.query_selector(".x-star-rating span.clipped")
                link_elem = item.query_selector("a.s-item__link")
                img_elem = item.query_selector("img.s-item__image-img")
                img_elem = item.query_selector("img.s-item__image-img")
                img_url = "N/A"
                if img_elem:
                    img_url = (
                        img_elem.get_attribute("data-zoom-src")   # best quality
                        or img_elem.get_attribute("src")
                        or img_elem.get_attribute("data-src")
                        or img_elem.get_attribute("data-image-src")
                        or img_elem.get_attribute("srcset")
                        or "N/A"
                    )

                    # If srcset is used, pick the largest image
                    if img_url and " " in img_url:
                        # srcset has multiple sizes, take the last (largest)
                        img_url = img_url.split(",")[-1].split()[0]

                products.append({
                    "platform": "eBay",
                    "title": title,
                    "price": price_elem.inner_text().strip() if price_elem else "N/A",
                    "rating": rating_elem.inner_text().strip() if rating_elem else "N/A",
                    "url": link_elem.get_attribute("href") if link_elem else "N/A",
                    "img_url": img_url
                })

                if len(products) >= max_results:
                    break

            browser.close()
            print(f"Scraped total products: {len(products)}")
            return products
    except Exception as e:
        print("eBay scrape error:", e)
        return []
