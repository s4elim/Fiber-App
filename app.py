import os

import click
from flask import Flask, redirect, url_for
from flask_login import LoginManager
from models import Notification, User, db
from config import Config
from settings import DEFAULT_COLOR, all_settings, mix, set_setting, valid_color


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    login_manager = LoginManager(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "প্রথমে লগইন করুন।"

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from routes.admin import bp as admin_bp
    from routes.auth import bp as auth_bp
    from routes.cables import bp as cables_bp
    from routes.customers import bp as customers_bp
    from routes.export import bp as export_bp
    from routes.nodes import bp as nodes_bp
    from routes.reports import bp as reports_bp
    from routes.notifications import bp as notifications_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(nodes_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(cables_bp)
    app.register_blueprint(customers_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(notifications_bp)

    @app.route("/")
    def index():
        return redirect(url_for("nodes.map_page"))

    # ---- সব পেজে কোম্পানির নাম, লোগো ও রং ----
    @app.context_processor
    def inject_brand():
        try:
            s = all_settings()
        except Exception:      # টেবিল এখনো বানানো না হলে
            db.session.rollback()
            s = {}
        color = s.get("brand_color")
        if not valid_color(color):
            color = DEFAULT_COLOR
        logo = s.get("logo_file")
        return dict(
            company_name=s.get("company_name") or app.config["COMPANY_NAME"],
            brand=dict(color=color, dark=mix(color, "#000000", 0.28),
                       soft=mix(color, "#ffffff", 0.88)),
            logo_url=(url_for("admin.logo") + "?v=" + (s.get("logo_ver") or "0")) if logo else None,
        )
    @app.context_processor
    def inject_unread():
        from flask_login import current_user
        n = 0
        try:
            if current_user.is_authenticated and current_user.is_admin:
                n = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        except Exception:      # টেবিল এখনো না থাকলে
            db.session.rollback()
        return dict(unread=n)

    
    # ---- কমান্ড: flask init-db ----
    @app.cli.command("init-db")
    @click.option("--password", default="admin123", help="root ইউজারের পাসওয়ার্ড")
    def init_db(password):
        """ডাটাবেস টেবিল তৈরি করে ও প্রথম root ইউজার বানায়।"""
        db.create_all()
        if not User.query.filter_by(username="root").first():
            u = User(name="Root Admin", username="root", role="root")
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            print(f"root ইউজার তৈরি হয়েছে। ইউজারনেম: root, পাসওয়ার্ড: {password}")
            print("লগইনের পর অবশ্যই পাসওয়ার্ড বদলে নিন।")
        else:
            print("টেবিল ঠিক আছে; root ইউজার আগে থেকেই আছে।")

    # ---- কমান্ড: flask init-company ----
    @app.cli.command("init-company")
    @click.option("--name", required=True, help="কোম্পানির নাম")
    @click.option("--username", default="root", help="প্রথম root ইউজারের নাম")
    @click.option("--password", required=True, help="root ইউজারের পাসওয়ার্ড")
    def init_company(name, username, password):
        """নতুন কোম্পানির ডাটাবেস, নাম ও প্রথম root ইউজার বানায়।"""
        db.create_all()
        set_setting("company_name", name)
        if User.query.filter_by(username=username).first():
            print("এই ইউজারনেম আগে থেকেই আছে।")
            return
        u = User(name="Owner", username=username, role="root")
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        print(f"'{name}' তৈরি হয়েছে। root ইউজার: {username}")

    # ---- কমান্ড: flask backup (শুধু SQLite) ----
    @app.cli.command("backup")
    def backup():
        """ডাটাবেস ও লোগো একটি zip ফাইলে সংরক্ষণ করে।"""
        import sqlite3
        import tempfile
        import zipfile
        from datetime import datetime

        uri = app.config["SQLALCHEMY_DATABASE_URI"]
        if not uri.startswith("sqlite:///"):
            print("এই কমান্ড শুধু SQLite-এর জন্য।")
            return
        db_path = uri[len("sqlite:///"):]
        out_dir = os.path.join(os.path.dirname(db_path), "backups")
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, "backup-" + datetime.now().strftime("%Y%m%d-%H%M") + ".zip")
        with tempfile.TemporaryDirectory() as tmp:
            copy = os.path.join(tmp, "fiber.db")
            src, dst = sqlite3.connect(db_path), sqlite3.connect(copy)
            src.backup(dst)
            dst.close()
            src.close()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(copy, "fiber.db")
                up = app.config["UPLOAD_DIR"]
                for fn in os.listdir(up):
                    z.write(os.path.join(up, fn), "uploads/" + fn)
        print("ব্যাকআপ তৈরি হয়েছে:", out)
    with app.app_context():
        db.create_all()
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)