import re

from models import Setting, db

DEFAULT_COLOR = "#0a7c78"


def all_settings():
    return {s.key: s.value for s in Setting.query.all()}


def get_setting(key, default=None):
    s = db.session.get(Setting, key)
    return s.value if s and s.value else default


def set_setting(key, value):
    s = db.session.get(Setting, key)
    if s:
        s.value = value
    else:
        db.session.add(Setting(key=key, value=value))
    db.session.commit()


def valid_color(c):
    return bool(re.fullmatch(r"#[0-9a-fA-F]{6}", c or ""))


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def mix(c, other, t):
    """Mix color c with another color at ratio t (from 0 to 1)."""
    a, b = _rgb(c), _rgb(other)
    return "#%02x%02x%02x" % tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))


def luminance(c):
    r, g, b = [v / 255 for v in _rgb(c)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b