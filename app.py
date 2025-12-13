from flask import Flask, render_template, request
from news_fetcher import fetch_rss_tech, fetch_news_api_tech
import pandas as pd
from datetime import datetime, timedelta

app = Flask(__name__)

# In-memory cache
CACHE = {"data": None, "timestamp": None}
CACHE_DURATION = timedelta(minutes=40)  # cache time


def get_cached_news():
    global CACHE
    now = datetime.utcnow()

    if (
        CACHE["data"] is not None
        and isinstance(CACHE["data"], pd.DataFrame)
        and not CACHE["data"].empty
        and CACHE["timestamp"] is not None
        and now - CACHE["timestamp"] < CACHE_DURATION
    ):
        print("Using cached news data.")
        return CACHE["data"]

    print("Fetching fresh news...")
    try:
        rss_df = fetch_rss_tech()
    except Exception as e:
        print("Error fetching RSS:", e)
        rss_df = pd.DataFrame()

    try:
        api_df = fetch_news_api_tech()
    except Exception as e:
        print("Error fetching NewsAPI:", e)
        api_df = pd.DataFrame()

    # Concatenate safely
    frames = []
    if isinstance(rss_df, pd.DataFrame) and not rss_df.empty:
        frames.append(rss_df)
    if isinstance(api_df, pd.DataFrame) and not api_df.empty:
        frames.append(api_df)

    if frames:
        combined_df = pd.concat(frames, ignore_index=True, sort=False)
    else:
        combined_df = pd.DataFrame()

    if not combined_df.empty:
        # Ensure columns exist
        if "title" in combined_df.columns:
            combined_df = combined_df.drop_duplicates(subset="title", keep="first")

        # Try convert published
        if "published" in combined_df.columns:
            combined_df['published'] = pd.to_datetime(combined_df['published'], errors='coerce')
            combined_df = combined_df.dropna(subset=['published'])
            combined_df = combined_df.sort_values(by='published', ascending=False)

    # Save to cache
    CACHE["data"] = combined_df
    CACHE["timestamp"] = now

    return combined_df


@app.route('/')
def home():
    selected_filter = request.args.get("filter", "All")
    sentiment_filter = request.args.get("sentiment", "All")

    combined_df = get_cached_news()

    if combined_df is None or combined_df.empty:
        news_items = []
    else:
        df = combined_df.copy()

        # Normalize sentiment column if present
        if "sentiment" in df.columns:
            df["sentiment"] = df["sentiment"].astype(str).str.strip().str.capitalize()

        # Keyword/entity filter (search both summary and entities)
        if selected_filter and selected_filter != "All":
            mask = (
                df["summary"].astype(str).str.contains(selected_filter, case=False, na=False) |
                df["entities"].astype(str).str.contains(selected_filter, case=False, na=False)
            )
            df = df[mask]

        # Sentiment filter
        if sentiment_filter and sentiment_filter != "All":
            sentiment_value = sentiment_filter.strip().capitalize()
            df = df[df["sentiment"] == sentiment_value]

        # Format published for display
        if "published" in df.columns and pd.api.types.is_datetime64_any_dtype(df["published"]):
            df["published"] = df["published"].dt.strftime("%Y-%m-%d %H:%M")

        news_items = df.to_dict(orient="records")

    return render_template('index.html',
                           news=news_items,
                           selected_filter=selected_filter,
                           sentiment_filter=sentiment_filter)


@app.route('/students')
def students():
    # Student-specific feed with same filter options
    selected_filter = request.args.get("filter", "All")
    sentiment_filter = request.args.get("sentiment", "All")

    combined_df = get_cached_news()

    if combined_df is None or combined_df.empty:
        news_items = []
    else:
        df = combined_df.copy()

        # Normalize sentiment
        if "sentiment" in df.columns:
            df["sentiment"] = df["sentiment"].astype(str).str.strip().str.capitalize()

        # Filter only student related
        if "is_student_news" in df.columns:
            df = df[df["is_student_news"] == True]
        else:
            # if flag missing, attempt keyword filter fallback
            df = df.copy()

        # Keyword/entity filter (on top of student filter)
        if selected_filter and selected_filter != "All":
            mask = (
                df["summary"].astype(str).str.contains(selected_filter, case=False, na=False) |
                df["entities"].astype(str).str.contains(selected_filter, case=False, na=False)
            )
            df = df[mask]

        # Sentiment filter
        if sentiment_filter and sentiment_filter != "All":
            sentiment_value = sentiment_filter.strip().capitalize()
            df = df[df["sentiment"] == sentiment_value]

        # Format published for display
        if "published" in df.columns and pd.api.types.is_datetime64_any_dtype(df["published"]):
            df["published"] = df["published"].dt.strftime("%Y-%m-%d %H:%M")

        news_items = df.to_dict(orient="records")

    return render_template('index.html',
                           news=news_items,
                           selected_filter=selected_filter,
                           sentiment_filter=sentiment_filter)


if __name__ == '__main__':
    app.run(debug=True)
