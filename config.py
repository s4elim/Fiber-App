import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
# prtiti kompanir deta (databes + logo) alada pholdare thake
COMPANY_DIR = os.path.abspath(os.environ.get("COMPANY_DIR", BASE_DIR))
os.makedirs(os.path.join(COMPANY_DIR, "uploads"), exist_ok=True)


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-this-secret-key")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(COMPANY_DIR, "fiber.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_DIR = os.path.join(COMPANY_DIR, "uploads")
    MAX_CONTENT_LENGTH = 3 * 1024 * 1024
    COMPANY_NAME = os.environ.get("COMPANY_NAME", "Fiber Field Manager")
    # Maper Startr kendr: kompanir elaka onujaji
    MAP_CENTER = (float(os.environ.get("MAP_LAT", "24.0")),
                  float(os.environ.get("MAP_LNG", "89.23")))
    MAP_ZOOM = int(os.environ.get("MAP_ZOOM", "14"))
    UTC_OFFSET_HOURS = int(os.environ.get("UTC_OFFSET_HOURS", "6"))