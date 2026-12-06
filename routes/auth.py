from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from models import ActivityLog, User, db

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("nodes.map_page"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.is_active and user.check_password(password):
            login_user(user, remember=True)
            db.session.add(ActivityLog(user_id=user.id, action="login"))
            db.session.commit()
            nxt = request.args.get("next", "")
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = url_for("nodes.map_page")
            return redirect(nxt)
        flash("Incorrect username or password.", "error")
    return render_template("login.html")


@bp.route("/logout")
@login_required
def logout():
    db.session.add(ActivityLog(user_id=current_user.id, action="logout"))
    db.session.commit()
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old = request.form.get("old", "")
        new = request.form.get("new", "")
        if not current_user.check_password(old):
            flash("Incorrect old password.", "error")
        elif len(new) < 6:
            flash("New Password must contain at least 6 characters.", "error")
        else:
            current_user.set_password(new)
            db.session.commit()
            flash("Password changed.", "ok")
            return redirect(url_for("nodes.map_page"))
    return render_template("password.html")
