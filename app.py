from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import news_fetcher  # Import the fast engine

app = Flask(__name__)
app.config['SECRET_KEY'] = 'tech-era-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- MODELS ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    history = db.relationship('ReadingHistory', backref='user', lazy=True)

class ReadingHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(500))
    sentiment = db.Column(db.String(50))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

with app.app_context():
    db.create_all()

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- ROUTES ---

@app.route('/')
def landing():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    return render_template('landing.html')

@app.route('/guest')
def guest():
    return redirect(url_for('home'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if User.query.filter_by(email=email).first():
            flash('Email already exists.', 'error')
            return redirect(url_for('register'))
            
        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = User(username=username, email=email, password=hashed_password)
        db.session.add(new_user)
        db.session.commit()
        
        login_user(new_user)
        return redirect(url_for('home'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('home'))
        else:
            flash('Login failed. Check email and password.', 'error')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- MAIN DASHBOARD (Optimized) ---
@app.route('/home')
def home():
    # 1. Get News (Instant from Cache)
    news_list = news_fetcher.get_news()
    
    # 2. Filtering
    search = request.args.get('filter', '').lower()
    sentiment = request.args.get('sentiment')

    if search:
        news_list = [n for n in news_list if search in n['title'].lower()]
    
    if sentiment and sentiment != "All Sentiments":
        news_list = [n for n in news_list if n['sentiment'] == sentiment]

    return render_template('index.html', news=news_list, user=current_user)

@app.route('/students')
def students():
    all_news = news_fetcher.get_news()
    
    # Filter for Student News first
    student_news = [n for n in all_news if n.get('is_student_news')]

    search = request.args.get('filter', '').lower()
    sentiment = request.args.get('sentiment')

    if search:
        student_news = [n for n in student_news if search in n['title'].lower()]
    
    if sentiment and sentiment != "All Sentiments":
        student_news = [n for n in student_news if n['sentiment'] == sentiment]

    return render_template('students.html', news=student_news, user=current_user)

@app.route('/read_article/<path:link>')
def read_article(link):
    # Only save history if logged in
    if current_user.is_authenticated:
        title = request.args.get('title', 'Article')
        sentiment = request.args.get('sentiment', 'Neutral')
        new_entry = ReadingHistory(title=title, sentiment=sentiment, user_id=current_user.id)
        db.session.add(new_entry)
        db.session.commit()
    return redirect(link)

if __name__ == '__main__':
    app.run(debug=True)