import feedparser
import requests
import pandas as pd
from datetime import datetime
import re
import spacy
from bs4 import BeautifulSoup  # ✅ Added for cleaner text extraction
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# --------------------------------
# Models loaded once (global)
# --------------------------------

# Load spaCy model safely
try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    print("⚠️  Spacy model 'en_core_web_sm' not found.")
    print("   Please run: python -m spacy download en_core_web_sm")
    nlp = None 

# Load VADER sentiment analyzer once
sentiment_analyzer = SentimentIntensityAnalyzer()

NEWS_API_KEY = "7f2a7b9c915d4a8eb8f33bb8a184e417" 

RSS_FEEDS = [
    "https://feeds.feedburner.com/TheHackersNews",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/ai/index.xml",
    "https://venturebeat.com/feed/",
    "https://www.zdnet.com/news/rss.xml",
    "https://feeds.arstechnica.com/arstechnica/technology-lab",
    "https://dev.to/feed",
    "https://thenewstack.io/feed/",
    "https://www.infoq.com/feed/",
    "https://hackaday.com/blog/feed/",
    "https://opensource.com/feed",
    "https://www.analyticsvidhya.com/blog/feed/",
    "https://spectrum.ieee.org/feed",
    "https://research.google/blog/feed/",
    "https://openai.com/blog/rss/",
    "https://deepmind.google/rss.xml",
    "https://ai.googleblog.com/feeds/posts/default",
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
    """
    Remove HTML tags and whitespace using BeautifulSoup.
    This is much better than regex for removing <div>, <img>, etc.
    """
    if not text:
        return ""
    try:
        soup = BeautifulSoup(text, "html.parser")
        return soup.get_text(separator=" ").strip()
    except Exception:
        return re.sub(r'<.*?>', '', text).strip()

def generate_contextual_summary(title, description, max_chars=280):
    """
    Generate a concise summary suitable for a card.
    1. Combines title + description.
    2. Cleans HTML.
    3. Uses Spacy to extract sentences.
    4. Cuts off at `max_chars` to keep it brief.
    """
    # Clean inputs first
    clean_desc = clean_summary(description)
    text = f"{title}. {clean_desc}"
    
    # Fallback if Spacy isn't loaded
    if not nlp:
        return (text[:max_chars] + "...") if len(text) > max_chars else text

    doc = nlp(text)
    sentences = [sent.text.strip() for sent in doc.sents]
    
    final_summary = ""
    current_len = 0
    
    for sent in sentences:
        # Check if adding this sentence exceeds the limit
        if current_len + len(sent) <= max_chars:
            final_summary += sent + " "
            current_len += len(sent)
        else:
            # If we haven't added anything yet, just take the substring
            if current_len == 0:
                final_summary = sent[:max_chars] + "..."
            break
            
    return final_summary.strip()

def is_relevant(text):
    """Check if an article is relevant to AI, tech, or startups."""
    text = (text or "").lower()
    keywords = [
        # Core AI & ML
        "ai", "artificial intelligence", "machine learning", "deep learning", "neural network",
        "generative ai", "genai", "llm", "nlp", "computer vision", "robotics", "automation",
        # Models
        "chatgpt", "openai", "gemini", "claude", "copilot", "llama", "mistral",
        # Big Tech
        "microsoft", "google", "aws", "nvidia", "meta", "apple", "amazon", "tesla", 
        "intel", "amd", "ibm", "oracle", "anthropic",
        # Software & Cloud
        "software", "update", "release", "version", "cloud", "saas", "api", "open source",
        "cybersecurity", "data science", "developer", "platform",
        # Business
        "startup", "launch", "tech company", "product", "funding", "acquisition", 
        "venture capital", "unicorn",
        # India
        "india", "indian", "bangalore", "bengaluru", "hyderabad", "gurgaon", "pune", 
        "mumbai", "chennai", "delhi"
    ]
    # At least one keyword must match
    return any(k in text for k in keywords)

def get_sentiment(text):
    text = (text or "").strip()
    if not text:
        return "Neutral", 0.0

    scores = sentiment_analyzer.polarity_scores(text)
    compound = scores["compound"]

    if compound >= 0.05:
        label = "Positive"
    elif compound <= -0.05:
        label = "Negative"
    else:
        label = "Neutral"

    return label, compound

def extract_entities(text, limit=5):
    text = (text or "").strip()
    if not text or not nlp:
        return []

    doc = nlp(text)
    ents = [
        ent.text.strip()
        for ent in doc.ents
        if ent.label_ in {"ORG", "PRODUCT", "GPE", "PERSON"}
    ]

    unique_ents = []
    for e in ents:
        if e not in unique_ents:
            unique_ents.append(e)
        if len(unique_ents) >= limit:
            break

    return unique_ents

# -------------------------------
# RSS Fetcher
# -------------------------------

def fetch_rss_tech():
    all_articles = []
    for feed_url in RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)
            source_title = getattr(feed, "feed", {}).get("title", "RSS Feed")

            for entry in feed.entries:
                title = entry.get("title", "")
                raw_summary = entry.get("summary", "")
                text = (title + " " + raw_summary).lower()

                if is_relevant(text):
                    # ✅ GENERATE BRIEF SUMMARY HERE
                    contextual_summary = generate_contextual_summary(title, raw_summary)
                    
                    sent_label, sent_score = get_sentiment(contextual_summary)
                    entities = extract_entities(contextual_summary)

                    all_articles.append({
                        "title": title,
                        "summary": contextual_summary,
                        "link": entry.get("link", ""),
                        "published": entry.get("published", datetime.utcnow().isoformat()),
                        "source": source_title,
                        "sentiment": sent_label,
                        "sentiment_score": sent_score,
                        "entities": ", ".join(entities),
                    })
        except Exception as e:
            print(f"Error fetching RSS {feed_url}: {e}")
            continue

    df = pd.DataFrame(all_articles)
    return df

