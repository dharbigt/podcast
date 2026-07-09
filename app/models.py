from app import db
from flask_login import UserMixin
from datetime import datetime


class User(UserMixin, db.Model):
    """User model"""
    id = db.Column(db.Integer, primary_key=True)
    google_id = db.Column(db.String(255), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=True)
    picture_url = db.Column(db.String(500), nullable=True)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<User {self.email}>'


class PodcastChannel(db.Model):
    """Podcast channel metadata"""
    __tablename__ = 'podcast_channel'
    
    podcast_channel = db.Column(db.String(255), primary_key=True, unique=True)
    user = db.Column(db.String(255), index=True)
    title = db.Column(db.String(255))
    description = db.Column(db.Text)
    language = db.Column(db.String(50))
    copyright = db.Column(db.String(255))
    lastBuildDate = db.Column(db.Integer)
    pubDate = db.Column(db.Integer)
    docs = db.Column(db.String(255))
    webMasterEmail = db.Column(db.String(255))
    author = db.Column(db.String(255))
    authorEmail = db.Column(db.String(255))
    subtitle = db.Column(db.String(255))
    summary = db.Column(db.Text)
    category = db.Column(db.String(255))
    explicit = db.Column(db.Integer, default=0)
    hidden = db.Column(db.Integer, default=0)
    
    def __repr__(self):
        return f'<PodcastChannel {self.podcast_channel}>'


class PodcastItem(db.Model):
    """Podcast episode item"""
    __tablename__ = 'podcast_item'
    
    podcast_item = db.Column(db.String(255), primary_key=True, unique=True)
    podcast_channel = db.Column(db.String(255), index=True)
    user = db.Column(db.String(255), index=True)
    title = db.Column(db.String(255))
    description = db.Column(db.Text)
    length = db.Column(db.Integer)
    category = db.Column(db.String(255))
    pubDate = db.Column(db.Integer)
    author = db.Column(db.String(255))
    subtitle = db.Column(db.String(255))
    summary = db.Column(db.Text)
    duration = db.Column(db.Integer)
    keywords = db.Column(db.String(500))
    
    def __repr__(self):
        return f'<PodcastItem {self.podcast_item}>'



