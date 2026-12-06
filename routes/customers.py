import re

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import func

from models import (CoreAllocation, FiberLink, Node, Splice, Splitter,
                    SplitterPort, db)
from routes.cables import core_use, err, log, splice_at
from utils import PATCH_CORD_OPTIONS, color_of, splitter_ports

bp = Blueprint("customers", __name__)


def normalize_patch_cord(value):
    value = str(value or "").strip().lower()
    if value in ("half", "0.5", "0.5 m", "half meter"):
        return "0.5"
    value = re.sub(r"\s*(meters?|metres?|m)\s*$", "", value).strip()
    return value if value in PATCH_CORD_OPTIONS else ""


def get_customer(cid):
    n = db.session.get(Node, cid)
    return n if n and n.type == "customer" else None


def find_conn(cid):
    """Customer connection: direct core (splice) or splitter port."""
    s = Splice.query.filter_by(customer_id=cid).first()
    return s or SplitterPort.query.filter_by(customer_id=cid).first()


def onu_taken(onu, skip=None):
    rows = (Splice.query.filter(func.lower(Splice.onu_id) == onu.lower()).all()
            + SplitterPort.query.filter(func.lower(SplitterPort.onu_id) == onu.lower()).all())
    return any(r is not skip for r in rows)


@bp.get("/api/customers/<int:cid>")
@login_required
def customer_info(cid):
    cust = get_customer(cid)
    if not cust:
        return err("Customer not found", 404)
    c = find_conn(cid)
    conn = None
    if isinstance(c, Splice):
        tj = db.session.get(Node, c.node_id)
        link = db.session.get(FiberLink, c.link_a)
        conn = dict(kind="core", conn_id=c.id, tj_id=c.node_id,
                    tj_name=tj.name if tj else "?",
                    fiber_code=link.fiber_code if link else "?",
                    core_no=c.core_a, color=color_of(c.core_a),
                    onu_id=c.onu_id, patch_cord=c.patch_cord)
    elif isinstance(c, SplitterPort):
        sp = db.session.get(Splitter, c.splitter_id)
        tj = db.session.get(Node, sp.node_id) if sp else None
        conn = dict(kind="port", conn_id=c.id, tj_id=sp.node_id if sp else None,
                    tj_name=tj.name if tj else "?",
                    splitter_label=sp.label if sp else "?", ratio=sp.ratio if sp else "",
                    port_no=c.port_no, port_color=color_of(c.port_no),
                    onu_id=c.onu_id, patch_cord=c.patch_cord)
    return jsonify(customer=cust.to_dict(), connection=conn)


@bp.post("/api/customers/<int:cid>/connect")
@login_required
def connect(cid):
    cust = get_customer(cid)
    if not cust:
        return err("Customer not found", 404)
    d = request.get_json(silent=True) or {}
    onu = str(d.get("onu_id", "")).strip()[:40]
    patch = normalize_patch_cord(d.get("patch_cord", ""))
    mode = d.get("mode")

    if not onu:
        return err("Enter ONU ID")
    if find_conn(cid):
        return err("This customer is already connected; disconnect it first")
    if onu_taken(onu):
        return err("This ONU ID is already used by another customer")

    try:
        if mode == "port":
            sid, port = int(d["splitter_id"]), int(d["port_no"])
        else:
            tj_id, lid, cno = int(d["tj_id"]), int(d["link_id"]), int(d["core_no"])
    except (KeyError, TypeError, ValueError):
        return err("Invalid information")

    if mode == "port":
        sp = db.session.get(Splitter, sid)
        if not sp:
            return err("Splitter not found")
        if not 1 <= port <= splitter_ports(sp.ratio):
            return err("Invalid port number")
        if SplitterPort.query.filter_by(splitter_id=sid, port_no=port).first():
            return err("This splitter port is already used")
        db.session.add(SplitterPort(splitter_id=sid, port_no=port, customer_id=cid,
                                    onu_id=onu, patch_cord=patch or None,
                                    created_by=current_user.id))
        log("connect_customer", sp.node_id, None,
            f"{cust.name} • ONU {onu} • {sp.label} Port {port}")
        db.session.commit()
        return jsonify(ok=True), 201

    tj = db.session.get(Node, tj_id)
    if not tj or tj.type != "tj":
        return err("Select a TJ")
    link = db.session.get(FiberLink, lid)
    if not link or tj_id not in (link.from_node, link.to_node):
        return err("This cable is not connected to that TJ")
    core = CoreAllocation.query.filter_by(link_id=lid, core_no=cno).first()
    if not core:
        return err("Core not found")
    if core.status != "free":
        return err("The core is marked cut or damaged")
    if core_use(tj_id, lid, cno):
        return err("The core is already used at this TJ")

    db.session.add(Splice(node_id=tj_id, link_a=lid, core_a=cno, customer_id=cid,
                          onu_id=onu, patch_cord=patch or None,
                          created_by=current_user.id))
    log("connect_customer", tj_id, lid, f"{cust.name} • ONU {onu}")
    db.session.commit()
    return jsonify(ok=True), 201


