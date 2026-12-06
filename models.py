from datetime import datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    username = db.Column(db.String(40), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="technician")
    team_id = db.Column(db.Integer)           # Connect to a Team table in a later step
    is_active_user = db.Column(db.Boolean, default=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):  # Flask-Login ei prparti bjbhar kre
        return bool(self.is_active_user)

    @property
    def is_admin(self):
        return self.role in ("admin", "root")


class Node(db.Model):
    """Map point: TJ box, Customer, or OLT"""
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20), nullable=False)      # tj | customer | olt
    name = db.Column(db.String(80), nullable=False)
    lat = db.Column(db.Float, nullable=False)
    lng = db.Column(db.Float, nullable=False)
    tj_type = db.Column(db.String(10))                   # 2,4,6,8,bamboo
    splitter = db.Column(db.String(10), default="none")  # none,1:4 ... 1:64
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return dict(id=self.id, type=self.type, name=self.name,
                    lat=self.lat, lng=self.lng,
                    tj_type=self.tj_type, splitter=self.splitter)


class FiberLink(db.Model):
    """Fiber cable between two nodes."""
    id = db.Column(db.Integer, primary_key=True)
    fiber_code = db.Column(db.String(20), nullable=False)   # Digits only
    from_node = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    to_node = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    core_count = db.Column(db.Integer, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CoreAllocation(db.Model):
    """Core status and splice information for a cable."""
    id = db.Column(db.Integer, primary_key=True)
    link_id = db.Column(db.Integer, db.ForeignKey("fiber_link.id"), nullable=False)
    core_no = db.Column(db.Integer, nullable=False)
    tube = db.Column(db.Integer, default=1)
    color = db.Column(db.String(10), nullable=False)
    status = db.Column(db.String(10), default="free")        # free/used/cut/damaged
    splice_node = db.Column(db.Integer, db.ForeignKey("node.id"))
    to_link_id = db.Column(db.Integer)
    to_core_no = db.Column(db.Integer)
    to_splitter = db.Column(db.Boolean, default=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("node.id"))
    onu_id = db.Column(db.String(40))
    patch_cord = db.Column(db.String(40))


class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    action = db.Column(db.String(40), nullable=False)
    node_id = db.Column(db.Integer)
    link_id = db.Column(db.Integer)
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Splice(db.Model):
    """Core splice at a TJ: Core↔Core or Core→Splitter Input."""
    id = db.Column(db.Integer, primary_key=True)
    node_id = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    link_a = db.Column(db.Integer, db.ForeignKey("fiber_link.id"), nullable=False)
    core_a = db.Column(db.Integer, nullable=False)
    link_b = db.Column(db.Integer, db.ForeignKey("fiber_link.id"))
    core_b = db.Column(db.Integer)
    to_splitter = db.Column(db.Boolean, default=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("node.id"))   # dhap 3-e bjbhar hbe
    onu_id = db.Column(db.String(40))
    patch_cord = db.Column(db.String(40))
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    splitter_out = db.Column(db.Integer)
    splitter_id = db.Column(db.Integer, db.ForeignKey("splitter.id"))   # kon Splitterer Input

class Team(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)

class Splitter(db.Model):
    """ekti TJ-r bhetrer Splitter (ekti TJ-te ekadhik thakte pare)"""
    id = db.Column(db.Integer, primary_key=True)
    node_id = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    ratio = db.Column(db.String(10), nullable=False)       # 1:4 ... 1:64
    label = db.Column(db.String(20))                        # S1, S2 ...


class SplitterPort(db.Model):
    """Where a splitter output port goes: downlink cable core or direct customer."""
    id = db.Column(db.Integer, primary_key=True)
    splitter_id = db.Column(db.Integer, db.ForeignKey("splitter.id"), nullable=False)
    port_no = db.Column(db.Integer, nullable=False)
    link_id = db.Column(db.Integer, db.ForeignKey("fiber_link.id"))
    core_no = db.Column(db.Integer)
    customer_id = db.Column(db.Integer, db.ForeignKey("node.id"))
    onu_id = db.Column(db.String(40))
    patch_cord = db.Column(db.String(40))
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Setting(db.Model):
    """Company settings: name, logo, and color."""
    key = db.Column(db.String(40), primary_key=True)
    value = db.Column(db.Text)
    
class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)   # je pabe
    message = db.Column(db.String(300), nullable=False)
    link = db.Column(db.String(200))
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)        