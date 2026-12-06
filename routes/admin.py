import os
import time
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, url_for)
from flask_login import current_user, login_required

from models import ActivityLog, Team, User, db
from settings import get_setting, luminance, set_setting, valid_color
from utils import ROLES, today_start_utc




bp = Blueprint("admin", __name__, url_prefix="/admin")


def root_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "root":
            abort(403)
        return fn(*args, **kwargs)
    return wrapper


@bp.route("/users", methods=["GET", "POST"])
@root_required
def users():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "technician")
        if not (name and username and len(password) >= 6) or role not in ROLES:
            flash("Enter all information (password must contain at least 6 characters).", "error")
        elif User.query.filter_by(username=username).first():
            flash("This username already exists.", "error")
        else:
            u = User(name=name, username=username, role=role)
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            flash(f"{name} added.", "ok")
        return redirect(url_for("admin.users"))
    return render_template("users.html", users=User.query.order_by(User.id).all(),
                           roles=ROLES, teams=Team.query.order_by(Team.name).all())

@bp.post("/users/<int:user_id>/role")
@root_required
def set_role(user_id):
    u = db.session.get(User, user_id)
    role = request.form.get("role")
    if not u or role not in ROLES:
        abort(400)
    if u.id == current_user.id and role != "root":
        flash("You cannot change your own root role.", "error")
    else:
        u.role = role
        db.session.commit()
        flash("Role changed.", "ok")
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:user_id>/toggle")
@root_required
def toggle_user(user_id):
    u = db.session.get(User, user_id)
    if not u:
        abort(404)
    if u.id == current_user.id:
        flash("You cannot deactivate yourself.", "error")
    else:
        u.is_active_user = not u.is_active_user
        db.session.commit()
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:user_id>/password")
@root_required
def reset_user_password(user_id):
    u = db.session.get(User, user_id)
    if not u:
        abort(404)
    password = request.form.get("password", "")
    if len(password) < 6:
        flash("The new password must contain at least 6 characters.", "error")
    else:
        u.set_password(password)
        db.session.commit()
        flash(f"Password changed for {u.name}.", "ok")
    return redirect(url_for("admin.users") + "#password-reset")


@bp.route("/log")
@login_required
def activity():
    if not current_user.is_admin:
        abort(403)
    rows = (db.session.query(ActivityLog, User.name)
            .outerjoin(User, User.id == ActivityLog.user_id)
            .order_by(ActivityLog.id.desc()).limit(200).all())
    return render_template("log.html", rows=rows)


@bp.post("/teams")
@root_required
def add_team():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Enter the team name.", "error")
    elif Team.query.filter_by(name=name).first():
        flash("A team with this name already exists.", "error")
    else:
        db.session.add(Team(name=name))
        db.session.commit()
        flash(f"Team '{name}' created.", "ok")
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:user_id>/team")
@root_required
def set_team(user_id):
    u = db.session.get(User, user_id)
    if not u:
        abort(404)
    tid = request.form.get("team_id", type=int)
    if tid is not None and not db.session.get(Team, tid):
        abort(400)
    if u.team_id and tid != u.team_id:
        start = today_start_utc(current_app.config["UTC_OFFSET_HOURS"])
        if ActivityLog.query.filter(ActivityLog.user_id == u.id,
                                    ActivityLog.created_at >= start).first():
            flash("This user worked today; change the team from tomorrow.", "error")
            return redirect(url_for("admin.users"))
    u.team_id = tid
    db.session.commit()
    flash("Team saved.", "ok")
    return redirect(url_for("admin.users"))

# ---------- Company settings (root only) ----------
MAX_LOGO = 2 * 1024 * 1024


def sniff(data):
    """Detect the actual file type (PNG, JPG, or WEBP only)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def clear_logo_files():
    folder = current_app.config["UPLOAD_DIR"]
    for fn in os.listdir(folder):
        if fn.startswith("logo."):
            os.remove(os.path.join(folder, fn))


@bp.get("/logo")
def logo():
    name = get_setting("logo_file")
    if not name:
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_DIR"], name, max_age=3600)


@bp.route("/settings", methods=["GET", "POST"])
@root_required
def settings():
    if request.method == "POST":
        name = request.form.get("company_name", "").strip()[:60]
        color = request.form.get("brand_color", "").strip()
        data = ext = None
        f = request.files.get("logo")
        if f and f.filename:
            data = f.read(MAX_LOGO + 1)
            ext = sniff(data)

        error = None
        if not name:
            error = "Enter a company name."
        elif not valid_color(color):
            error = "Invalid color."
        elif luminance(color) > 0.5:
            error = "The color is too light for white text. Choose a darker color."
        elif data is not None and len(data) > MAX_LOGO:
            error = "The image cannot exceed 2 MB."
        elif data is not None and not ext:
            error = "Upload a PNG, JPG, or WEBP image only."

        if error:
            flash(error, "error")
        else:
            set_setting("company_name", name)
            set_setting("brand_color", color)
            if data:
                clear_logo_files()
                fname = "logo." + ext
                with open(os.path.join(current_app.config["UPLOAD_DIR"], fname), "wb") as fh:
                    fh.write(data)
                set_setting("logo_file", fname)
                set_setting("logo_ver", str(int(time.time())))
            db.session.add(ActivityLog(user_id=current_user.id, action="update_settings", note=name))
            db.session.commit()
            flash("Settings saved.", "ok")
        return redirect(url_for("admin.settings"))
    return render_template("settings.html")


@bp.post("/settings/logo/remove")
@root_required
def remove_logo():
    clear_logo_files()
    set_setting("logo_file", "")
    flash("Logo removed.", "ok")
    return redirect(url_for("admin.settings"))


