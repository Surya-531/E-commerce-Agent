#  app.py
from flask import Flask, render_template, request
from scrapers import scrape_amazon, scrape_flipkart, scrape_ebay
import markdown
import os
import google.generativeai as genai
from dotenv import load_dotenv
load_dotenv()

# ------- Configure Gemini -------
api_key = os.getenv("GEMINI_API_KEY") # Safely load the key
if not api_key:
    raise ValueError("Gemini API key not found. Please set the GEMINI_API_KEY environment variable.")
genai.configure(api_key=api_key)

generation_config = {
    "temperature": 1,
    "top_p": 0.95,
    "top_k": 40,
    "max_output_tokens": 2048,
    "response_mime_type": "text/plain",
}

model_ai = genai.GenerativeModel(
    model_name="gemini-1.5-flash",
    generation_config=generation_config,
)

# ---------- Flask -------------
app = Flask(__name__)

# app.py (updated section)

def analyze_with_gemini(items_list):
    # Filter out incomplete items (e.g., "N/A" price/rating)
    filtered_items = [item for item in items_list if item['price'] != "N/A" and item['rating'] != "N/A"]
    if not filtered_items:
        return "No valid products with price and rating available for comparison."

    text = """
Analyze the following product listings from e-commerce platforms. Provide a comprehensive recommendation in markdown format, including:

1. **Top Recommendations**: Select the top 3 best options overall, considering a balance of lowest price and highest rating. For each, explain why (e.g., best value, highest rated, standout features).

2. **Detailed Comparison**: Compare key aspects like price range, ratings, and features inferred from titles (e.g., ingredients, benefits like anti-dandruff or hydration).

3. **Pros and Cons**: For each top recommendation, list 2-3 pros and cons based on the title and data (infer logically, e.g., "Pros: Natural ingredients; Cons: Higher price").

4. **Additional Useful Information**:
   - Average price across all valid listings.
   - Highest and lowest ratings.
   - Common themes or features (e.g., "Many shampoos focus on hair repair and natural oils").
   - Any suggestions, like "Consider checking reviews for scent preferences" or "Look for deals on bundles".

Be objective, use the data provided, and prioritize user value.

Product Listings:
"""
    for i, it in enumerate(filtered_items, start=1):
        text += f"{i}. {it['platform']} - {it['title']} - Price: {it['price']} - Rating: {it['rating']} - URL: {it['url']}\n"

    chat = model_ai.start_chat(history=[])
    response = chat.send_message(text)
    return response.text

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        query     = request.form.get("query")
        platforms = request.form.getlist("platforms")

        results = []
        if "Amazon" in platforms:
            results += scrape_amazon(query)
        if "Flipkart" in platforms:
            results += scrape_flipkart(query)
        if "eBay" in platforms:
            results += scrape_ebay(query)

        print("Scraped total products:", len(results))
        for r in results:
            print(r)

        decision = analyze_with_gemini(results) if results else "No products fetched."
        html_decision = markdown.markdown(decision, extensions=["tables", "fenced_code"])
        return render_template(
            "index.html",
            query=query,
            platforms=["Amazon", "Flipkart", "eBay"],
            selected=platforms,
            response=results,
            decision=html_decision
        )

    return render_template(
        "index.html",
        query="",
        platforms=["Amazon", "Flipkart", "eBay"],
        selected=[],
        response=None,
        decision=None
    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
