from datetime import datetime, timezone
from . import db


def current_time():
    # UTC time, SQLite aur PostgreSQL dono mein same
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ShortLink(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    short_code = db.Column(db.String(32), unique=True, nullable=False)
    original_url = db.Column(db.Text, nullable=False)
    delete_token = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, default=current_time)
    expires_at = db.Column(db.DateTime)
    removed_at = db.Column(db.DateTime)  # Remove dabane ka time


class LinkClick(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    short_link_id = db.Column(db.Integer, db.ForeignKey("short_link.id"), nullable=False, index=True)
    clicked_at = db.Column(db.DateTime, default=current_time)
    came_from = db.Column(db.Text)  # kis page se click aaya