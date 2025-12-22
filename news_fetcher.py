import feedparser
import requests
import pandas as pd
from datetime import datetime, timedelta
import re
import spacy
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
import concurrent.futures 

# --- CONFIGURATION ---
try:
    nlp = spacy.load("en_core_web_sm")
except:
    print("⚠️ Warning: spaCy model not found. Run: python -m spacy download en_core_web_sm")
    nlp = None

sentiment_analyzer = SentimentIntensityAnalyzer()
NEWS_API_KEY = "7f2a7b9c915d4a8eb8f33bb8a184e417"

# --- CACHE STORAGE ---
# Stores news here so we don't have to download it every single time
_NEWS_CACHE = None
_LAST_UPDATE = datetime.min
CACHE_DURATION_MINUTES = 10 

RSS_FEEDS = [
    "https://feeds.feedburner.com/TheHackersNews",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/ai/index.xml",
    "https://venturebeat.com/feed/",
    "https://www.zdnet.com/news/rss.xml",
    "https://feeds.arstechnica.com/arstechnica/technology-lab",
    "https://dev.to/feed",
    "https://thenewstack.io/feed/",
    "https://hackaday.com/blog/feed/",
    "https://openai.com/blog/rss/",
    "https://deepmind.google/rss.xml",
    "https://gadgets360.com/rss/news",
    "https://www.livemint.com/rss/technology",
    "https://indianexpress.com/section/technology/feed/",
    "https://yourstory.com/feed",
    "https://inc42.com/feed/",
]

# --- UTILITY FUNCTIONS ---

def is_english(text):
    if not text or len(text) < 10: return False
    try:
        # Fast math check: If >85% characters are standard ASCII, it's English
        ascii_count = sum(1 for c in text if ord(c) < 128)
        return (ascii_count / len(text)) > 0.85
    except:
        return False

def clean_summary(text):
    return re.sub(r'<.*?>', '', text or "").strip()

def generate_contextual_summary(title, description):
    text = f"{title}. {description}"
    if nlp:
        try:
            doc = nlp(text)
            sentences = [sent.text.strip() for sent in doc.sents]
            return " ".join(sentences[:2]) if len(sentences) >= 2 else sentences[0]
        except:
            pass
    return text[:200] + "..."

def get_sentiment(text):
    scores = sentiment_analyzer.polarity_scores(text or "")
    compound = scores.get("compound", 0.0)
    if compound >= 0.05: return "Positive"
    elif compound <= -0.05: return "Negative"
    return "Neutral"

def extract_entities(text):
    if not nlp: return ""
    try:
        doc = nlp(text or "")
        ents = [e.text.strip() for e in doc.ents if e.label_ in {"ORG", "PRODUCT", "GPE", "PERSON"}]
        return ", ".join(list(set(ents))[:4]) # Return string, not list
    except:
        return ""

def is_student_related(text):
    keywords = ["placement", "internship", "hiring", "recruit", "scholarship", "hackathon", "job", "career", "student", "campus", "fresher", "off-campus"]
    return any(k in text.lower() for k in keywords)

# --- PARALLEL FETCHING ---

def fetch_single_rss(url):
    articles = []
    try:
        # Timeout ensures one bad site doesn't freeze the app
        feed = feedparser.parse(url) 
        for entry in feed.entries[:4]: # Limit to 4 per site for speed
            title = entry.get("title", "")
            summary = clean_summary(entry.get("summary", "") or entry.get("description", ""))
            full_text = f"{title} {summary}"

            if not is_english(full_text): continue

            pub_date = entry.get("published", datetime.utcnow().isoformat())
            
            articles.append({
                "title": title,
                "summary": generate_contextual_summary(title, summary),
                "link": entry.get("link", "#"),
                "published": pub_date,
                "source": feed.feed.get("title", "RSS Source"),
                "sentiment": get_sentiment(full_text),
                "entities": extract_entities(full_text),
                "is_student_news": is_student_related(full_text)
            })
    except:
        pass
    return articles

def fetch_news_api():
    articles = []
    api_url = f"https://newsapi.org/v2/top-headlines?category=technology&language=en&pageSize=20&apiKey={NEWS_API_KEY}"
    try:
        response = requests.get(api_url, timeout=3)
        if response.status_code == 200:
            data = response.json()
            for a in data.get("articles", []):
                title = a.get("title", "")
                desc = clean_summary(a.get("description", ""))
                full_text = f"{title} {desc}"

                if not is_english(full_text): continue

                articles.append({
                    "title": title,
                    "summary": generate_contextual_summary(title, desc),
                    "link": a.get("url"),
                    "published": a.get("publishedAt"),
                    "source": a.get("source", {}).get("name", "NewsAPI"),
                    "sentiment": get_sentiment(full_text),
                    "entities": extract_entities(full_text),
                    "is_student_news": is_student_related(full_text)
                })
    except:
        pass
    return articles

# --- MAIN EXPORT FUNCTION ---

def get_news():
    global _NEWS_CACHE, _LAST_UPDATE
    
    # 1. CHECK CACHE (Instant Return)
    if _NEWS_CACHE is not None:
        if datetime.now() - _LAST_UPDATE < timedelta(minutes=CACHE_DURATION_MINUTES):
            print("🚀 Serving cached news (Instant)")
            return _NEWS_CACHE

    print("🔄 Fetching fresh news (Parallel)...")
    all_articles = []

    # 2. RUN PARALLEL TASKS
    with concurrent.futures.ThreadPoolExecutor() as executor:
        future_api = executor.submit(fetch_news_api)
        future_rss = [executor.submit(fetch_single_rss, url) for url in RSS_FEEDS]
        
        for future in concurrent.futures.as_completed(future_rss):
            all_articles.extend(future.result())
        
        all_articles.extend(future_api.result())

    # 3. CLEAN UP & CONVERT TO LIST
    if not all_articles: return []

    df = pd.DataFrame(all_articles)
    df.drop_duplicates(subset=["title"], inplace=True)
    df["published"] = pd.to_datetime(df["published"], errors="coerce", utc=True)
    df.dropna(subset=["published"], inplace=True)
    df.sort_values(by="published", ascending=False, inplace=True)
    
    # Convert to List of Dicts (Fixes "Ambiguous Truth" error)
    news_list = df.to_dict('records')
    
    _NEWS_CACHE = news_list
    _LAST_UPDATE = datetime.now()
    
    return news_list