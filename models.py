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
    team_id = db.Column(db.Integer)           # পরের ধাপে টিম টেবিলের সাথে যুক্ত হবে
    is_active_user = db.Column(db.Boolean, default=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):  # Flask-Login এই প্রপার্টি ব্যবহার করে
        return bool(self.is_active_user)

    @property
    def is_admin(self):
        return self.role in ("admin", "root")


class Node(db.Model):
    """ম্যাপের পয়েন্ট: TJ বক্স, কাস্টমার, OLT"""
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
    """দুই নোডের মাঝের ফাইবার ক্যাবল (ধাপ ২-এ ব্যবহার হবে)"""
    id = db.Column(db.Integer, primary_key=True)
    fiber_code = db.Column(db.String(20), nullable=False)   # শুধু ডিজিট
    from_node = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    to_node = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    core_count = db.Column(db.Integer, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CoreAllocation(db.Model):
    """ক্যাবলের প্রতিটি কোরের অবস্থা ও জোড়ার তথ্য (ধাপ ২-এ ব্যবহার হবে)"""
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
    """একটি TJ-তে কোরের জোড়া: কোর↔কোর, কোর→স্প্লিটার ইনপুট (কাস্টমার ধাপ ৩-এ)"""
    id = db.Column(db.Integer, primary_key=True)
    node_id = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    link_a = db.Column(db.Integer, db.ForeignKey("fiber_link.id"), nullable=False)
    core_a = db.Column(db.Integer, nullable=False)
    link_b = db.Column(db.Integer, db.ForeignKey("fiber_link.id"))
    core_b = db.Column(db.Integer)
    to_splitter = db.Column(db.Boolean, default=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("node.id"))   # ধাপ ৩-এ ব্যবহার হবে
    onu_id = db.Column(db.String(40))
    patch_cord = db.Column(db.String(40))
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    splitter_out = db.Column(db.Integer)
    splitter_id = db.Column(db.Integer, db.ForeignKey("splitter.id"))   # কোন স্প্লিটারের ইনপুট

class Team(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)

class Splitter(db.Model):
    """একটি TJ-র ভেতরের স্প্লিটার (একটি TJ-তে একাধিক থাকতে পারে)"""
    id = db.Column(db.Integer, primary_key=True)
    node_id = db.Column(db.Integer, db.ForeignKey("node.id"), nullable=False)
    ratio = db.Column(db.String(10), nullable=False)       # 1:4 ... 1:64
    label = db.Column(db.String(20))                        # S1, S2 ...


class SplitterPort(db.Model):
    """স্প্লিটারের আউটপুট পোর্ট কোথায় গেছে: ডাউনলিংক ক্যাবলের কোর, বা সরাসরি কাস্টমার"""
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
    """কোম্পানির সেটিংস: নাম, লোগো, রং"""
    key = db.Column(db.String(40), primary_key=True)
    value = db.Column(db.Text)
    
class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)   # যে পাবে
    message = db.Column(db.String(300), nullable=False)
    link = db.Column(db.String(200))
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)        