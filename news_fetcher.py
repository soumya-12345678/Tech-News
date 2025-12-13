import feedparser
import requests
import pandas as pd
from datetime import datetime
import re
import spacy
import time
from concurrent.futures import ThreadPoolExecutor
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# --------------------------------
# Global Configurations
# --------------------------------

# 1. Load AI Models (with error handling)
try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    print("⚠️ Warning: spaCy model 'en_core_web_sm' not found. Summarization will be basic.")
    print("👉 Run: python -m spacy download en_core_web_sm")
    nlp = None

try:
    sentiment_analyzer = SentimentIntensityAnalyzer()
except Exception:
    sentiment_analyzer = None

NEWS_API_KEY = "7f2a7b9c915d4a8eb8f33bb8a184e417"

# 2. Caching Configuration
CACHE_TIMEOUT = 900  # 15 minutes
_news_cache = {
    "data": pd.DataFrame(),
    "last_updated": 0
}

RSS_FEEDS = [
    # AI & Tech Industry
    "https://feeds.feedburner.com/TheHackersNews",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/ai/index.xml",
    "https://venturebeat.com/feed/",
    "https://www.zdnet.com/news/rss.xml",
    "https://feeds.arstechnica.com/arstechnica/technology-lab",

    # Developer & Software
    "https://dev.to/feed",
    "https://thenewstack.io/feed/",
    "https://www.infoq.com/feed/",
    "https://hackaday.com/blog/feed/",
    
    # Research
    "https://www.analyticsvidhya.com/blog/feed/",
    "https://spectrum.ieee.org/feed",
    "https://research.google/blog/feed/",
    "https://openai.com/blog/rss/",
    "https://deepmind.google/rss.xml",
    
    # Business & Startups
    "https://www.moneycontrol.com/rss/technology.xml",
    "https://gadgets360.com/rss/news",
    "https://www.livemint.com/rss/technology",
    "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms",
    "https://indianexpress.com/section/technology/feed/",
    "https://yourstory.com/feed",
    "https://inc42.com/feed/",
    "https://tech.economictimes.indiatimes.com/rss/topstories",
]

# -------------------------------
# Utility Functions
# -------------------------------

def clean_summary(text):
    """Remove HTML tags and whitespace."""
    if not text:
        return ""
    text = re.sub(r'<.*?>', '', text)
    return text.strip()

def is_english(text):
    """
    Checks if text is primarily English to filter out foreign languages.
    """
    if not text or len(text) < 10:
        return False
    
    # Count valid English characters (A-Z, numbers, punctuation)
    english_char_count = len(re.findall(r'[a-zA-Z0-9\s.,!?\'"()\-:;]', text))
    ratio = english_char_count / len(text)
    
    # Require at least 70% English characters
    return ratio > 0.70

def generate_contextual_summary(title, description):
    """Create a 1-2 sentence summary."""
    text = f"{title}. {description}"
    
    # Use spaCy if available
    if nlp:
        try:
            doc = nlp(text)
            sentences = [sent.text.strip() for sent in doc.sents if sent.text.strip()]
            if len(sentences) >= 2:
                return " ".join(sentences[:2])
            elif len(sentences) == 1:
                return sentences[0]
        except Exception:
            pass
            
    # Fallback if spaCy fails or isn't loaded
    return text.strip()[:200] + "..."

def is_relevant(text):
    """Filter for Tech/AI/Student/Business topics."""
    text = (text or "").lower()
    keywords = [
        "ai", "artificial intelligence", "machine learning", "chatgpt", "openai", "llm",
        "google", "microsoft", "apple", "amazon", "meta", "nvidia", "software", "cloud",
        "startup", "funding", "launch", "robotics", "data science", "developer", "api",
        "cybersecurity", "placement", "internship", "hiring", "job", "career", "tech",
        "gadget", "mobile", "processor", "chip", "semiconductor", "india", "bengaluru"
    ]
    return any(k in text for k in keywords)

def get_sentiment(text):
    """Return Sentiment Label."""
    if not sentiment_analyzer:
        return "Neutral"
        
    try:
        scores = sentiment_analyzer.polarity_scores(text or "")
        compound = scores.get("compound", 0.0)
        if compound >= 0.05: return "Positive"
        elif compound <= -0.05: return "Negative"
    except Exception:
        pass
    return "Neutral"

def extract_entities(text):
    """Extract top entities."""
    if not nlp:
        return []
        
    try:
        doc = nlp(text or "")
        ents = [e.text.strip() for e in doc.ents if e.label_ in {"ORG", "PRODUCT", "GPE", "PERSON"}]
        # Deduplicate while preserving order
        seen = set()
        return [x for x in ents if not (x in seen or seen.add(x))][:5]
    except Exception:
        return []