# -------------------------------
# NewsAPI Fetcher
# -------------------------------

def fetch_news_api_tech():
    urls = [
        f"https://newsapi.org/v2/everything?q=(AI OR artificial+intelligence OR ChatGPT OR OpenAI OR DeepMind OR startup+funding OR tech+innovation OR cloud+computing)&language=en&sortBy=publishedAt&pageSize=50&apiKey={NEWS_API_KEY}",
        f"https://newsapi.org/v2/top-headlines?category=technology&language=en&country=in&apiKey={NEWS_API_KEY}",
        f"https://newsapi.org/v2/everything?q=(software+update OR developer+tools OR data+science OR SaaS+platform)&language=en&sortBy=publishedAt&pageSize=50&apiKey={NEWS_API_KEY}",
    ]

    all_articles = []
    for url in urls:
        try:
            response = requests.get(url)
            data = response.json()
            articles = data.get("articles", [])
            
            if data.get("status") == "error":
                print(f"NewsAPI Error: {data.get('message')}")
                continue

            for a in articles:
                title = a.get("title", "")
                raw_desc = a.get("description", "") or ""
                text = (title + " " + raw_desc).lower()

                if is_relevant(text):
                    # ✅ GENERATE BRIEF SUMMARY HERE
                    contextual_summary = generate_contextual_summary(title, raw_desc)
                    
                    sent_label, sent_score = get_sentiment(contextual_summary)
                    entities = extract_entities(contextual_summary)

                    all_articles.append({
                        "title": title,
                        "summary": contextual_summary,
                        "link": a.get("url"),
                        "published": a.get("publishedAt", datetime.utcnow().isoformat()),
                        "source": a.get("source", {}).get("name", ""),
                        "sentiment": sent_label,
                        "sentiment_score": sent_score,
                        "entities": ", ".join(entities),
                    })
        except Exception as e:
            print("Error fetching API:", e)
            continue

    df = pd.DataFrame(all_articles)
    return df