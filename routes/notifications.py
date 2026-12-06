from datetime import timedelta

from flask import Blueprint, abort, current_app, jsonify, render_template
from flask_login import current_user, login_required

from models import Notification, db

bp = Blueprint("notifications", __name__)


@bp.get("/notifications")
@login_required
def page():
    if not current_user.is_admin:
        abort(403)
    shift = timedelta(hours=current_app.config.get("UTC_OFFSET_HOURS", 6))
    items = (Notification.query.filter_by(user_id=current_user.id)
             .order_by(Notification.id.desc()).limit(100).all())
    rows = [dict(message=n.message, new=not n.is_read,
                 time=(n.created_at + shift).strftime("%Y-%m-%d %H:%M"))
            for n in items]
    for n in items:          # Mark all items as read after opening the page
        n.is_read = True
    db.session.commit()
    return render_template("notifications.html", rows=rows)


@bp.get("/api/notifications/count")
@login_required
def count():
    n = 0
    latest_id = None
    latest_message = None
    if current_user.is_admin:
        n = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        latest = (Notification.query
                  .filter_by(user_id=current_user.id, is_read=False)
                  .order_by(Notification.id.desc()).first())
        if latest:
            latest_id = latest.id
            latest_message = latest.message
    return jsonify(count=n, latest_id=latest_id, latest_message=latest_message)