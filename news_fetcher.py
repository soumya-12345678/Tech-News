import feedparser
import requests
import pandas as pd
from datetime import datetime
import re
import spacy

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# --------------------------------
# Models loaded once (global)
# --------------------------------

# Load spaCy model once
nlp = spacy.load("en_core_web_sm")

# Load VADER sentiment analyzer once
sentiment_analyzer = SentimentIntensityAnalyzer()

NEWS_API_KEY = "7f2a7b9c915d4a8eb8f33bb8a184e417"  # replace with your key (or keep for testing)

RSS_FEEDS = [
    # AI & Tech Industry
    "https://feeds.feedburner.com/TheHackersNews",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/ai/index.xml",
    "https://venturebeat.com/feed/",
    "https://www.zdnet.com/news/rss.xml",
    "https://feeds.arstechnica.com/arstechnica/technology-lab",

    # Developer & Software Engineering
    "https://dev.to/feed",
    "https://thenewstack.io/feed/",
    "https://www.infoq.com/feed/",
    "https://hackaday.com/blog/feed/",
    "https://opensource.com/feed",

    # AI Research & Innovation
    "https://www.analyticsvidhya.com/blog/feed/",
    "https://spectrum.ieee.org/feed",
    "https://research.google/blog/feed/",
    "https://openai.com/blog/rss/",
    "https://deepmind.google/rss.xml",
    "https://ai.googleblog.com/feeds/posts/default",

    # Indian & Global Tech Business
    "https://www.moneycontrol.com/rss/technology.xml",
    "https://gadgets360.com/rss/news",
    "https://www.livemint.com/rss/technology",
    "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms",
    "https://indianexpress.com/section/technology/feed/",

    # Startups & Funding
    "https://yourstory.com/feed",
    "https://inc42.com/feed/",
    "https://tech.economictimes.indiatimes.com/rss/topstories",
]


# -------------------------------
# Utility Functions
# -------------------------------

def clean_summary(text):
    """Remove HTML tags and whitespace from summaries."""
    return re.sub(r'<.*?>', '', text or "").strip()


def generate_contextual_summary(title, description):
    """Use spaCy sentence segmentation to create a short summary (1-2 sentences)."""
    text = f"{title}. {description}"
    try:
        doc = nlp(text)
        sentences = [sent.text.strip() for sent in doc.sents if sent.text.strip()]
        if len(sentences) >= 2:
            return " ".join(sentences[:2])
        elif len(sentences) == 1:
            return sentences[0]
    except Exception:
        # fallback: simple concatenation
        pass
    return text.strip()


def is_relevant(text):
    """Check if an article is relevant to AI, tech, or startups."""
    text = (text or "").lower()
    keywords = [
    # Core AI & ML
    "ai", "artificial intelligence", "machine learning", "deep learning", "neural network",
    "generative ai", "genai", "llm", "nlp", "computer vision", "robotics", "automation",

    # Models & Assistants
    "chatgpt", "openai", "gemini", "claude", "copilot", "llama", "mistral", "grok",
    
    # Big Tech & Companies
    "microsoft", "google", "aws", "nvidia", "meta", "apple", "amazon", "tesla", 
    "intel", "amd", "ibm", "oracle", "anthropic", "hugging face",

    # Software & Cloud
    "software", "update", "release", "version", "cloud", "saas", "api", "open source",
    "cybersecurity", "data science", "developer", "platform",

    # Business & Startups
    "startup", "launch", "tech company", "product", "funding", "acquisition", 
    "venture capital", "unicorn", "investment",

    # Locations (India focused)
    "india", "indian", "bangalore", "bengaluru", "hyderabad", "gurgaon", "pune", 
    "mumbai", "chennai", "delhi"
]
    score = sum(1 for k in keywords if k in text)
    return score >= 2


def get_sentiment(text):
    """
    Use VADER to get sentiment label + score.
    Returns: (label, score)
    label ∈ {"Positive", "Negative", "Neutral"}
    """
    text = (text or "").strip()
    if not text:
        return "Neutral", 0.0

    scores = sentiment_analyzer.polarity_scores(text)
    compound = scores.get("compound", 0.0)

    if compound >= 0.05:
        label = "Positive"
    elif compound <= -0.05:
        label = "Negative"
    else:
        label = "Neutral"

    return label, compound


def extract_entities(text, limit=5):
    """
    Extract key entities (ORG, PRODUCT, GPE, PERSON) using spaCy.
    Returns a list of unique entity strings.
    """
    text = (text or "").strip()
    if not text:
        return []

    doc = nlp(text)
    ents = [
        ent.text.strip()
        for ent in doc.ents
        if ent.label_ in {"ORG", "PRODUCT", "GPE", "PERSON"}
    ]

    unique_ents = []
    for e in ents:
        if e and e not in unique_ents:
            unique_ents.append(e)
        if len(unique_ents) >= limit:
            break

    return unique_ents


