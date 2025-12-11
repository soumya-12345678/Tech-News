from flask import Flask, render_template, request 
from news_fetcher import fetch_rss_tech, fetch_news_api_tech
import pandas as pd
from datetime import datetime, timedelta

app = Flask(__name__)

# Global cache to store news and the time it was fetched
CACHE = {"data": None, "timestamp": None}
CACHE_DURATION = timedelta(minutes=40)

def get_cached_news():
    """
    Returns cached news if valid, otherwise fetches fresh news,
    combines RSS and API data, and updates the cache.
    """
    now = datetime.now()
    
    # Check if cache exists and is fresh
    if CACHE["data"] is not None and CACHE["timestamp"] is not None:
        if now - CACHE["timestamp"] < CACHE_DURATION:
            print("✅ Returning cached news")
            return CACHE["data"]

    print("⏳ Fetching fresh news...")
    # Fetch data
    rss_df = fetch_rss_tech()
    api_df = fetch_news_api_tech()
    
    # Combine DataFrames
    dfs = []
    if not rss_df.empty:
        dfs.append(rss_df)
    if not api_df.empty:
        dfs.append(api_df)
    
    if dfs:
        combined_df = pd.concat(dfs, ignore_index=True)
        # Remove duplicates based on title
        combined_df.drop_duplicates(subset=['title'], keep='first', inplace=True)
        
        # Sort by date (newest first) - Ensure 'published' is datetime here for sorting
        if 'published' in combined_df.columns:
            combined_df['published'] = pd.to_datetime(combined_df['published'], errors='coerce')
            combined_df.sort_values(by='published', ascending=False, inplace=True)
    else:
        combined_df = pd.DataFrame()

    # Update Cache
    CACHE["data"] = combined_df
    CACHE["timestamp"] = now
    
    return combined_df

@app.route('/')
def home():
    # Get filters from URL parameters
    selected_filter = request.args.get("filter", "All")
    sentiment_filter = request.args.get("sentiment", "All")

    # Get data (cached or fresh)
    df = get_cached_news()
    
    # Working copy to avoid modifying the cached dataframe
    if not df.empty:
        combined_df = df.copy()
        
        # ✅ FIX: Explicitly convert to datetime before using .dt accessor
        if "published" in combined_df.columns:
            combined_df["published"] = pd.to_datetime(combined_df["published"], errors='coerce')
            combined_df["published"] = combined_df["published"].dt.strftime("%Y-%m-%d %H:%M")

        # 🔍 Keyword filter (search in summary + entities + title)
        if selected_filter != "All" and selected_filter.strip() != "":
            term = selected_filter.strip()
            mask = (
                combined_df["summary"].astype(str).str.contains(term, case=False, na=False) |
                combined_df["entities"].astype(str).str.contains(term, case=False, na=False) |
                combined_df["title"].astype(str).str.contains(term, case=False, na=False)
            )
            combined_df = combined_df[mask]

        # 😊 Sentiment filter
        if sentiment_filter != "All":
            combined_df = combined_df[combined_df["sentiment"] == sentiment_filter]

        news_items = combined_df.to_dict(orient="records")
    else:
        news_items = []

    return render_template(
        'index.html',
        news=news_items,
        selected_filter=selected_filter,
        sentiment_filter=sentiment_filter
    )

if __name__ == '__main__':
    app.run(debug=True, port=5000)