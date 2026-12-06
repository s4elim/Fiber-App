from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from models import User, db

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
            nxt = request.args.get("next", "")
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = url_for("nodes.map_page")
            return redirect(nxt)
        flash("ইউজারনেম বা পাসওয়ার্ড ভুল।", "error")
    return render_template("login.html")


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old = request.form.get("old", "")
        new = request.form.get("new", "")
        if not current_user.check_password(old):
            flash("পুরনো পাসওয়ার্ড ভুল।", "error")
        elif len(new) < 6:
            flash("নতুন পাসওয়ার্ড কমপক্ষে ৬ অক্ষরের হতে হবে।", "error")
        else:
            current_user.set_password(new)
            db.session.commit()
            flash("পাসওয়ার্ড বদলানো হয়েছে।", "ok")
            return redirect(url_for("nodes.map_page"))
    return render_template("password.html")