def is_student_related(text):
    """
    Return True if the article text/title/summary is likely relevant to students
    (placements, hiring, internships, scholarships, campus news, student startups, training).
    """
    if not text:
        return False

    text = text.lower()

    keywords = [
        "placement", "placements", "placement drive", "hire", "hiring", "hired",
        "recruit", "recruitment", "campus", "internship", "internships", "intern",
        "scholarship", "scholarships", "fellowship", "job", "jobs", "career",
        "training", "bootcamp", "startup", "student", "students", "campus placement",
        "placement season", "off-campus", "on-campus", "placement cell", "placements 202"
    ]

    return any(k in text for k in keywords)


# -------------------------------
# RSS Fetcher
# -------------------------------

def fetch_rss_tech():
    all_articles = []
    for feed_url in RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)
        except Exception:
            continue

        # Some feeds may not have "feed" attribute properly set
        source_title = ""
        try:
            source_title = feed.feed.get("title", "") if hasattr(feed, "feed") else ""
        except Exception:
            source_title = ""

        for entry in getattr(feed, "entries", []):
            title = entry.get("title", "") or ""
            summary_raw = entry.get("summary", "") or entry.get("description", "") or ""
            summary = clean_summary(summary_raw)
            text_for_check = f"{title} {summary}".lower()

            if is_relevant(text_for_check):
                contextual_summary = generate_contextual_summary(title, summary)

                # AI: sentiment and entities
                sent_label, sent_score = get_sentiment(contextual_summary)
                entities = extract_entities(contextual_summary)

                # Student flag
                is_student = is_student_related(title + " " + contextual_summary + " " + " ".join(entities))

                all_articles.append({
                    "title": title,
                    "summary": contextual_summary,
                    "link": entry.get("link", ""),
                    "published": entry.get("published", datetime.utcnow().isoformat()),
                    "source": source_title or feed_url,
                    "sentiment": sent_label,
                    "sentiment_score": sent_score,
                    "entities": ", ".join(entities),
                    "is_student_news": is_student,
                })

    df = pd.DataFrame(all_articles)
    if not df.empty:
        df['published'] = pd.to_datetime(df['published'], errors='coerce')
        df = df.dropna(subset=['published'])
        df = df.sort_values(by='published', ascending=False)
    return df


# -------------------------------
# NewsAPI Fetcher
# -------------------------------

def fetch_news_api_tech():
    urls = [
        f"https://newsapi.org/v2/everything?q=(AI OR artificial+intelligence OR ChatGPT OR OpenAI OR DeepMind OR startup+funding OR tech+innovation OR cloud+computing)&language=en&sortBy=publishedAt&pageSize=50&apiKey={NEWS_API_KEY}",
        f"https://newsapi.org/v2/top-headlines?category=technology&language=en&country=in&apiKey={NEWS_API_KEY}",
        f"https://newsapi.org/v2/everything?q=(software+update OR developer+tools OR data+science OR SaaS+platform)&language=en&sortBy=publishedAt&pageSize=50&apiKey={NEWS_API_KEY}",
        f"https://newsapi.org/v2/everything?q=(India+AI OR Indian+startup OR Bengaluru+AI OR Hyderabad+tech OR TCS+software OR Infosys+AI OR Wipro+cloud OR Tech+Mahindra)&language=en&sortBy=publishedAt&pageSize=50&apiKey={NEWS_API_KEY}",
    ]

    all_articles = []
    for url in urls:
        try:
            response = requests.get(url, timeout=10)
            data = response.json()
            articles = data.get("articles", [])
        except Exception:
            continue

        for a in articles:
            title = a.get("title", "") or ""
            desc = clean_summary(a.get("description", "") or "")
            text_for_check = f"{title} {desc}".lower()

            if is_relevant(text_for_check):
                contextual_summary = generate_contextual_summary(title, desc)

                # AI: sentiment and entities
                sent_label, sent_score = get_sentiment(contextual_summary)
                entities = extract_entities(contextual_summary)

                # Student flag
                is_student = is_student_related(title + " " + contextual_summary + " " + " ".join(entities))

                all_articles.append({
                    "title": title,
                    "summary": contextual_summary,
                    "link": a.get("url"),
                    "published": a.get("publishedAt", datetime.utcnow().isoformat()),
                    "source": a.get("source", {}).get("name", ""),
                    "sentiment": sent_label,
                    "sentiment_score": sent_score,
                    "entities": ", ".join(entities),
                    "is_student_news": is_student,
                })

    df = pd.DataFrame(all_articles)
    if not df.empty:
        df['published'] = pd.to_datetime(df['published'], errors='coerce')
        df = df.dropna(subset=['published'])
        df = df.sort_values(by='published', ascending=False)
    return df
