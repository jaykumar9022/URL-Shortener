import json
import re
import secrets
import string
from datetime import timedelta
from urllib.parse import urlparse

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from . import db, limiter
from .models import LinkClick, ShortLink, current_time

bp = Blueprint("main", __name__)
CODE_CHARACTERS = string.ascii_letters + string.digits
CUSTOM_NAME_RULE = re.compile(r"[A-Za-z0-9_-]{3,32}")
KEEP_REMOVED_HOURS = 6


def purge_removed_links():
    """Jo links 6 ghante se pehle remove hue, unhe database se hata deta hai."""
    cutoff = current_time() - timedelta(hours=KEEP_REMOVED_HOURS)
    old_ids = [link.id for link in ShortLink.query.filter(ShortLink.removed_at < cutoff)]
    if old_ids:
        LinkClick.query.filter(LinkClick.short_link_id.in_(old_ids)).delete(synchronize_session=False)
        ShortLink.query.filter(ShortLink.id.in_(old_ids)).delete(synchronize_session=False)
        db.session.commit()


def get_active_link(short_code):
    """Link deta hai; remove ho chuka ho to 404."""
    return ShortLink.query.filter_by(short_code=short_code, removed_at=None).first_or_404()


def suggest_name(name):
    for number in range(2, 100):
        option = f"{name[:29]}-{number}"
        if not ShortLink.query.filter_by(short_code=option).first():
            return option
    return None


def is_valid_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        return False
    try:
        parts = urlparse(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


@bp.get("/")
def home():
    return render_template("index.html")


@bp.post("/api/shorten")
@limiter.limit("10 per minute")
def create_short_link():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not is_valid_url(data.get("url")):
        return jsonify(error="A valid http/https url is required"), 400

    custom_name = data.get("alias")
    if custom_name is not None and (not isinstance(custom_name, str)
                                    or not CUSTOM_NAME_RULE.fullmatch(custom_name)
                                    or custom_name == "api"):
        return jsonify(error="Alias: 3-32 letters, digits, - or _"), 400

    expiry_days = data.get("expires_in_days")
    if expiry_days is not None and (type(expiry_days) is not int or not 1 <= expiry_days <= 365):
        return jsonify(error="expires_in_days must be 1-365"), 400
    expires_at = current_time() + timedelta(days=expiry_days) if expiry_days else None

    purge_removed_links()

    for attempt in range(5):
        short_code = custom_name or "".join(secrets.choice(CODE_CHARACTERS) for _ in range(6))
        if custom_name and attempt > 0:
            suffix = "".join(secrets.choice(CODE_CHARACTERS) for _ in range(4))
            short_code = f"{custom_name[:27]}-{suffix}"
        delete_token = secrets.token_urlsafe(24)
        db.session.add(ShortLink(short_code=short_code, original_url=data["url"],
                                 expires_at=expires_at, delete_token=delete_token))
        try:
            db.session.commit()
            return jsonify(code=short_code, short_url=request.host_url + short_code,
                           delete_token=delete_token), 201
        except IntegrityError:
            db.session.rollback()
    return jsonify(error="Could not create code, retry"), 503


def find_link(short_code):
    """(link id, original url) deta hai, Redis ho to pehle wahan dekhta hai."""
    cache = current_app.cache
    if cache and (cached := cache.get(f"link:{short_code}")):
        return json.loads(cached)
    link = get_active_link(short_code)
    cache_seconds = 3600
    if link.expires_at:
        seconds_left = (link.expires_at - current_time()).total_seconds()
        if seconds_left <= 0:
            abort(410)
        cache_seconds = min(cache_seconds, max(1, int(seconds_left)))
    if cache:
        cache.setex(f"link:{short_code}", cache_seconds, json.dumps([link.id, link.original_url]))
    return link.id, link.original_url


@bp.get("/<short_code>")
def open_short_link(short_code):
    link_id, original_url = find_link(short_code)
    db.session.add(LinkClick(short_link_id=link_id, came_from=request.referrer))
    db.session.commit()
    return redirect(original_url, code=302)


@bp.get("/api/stats/<short_code>")
def link_stats(short_code):
    link = get_active_link(short_code)
    click_date = func.date(LinkClick.clicked_at)
    daily_clicks = (db.session.query(click_date, func.count(LinkClick.id))
                    .filter(LinkClick.short_link_id == link.id)
                    .group_by(click_date).order_by(click_date).all())
    return jsonify(url=link.original_url,
                   total_clicks=sum(count for _, count in daily_clicks),
                   by_day={str(date): count for date, count in daily_clicks})


@bp.delete("/api/links/<short_code>")
def delete_link(short_code):
    link = get_active_link(short_code)
    token = request.headers.get("X-Delete-Token", "")
    if not secrets.compare_digest(token.encode(), link.delete_token.encode()):
        return jsonify(error="Not allowed"), 403
    link.removed_at = current_time()  # abhi database mein rahega
    db.session.commit()
    if current_app.cache:
        current_app.cache.delete(f"link:{short_code}")
    return "", 204