from models import Notification, User, db


def notify_export_event(actor, message, link=None):
    """Route export notifications by role hierarchy."""
    if actor.role == "root":
        roles = ["root"]
    else:
        roles = ["admin", "root"]

    users = User.query.filter(User.role.in_(roles),
                              User.is_active_user.is_(True)).all()
    for u in users:
        if u.id != actor.id:
            db.session.add(Notification(user_id=u.id, message=message, link=link))