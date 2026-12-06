from models import Notification, User, db


def notify_admins(message, link=None, exclude_id=None):
    """Send notifications to active admin and root users before the caller commits."""
    users = User.query.filter(User.role.in_(["admin", "root"]),
                              User.is_active_user.is_(True)).all()
    for u in users:
        if u.id != exclude_id:
            db.session.add(Notification(user_id=u.id, message=message, link=link))