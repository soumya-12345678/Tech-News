from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    login_required,
    logout_user,
    current_user,
)
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from collections import Counter
import random

# Import your existing news fetcher
from news_fetcher import get_news

# -------------------------------------------------
# App & Config
# -------------------------------------------------

app = Flask(__name__)
app.config["SECRET_KEY"] = "tech-era-secret-key-change-this-in-prod"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///tech_era.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "error"

# -------------------------------------------------
# Database Models
# -------------------------------------------------

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

class ReadingHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    article_title = db.Column(db.String(500))
    article_url = db.Column(db.String(500))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

# -------------------------------------------------
# Login manager
# -------------------------------------------------

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Initialize DB
with app.app_context():
    db.create_all()

# -------------------------------------------------
# Helper Logic (AI & Stats)
# -------------------------------------------------

def get_trending_topics(news_df):
    """Extract top 5 recurring entities from news"""
    if news_df.empty:
        return []
    all_entities = []
    if 'entities' in news_df.columns:
        for ents in news_df['entities'].dropna():
            if ents:
                clean_ents = [e.strip() for e in ents.split(',') if e.strip()]
                all_entities.extend(clean_ents)
    return [topic[0] for topic in Counter(all_entities).most_common(5)]

def get_recommendations(user_id, news_df):
    """
    Smart Recommendations:
    1. If user has history -> Recommend based on keywords.
    2. If no history -> Recommend random 'Trending' news (Fallback).
    """
    if news_df.empty:
        return []

    # 1. Get recent reading history
    history = ReadingHistory.query.filter_by(user_id=user_id)\
        .order_by(ReadingHistory.timestamp.desc()).limit(15).all()
    
    # --- FALLBACK: If no history, return random articles ---
    if not history:
        # Return 3 random articles as "Starter Recommendations"
        return news_df.sample(n=min(3, len(news_df))).to_dict(orient="records")

    # 2. Extract keywords from history
    history_keywords = set()
    stop_words = {'the', 'a', 'an', 'in', 'on', 'for', 'of', 'and', 'with', 'to', 'at', 'is', 'how', 'why'}
    
    for h in history:
        if h.article_title:
            words = h.article_title.lower().split()
            clean_words = [w for w in words if w.isalnum() and w not in stop_words]
            history_keywords.update(clean_words)

    # 3. Score current news
    def score_article(row):
        text = (str(row.get('title','')) + " " + str(row.get('summary','')) + " " + str(row.get('entities',''))).lower()
        score = 0
        for k in history_keywords:
            if k in text:
                score += 1
        return score

    reco_df = news_df.copy()
    reco_df['reco_score'] = reco_df.apply(score_article, axis=1)
    
    # 4. Filter matches
    matches = reco_df[reco_df['reco_score'] > 0].sort_values(by='reco_score', ascending=False)
    
    if not matches.empty:
        return matches.head(5).to_dict(orient="records")
    else:
        # If history exists but no current news matches, fallback to random
        return news_df.sample(n=min(3, len(news_df))).to_dict(orient="records")

# -------------------------------------------------
# Routes
# -------------------------------------------------

@app.route("/")
def landing():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    return render_template("landing.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username")
        email = request.form.get("email")
        password = request.form.get("password")

        if User.query.filter_by(email=email).first():
            flash("Email already registered. Please login.", "error")
            return redirect(url_for("login"))

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password)
        )
        db.session.add(user)
        db.session.commit()
        flash("Registration successful! Please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for("home"))

        flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out successfully.", "info")
    return redirect(url_for("landing"))

@app.route("/home")
@login_required
def home():
    news_df = get_news()
    
    # --- Filter Logic ---
    filter_keyword = request.args.get('filter', '').strip().lower()
    sentiment_filter = request.args.get('sentiment', 'All')

    if not news_df.empty:
        # Keyword Search
        if filter_keyword:
            def match_row(row):
                content = (str(row['title']) + " " + str(row['summary']) + " " + str(row['entities'])).lower()
                return filter_keyword in content
            news_df = news_df[news_df.apply(match_row, axis=1)]
        
        # Sentiment Filter
        if sentiment_filter != 'All':
            news_df = news_df[news_df['sentiment'] == sentiment_filter]

    news = news_df.to_dict(orient="records") if not news_df.empty else []
    
    # --- Context Data ---
    trending = get_trending_topics(news_df)
    recommendations = get_recommendations(current_user.id, news_df)
    read_count = ReadingHistory.query.filter_by(user_id=current_user.id).count()
    
    user_stats = {
        "username": current_user.username,
        "email": current_user.email,
        "read_count": read_count
    }

    return render_template("index.html", 
                           news=news, 
                           trending=trending, 
                           recommendations=recommendations, 
                           user_stats=user_stats,
                           selected_filter=filter_keyword,
                           sentiment_filter=sentiment_filter)

@app.route("/students")
@login_required
def student_news():
    news_df = get_news()
    if not news_df.empty:
        news_df = news_df[news_df["is_student_news"] == True]
    
    news = news_df.to_dict(orient="records") if not news_df.empty else []
    
    read_count = ReadingHistory.query.filter_by(user_id=current_user.id).count()
    user_stats = {
        "username": current_user.username,
        "email": current_user.email,
        "read_count": read_count
    }

    return render_template("index.html", 
                           news=news, 
                           trending=[],
                           recommendations=[],
                           user_stats=user_stats,
                           student_view=True)

@app.route("/read")
@login_required
def read_article():
    """Saves article to history then redirects"""
    title = request.args.get("title")
    url = request.args.get("url")

    if title and url:
        # Check duplicate logic optional, but for now just add it
        history = ReadingHistory(
            user_id=current_user.id,
            article_title=title,
            article_url=url,
        )
        db.session.add(history)
        db.session.commit()

    return redirect(url)

if __name__ == "__main__":
    app.run(debug=True)