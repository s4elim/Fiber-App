import math

from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from models import ActivityLog, FiberLink, Node, Splice, Splitter, SplitterPort, db
from utils import SPLITTERS, TJ_TYPES, meters

bp = Blueprint("nodes", __name__)
MAX_NODES = 1500


def parse_bbox():
    try:
        s, w, n, e = [float(x) for x in request.args.get("bbox", "").split(",")]
    except ValueError:
        return None
    return s, w, n, e


def with_splitters(nodes):
    ids = [n.id for n in nodes if n.type == "tj"]
    spl = {}
    if ids:
        for s in Splitter.query.filter(Splitter.node_id.in_(ids)).order_by(Splitter.id):
            spl.setdefault(s.node_id, []).append(s.ratio)
    return [dict(n.to_dict(), splitters=spl.get(n.id, [])) for n in nodes]


@bp.route("/map")
@login_required
def map_page():
    cfg = current_app.config
    return render_template(
        "map.html",
        center=cfg["MAP_CENTER"], zoom=cfg["MAP_ZOOM"],
        tj_types=TJ_TYPES, splitters=SPLITTERS,
    )


# ---------- স্ক্রিনের অংশের পয়েন্ট ----------
@bp.get("/api/nodes")
@login_required
def list_nodes():
    box = parse_bbox()
    if not box:
        return jsonify(error="bbox দিন"), 400
    s, w, n, e = box
    rows = (Node.query.filter(Node.lat >= s, Node.lat <= n, Node.lng >= w, Node.lng <= e)
            .limit(MAX_NODES + 1).all())
    return jsonify(nodes=with_splitters(rows[:MAX_NODES]), truncated=len(rows) > MAX_NODES)


# ---------- শুরুতে কোথায় যাবে ----------
@bp.get("/api/extent")
@login_required
def extent():
    lo_lat, hi_lat, lo_lng, hi_lng, cnt = db.session.query(
        func.min(Node.lat), func.max(Node.lat), func.min(Node.lng),
        func.max(Node.lng), func.count(Node.id)).one()
    if not cnt:
        return jsonify(count=0)
    last = Node.query.order_by(Node.id.desc()).first()
    return jsonify(count=cnt, s=lo_lat, n=hi_lat, w=lo_lng, e=hi_lng,
                   last=dict(lat=last.lat, lng=last.lng))


# ---------- কাছের পয়েন্ট (পরের TJ বাছা, কাস্টমারের কাছের TJ) ----------
@bp.get("/api/nodes/near")
@login_required
def near_nodes():
    base = db.session.get(Node, request.args.get("node", type=int) or 0)
    if not base:
        return jsonify(error="পয়েন্ট পাওয়া যায়নি"), 404
    types = [t for t in request.args.get("types", "tj,olt").split(",")
             if t in ("tj", "olt", "customer")]
    q = request.args.get("q", "").strip()
    limit = min(request.args.get("limit", 30, type=int), 60)

    query = Node.query.filter(Node.type.in_(types), Node.id != base.id)
    if q:
        query = query.filter(Node.name.ilike(f"%{q}%"))
    k = math.cos(math.radians(base.lat))
    dlat, dlng = Node.lat - base.lat, (Node.lng - base.lng) * k
    rows = query.order_by(dlat * dlat + dlng * dlng).limit(limit).all()
    return jsonify([dict(id=r.id, name=r.name, type=r.type,
                         d=round(meters(base.lat, base.lng, r.lat, r.lng)))
                    for r in rows])


@bp.get("/api/nodes/<int:node_id>")
@login_required
def get_node(node_id):
    node = db.session.get(Node, node_id)
    if not node:
        return jsonify(error="পয়েন্ট পাওয়া যায়নি"), 404
    return jsonify(with_splitters([node])[0])


@bp.post("/api/nodes")
@login_required
def add_node():
    d = request.get_json(silent=True) or {}
    ntype = d.get("type", "tj")
    name = str(d.get("name", "")).strip()

    if ntype not in ("tj", "customer", "olt"):
        return jsonify(error="নোডের ধরন সঠিক নয়"), 400
    if not name:
        return jsonify(error="নাম / ID দিন"), 400
    try:
        lat, lng = float(d["lat"]), float(d["lng"])
    except (KeyError, TypeError, ValueError):
        return jsonify(error="লোকেশন সঠিক নয়"), 400

    node = Node(type=ntype, name=name, lat=lat, lng=lng, created_by=current_user.id)

    if ntype == "tj":
        tj_type = str(d.get("tj_type", "4"))
        splitter = str(d.get("splitter", "none"))
        if tj_type not in TJ_TYPES or splitter not in SPLITTERS:
            return jsonify(error="TJ বা স্প্লিটারের মান সঠিক নয়"), 400
        node.tj_type, node.splitter = tj_type, splitter

    db.session.add(node)
    db.session.flush()
    sp = []
    if ntype == "tj" and node.splitter and node.splitter != "none":
        db.session.add(Splitter(node_id=node.id, ratio=node.splitter, label="S1"))
        sp = [node.splitter]
    db.session.add(ActivityLog(user_id=current_user.id, action=f"add_{ntype}",
                               node_id=node.id, note=name))
    db.session.commit()
    return jsonify(dict(node.to_dict(), splitters=sp)), 201


@bp.post("/api/nodes/<int:node_id>/move")
@login_required
def move_node(node_id):
    node = db.session.get(Node, node_id)
    d = request.get_json(silent=True) or {}
    if not node:
        return jsonify(error="নোড পাওয়া যায়নি"), 404
    try:
        node.lat, node.lng = float(d["lat"]), float(d["lng"])
    except (KeyError, TypeError, ValueError):
        return jsonify(error="লোকেশন সঠিক নয়"), 400
    db.session.add(ActivityLog(user_id=current_user.id, action="move_node",
                               node_id=node.id, note=node.name))
    db.session.commit()
    return jsonify(node.to_dict())


@bp.delete("/api/nodes/<int:node_id>")
@login_required
def delete_node(node_id):
    if not current_user.is_admin:
        return jsonify(error="শুধু অ্যাডমিন মুছতে পারবেন"), 403
    node = db.session.get(Node, node_id)
    if not node:
        return jsonify(error="নোড পাওয়া যায়নি"), 404
    if (FiberLink.query.filter(or_(FiberLink.from_node == node_id,
                                   FiberLink.to_node == node_id)).first()
            or Splice.query.filter_by(node_id=node_id).first()):
        return jsonify(error="এই পয়েন্টে ক্যাবল/জোড়া আছে; আগে সেগুলো মুছুন"), 400
    sp_ids = [s.id for s in Splitter.query.filter_by(node_id=node_id)]
    if sp_ids and SplitterPort.query.filter(SplitterPort.splitter_id.in_(sp_ids)).first():
        return jsonify(error="স্প্লিটারের পোর্টে কানেকশন আছে; আগে খুলুন"), 400
    if sp_ids:
        Splitter.query.filter(Splitter.id.in_(sp_ids)).delete(synchronize_session=False)
    if node.type == "customer":
        Splice.query.filter_by(customer_id=node_id).delete(synchronize_session=False)
        SplitterPort.query.filter_by(customer_id=node_id).delete(synchronize_session=False)
    db.session.add(ActivityLog(user_id=current_user.id, action="delete_node",
                               node_id=node.id, note=node.name))
    db.session.delete(node)
    db.session.commit()
    return jsonify(ok=True)