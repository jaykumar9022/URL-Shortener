import os
import redis
from flask import Flask, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
limiter = Limiter(key_func=get_remote_address)


def create_app(config=None):
    app = Flask(__name__)
    redis_url = os.getenv("REDIS_URL")
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///urls.db"),
        RATELIMIT_STORAGE_URI=redis_url or "memory://",
    )
    app.config.update(config or {})
    db.init_app(app)
    limiter.init_app(app)
    app.cache = redis.from_url(redis_url, decode_responses=True) if redis_url else None

    from .routes import bp
    app.register_blueprint(bp)

    @app.errorhandler(429)
    def too_many(_):
        return jsonify(error="Too many requests, try later"), 429

    with app.app_context():
        db.create_all()
    return app