def is_student_related(text):
    """Check for student/career keywords."""
    text = (text or "").lower()
    keywords = [
        "placement", "internship", "hiring", "recruit", "scholarship", "bootcamp",
        "hackathon", "job opening", "fresher", "off-campus", "campus drive", "career",
        "university", "college", "student", "education", "learning"
    ]
    return any(k in text for k in keywords)

# -------------------------------
# Optimized Fetchers (Threaded)
# -------------------------------

def fetch_single_rss(feed_url):
    """Helper to fetch a single RSS feed."""
    articles = []
    try:
        feed = feedparser.parse(feed_url)
        if not feed.entries:
            return []
            
        source_title = feed.feed.get("title", "Tech News")
        
        # Limit to 5 articles per feed for speed
        for i, entry in enumerate(feed.entries):
            if i > 5: break
            
            title = entry.get("title", "")
            summary_raw = entry.get("summary", "") or entry.get("description", "")
            summary = clean_summary(summary_raw)
            full_text = f"{title} {summary}"

            # Filters
            if not is_english(full_text): continue
            if not is_relevant(full_text): continue
                
            # Processing
            context_summary = generate_contextual_summary(title, summary)
            sentiment = get_sentiment(context_summary)
            entities = extract_entities(context_summary)
            student_news = is_student_related(full_text)
            
            # Date Handling
            pub_date = entry.get("published", datetime.utcnow().isoformat())
            
            articles.append({
                "title": title,
                "summary": context_summary,
                "link": entry.get("link", "#"),
                "published": pub_date,
                "source": source_title,
                "sentiment": sentiment,
                "entities": ", ".join(entities),
                "is_student_news": student_news
            })
    except Exception:
        pass
    return articles

def fetch_rss_tech_parallel():
    """Fetch all RSS feeds in parallel."""
    all_articles = []
    # Using ThreadPool to fetch concurrently
    with ThreadPoolExecutor(max_workers=10) as executor:
        results = executor.map(fetch_single_rss, RSS_FEEDS)
        for res in results:
            all_articles.extend(res)
    return all_articles

def fetch_news_api_tech():
    """Fetch from NewsAPI."""
    urls = [
        f"https://newsapi.org/v2/top-headlines?category=technology&language=en&pageSize=30&apiKey={NEWS_API_KEY}",
        f"https://newsapi.org/v2/everything?q=(AI OR startup OR internship)&language=en&sortBy=publishedAt&pageSize=30&apiKey={NEWS_API_KEY}"
    ]
    
    all_articles = []
    for url in urls:
        try:
            resp = requests.get(url, timeout=5)
            data = resp.json()
            if "articles" not in data:
                continue
                
            for a in data["articles"]:
                title = a.get("title", "")
                desc = clean_summary(a.get("description", ""))
                full_text = f"{title} {desc}"
                
                if not is_english(full_text): continue

                context_summary = generate_contextual_summary(title, desc)
                sentiment = get_sentiment(context_summary)
                entities = extract_entities(context_summary)
                student_news = is_student_related(full_text)

                all_articles.append({
                    "title": title,
                    "summary": context_summary,
                    "link": a.get("url"),
                    "published": a.get("publishedAt"),
                    "source": a.get("source", {}).get("name", "NewsAPI"),
                    "sentiment": sentiment,
                    "entities": ", ".join(entities),
                    "is_student_news": student_news
                })
        except Exception:
            continue
    return all_articles

# --------------------------------------------------
# MAIN AGGREGATOR (WITH CACHING)
# --------------------------------------------------

def get_news(force_refresh=False):
    """
    Returns cached news if available.
    """
    global _news_cache
    
    current_time = time.time()
    is_cache_valid = (current_time - _news_cache["last_updated"]) < CACHE_TIMEOUT
    
    # Return cache if valid and not empty
    if is_cache_valid and not force_refresh and not _news_cache["data"].empty:
        print("⚡ Returning CACHED news (Fast Load)")
        return _news_cache["data"]

    print("⏳ Cache expired or empty. Fetching fresh news...")
    
    # 1. Fetch Parallel
    rss_data = fetch_rss_tech_parallel()
    api_data = fetch_news_api_tech()
    
    # 2. Combine
    all_data = rss_data + api_data
    df = pd.DataFrame(all_data)
    
    # 3. Process DataFrame
    if not df.empty:
        df.drop_duplicates(subset=["title"], inplace=True)
        
        # Safe Date Conversion
        df['published'] = pd.to_datetime(df['published'], errors='coerce', utc=True)
        df.dropna(subset=['published'], inplace=True)
        df.sort_values(by='published', ascending=False, inplace=True)
        
        _news_cache["data"] = df
        _news_cache["last_updated"] = current_time
        print(f"✅ News updated. Total articles: {len(df)}")
    else:
        print("⚠️ No news fetched.")

    return _news_cache["data"]