@bp.post("/api/customers/<int:cid>/update")
@login_required
def update_connection(cid):
    c = find_conn(cid)
    if not c:
        return err("Connection not found", 404)
    d = request.get_json(silent=True) or {}
    onu = str(d.get("onu_id", "")).strip()[:40]
    patch = normalize_patch_cord(d.get("patch_cord", ""))
    if not onu:
        return err("Enter ONU ID")
    if onu_taken(onu, skip=c):
        return err("This ONU ID is already used by another customer")
    c.onu_id, c.patch_cord = onu, patch or None
    if isinstance(c, Splice):
        nid = c.node_id
    else:
        sp = db.session.get(Splitter, c.splitter_id)
        nid = sp.node_id if sp else None
    log("update_customer", nid, None, f"ONU {onu}")
    db.session.commit()
    return jsonify(ok=True)


@bp.get("/api/drops")
@login_required
def drops():
    try:
        s, w, n, e = [float(x) for x in request.args.get("bbox", "").split(",")]
    except ValueError:
        return err("Provide bbox")
    custs = {c.id: c for c in Node.query.filter(
        Node.type == "customer", Node.lat >= s, Node.lat <= n,
        Node.lng >= w, Node.lng <= e).limit(3000)}
    if not custs:
        return jsonify([])
    ids = list(custs)
    pairs = [(x.node_id, x.customer_id, x.onu_id)
             for x in Splice.query.filter(Splice.customer_id.in_(ids))]
    for p in SplitterPort.query.filter(SplitterPort.customer_id.in_(ids)):
        sp = db.session.get(Splitter, p.splitter_id)
        if sp:
            pairs.append((sp.node_id, p.customer_id, p.onu_id))
    tj_ids = list({tid for tid, _, _ in pairs})
    tjs = {t.id: t for t in Node.query.filter(Node.id.in_(tj_ids))} if tj_ids else {}
    out = []
    for tid, cid, onu in pairs:
        tj, c = tjs.get(tid), custs.get(cid)
        if tj and c:
            out.append(dict(a=[tj.lat, tj.lng], b=[c.lat, c.lng],
                            customer=c.name, onu=onu or ""))
    return jsonify(out)


@bp.get("/api/trace/<int:cid>")
@login_required
def trace(cid):
    cust = get_customer(cid)
    if not cust:
        return err("Customer not found", 404)
    c = find_conn(cid)
    if not c:
        return err("This customer has no connection", 404)

    cache = {}

    def N(i):
        if i not in cache:
            cache[i] = db.session.get(Node, i)
        return cache[i]

    inp = None
    if isinstance(c, Splice):
        node_id, link_id, core_no = c.node_id, c.link_a, c.core_a
    else:
        sp = db.session.get(Splitter, c.splitter_id)
        node_id = sp.node_id
        inp = Splice.query.filter_by(splitter_id=sp.id, to_splitter=True).first()

    tj = N(node_id)
    drop = dict(a=[tj.lat, tj.lng], b=[cust.lat, cust.lng])
    if isinstance(c, SplitterPort):
        if not inp:
            return jsonify(drop=drop, hops=[], end="no_input", end_name=tj.name)
        link_id, core_no = inp.link_a, inp.core_a

    hops, seen = [], set()
    end, end_name = "open", tj.name

    while (link_id, core_no) not in seen:
        seen.add((link_id, core_no))
        link = db.session.get(FiberLink, link_id)
        if not link:
            break
        other = link.to_node if link.from_node == node_id else link.from_node
        a, b = N(node_id), N(other)
        hops.append(dict(fiber_code=link.fiber_code, core_no=core_no,
                         color=color_of(core_no),
                         a=[a.lat, a.lng], b=[b.lat, b.lng]))
        node_id, end_name = other, b.name
        if b.type == "olt":
            end = "olt"
            break

        pp = (SplitterPort.query
              .join(Splitter, Splitter.id == SplitterPort.splitter_id)
              .filter(Splitter.node_id == node_id, SplitterPort.link_id == link_id,
                      SplitterPort.core_no == core_no).first())
        if pp:
            sin = Splice.query.filter_by(splitter_id=pp.splitter_id, to_splitter=True).first()
            if not sin:
                end = "no_input"
                break
            link_id, core_no = sin.link_a, sin.core_a
            continue

        nxt = splice_at(node_id, link_id, core_no)
        if not nxt or nxt.customer_id or nxt.to_splitter or not nxt.link_b:
            end = "open"
            break
        if (nxt.link_a, nxt.core_a) == (link_id, core_no):
            link_id, core_no = nxt.link_b, nxt.core_b
        else:
            link_id, core_no = nxt.link_a, nxt.core_a

    return jsonify(drop=drop, hops=hops, end=end, end_name=end_name)


@bp.get("/api/search")
@login_required
def search():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])
    like = f"%{q}%"
    found = {n.id: n for n in Node.query.filter(Node.name.ilike(like)).limit(8)}
    for model in (Splice, SplitterPort):
        for r in model.query.filter(model.onu_id.ilike(like)).limit(8):
            cn = db.session.get(Node, r.customer_id) if r.customer_id else None
            if cn:
                found[cn.id] = cn
    onu = {}
    if found:
        ids = list(found)
        for model in (Splice, SplitterPort):
            for r in model.query.filter(model.customer_id.in_(ids)):
                onu[r.customer_id] = r.onu_id
    return jsonify([dict(n.to_dict(), onu=onu.get(n.id, "")) for n in found.values()][:10])