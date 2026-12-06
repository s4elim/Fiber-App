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
    login_manager.login_message = "Please log in first."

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

    # ---- Company name, logo, and color on every page ----
    @app.context_processor
    def inject_brand():
        try:
            s = all_settings()
        except Exception:      # If the table has not been created yet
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
        except Exception:      # If the table does not exist yet
            db.session.rollback()
        return dict(unread=n)

    
    # ---- kmand: flask init-db ----
    @app.cli.command("init-db")
    @click.option("--password", default="admin123", help="root user password")
    def init_db(password):
        """Creates database tables and the first root user."""
        db.create_all()
        if not User.query.filter_by(username="root").first():
            u = User(name="Root Admin", username="root", role="root")
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            print(f"Root user created. Username: root, password: {password}")
            print("Change the password after logging in.")
        else:
            print("The tables are ready; the root user already exists.")

    # ---- kmand: flask init-company ----
    @app.cli.command("init-company")
    @click.option("--name", required=True, help="Company name")
    @click.option("--username", default="root", help="First root user name")
    @click.option("--password", required=True, help="root user password")
    def init_company(name, username, password):
        """Creates a new company database and first root user."""
        db.create_all()
        set_setting("company_name", name)
        if User.query.filter_by(username=username).first():
            print("This username already exists.")
            return
        u = User(name="Owner", username=username, role="root")
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        print(f"'{name}' created. Root user: {username}")

    # ---- Command: flask backup (SQLite only) ----
    @app.cli.command("backup")
    def backup():
        """Saves the database and logo in a zip file."""
        import sqlite3
        import tempfile
        import zipfile
        from datetime import datetime

        uri = app.config["SQLALCHEMY_DATABASE_URI"]
        if not uri.startswith("sqlite:///"):
            print("This command is for SQLite only.")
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
        print("Backup created:", out)
    with app.app_context():
        db.create_all()
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)