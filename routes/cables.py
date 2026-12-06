from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import and_, not_, or_
from models import (ActivityLog, CoreAllocation, FiberLink, Node, Splice,
                    Splitter, SplitterPort, db)
from utils import CORE_COUNTS, SPLITTERS, color_of, splitter_ports, tube_of
from sqlalchemy.orm import aliased



bp = Blueprint("cables", __name__)


def err(msg, code=400):
    return jsonify(error=msg), code


def log(action, node_id=None, link_id=None, note=None):
    db.session.add(ActivityLog(user_id=current_user.id, action=action,
                               node_id=node_id, link_id=link_id, note=note))


def splice_at(node_id, link_id, core_no):
    """Return the splice for a core at this TJ."""
    return Splice.query.filter(
        Splice.node_id == node_id,
        or_(and_(Splice.link_a == link_id, Splice.core_a == core_no),
            and_(Splice.link_b == link_id, Splice.core_b == core_no))).first()

def core_use(node_id, link_id, core_no):
    """Return whether a core is used at this TJ."""
    s = splice_at(node_id, link_id, core_no)
    if s:
        return s
    return (SplitterPort.query
            .join(Splitter, Splitter.id == SplitterPort.splitter_id)
            .filter(Splitter.node_id == node_id, SplitterPort.link_id == link_id,
                    SplitterPort.core_no == core_no).first())

# ---------- New Cable (hop) ----------
@bp.post("/api/links")
@login_required
def add_link():
    d = request.get_json(silent=True) or {}
    code = str(d.get("fiber_code", "")).strip()
    try:
        count = int(d.get("core_count", 12))
        a, b = int(d.get("from_node")), int(d.get("to_node"))
    except (TypeError, ValueError):
        return err("Invalid information")

    if not code.isdigit():
        return err("Fiber code must contain digits only (for example 123456)")
    if count not in CORE_COUNTS:
        return err("Invalid core count")
    if a == b or not db.session.get(Node, a) or not db.session.get(Node, b):
        return err("Select two different points")

    link = FiberLink(fiber_code=code, from_node=a, to_node=b,
                     core_count=count, created_by=current_user.id)
    db.session.add(link)
    db.session.flush()
    for n in range(1, count + 1):
        db.session.add(CoreAllocation(link_id=link.id, core_no=n,
                                      color=color_of(n), tube=tube_of(n)))
    log("add_link", a, link.id, f"{code} ({count} Core)")
    db.session.commit()
    return jsonify(id=link.id), 201


@bp.get("/api/links")
@login_required
def list_links():
    try:
        s, w, n, e = [float(x) for x in request.args.get("bbox", "").split(",")]
    except ValueError:
        return err("Provide bbox")
    A, B = aliased(Node), aliased(Node)
    rows = (db.session.query(FiberLink, A, B)
            .join(A, A.id == FiberLink.from_node)
            .join(B, B.id == FiberLink.to_node)
            .filter(not_(or_(and_(A.lat < s, B.lat < s), and_(A.lat > n, B.lat > n),
                             and_(A.lng < w, B.lng < w), and_(A.lng > e, B.lng > e))))
            .limit(3000).all())
    return jsonify([dict(id=l.id, code=l.fiber_code, cores=l.core_count,
                         a=[a.lat, a.lng], b=[b.lat, b.lng],
                         a_name=a.name, b_name=b.name) for l, a, b in rows])


@bp.delete("/api/links/<int:link_id>")
@login_required
def delete_link(link_id):
    if not current_user.is_admin:
        return err("Only administrators can delete", 403)
    link = db.session.get(FiberLink, link_id)
    if not link:
        return err("Cable not found", 404)
    Splice.query.filter(or_(Splice.link_a == link_id, Splice.link_b == link_id)
                        ).delete(synchronize_session=False)
    SplitterPort.query.filter_by(link_id=link_id).delete(synchronize_session=False)
    CoreAllocation.query.filter_by(link_id=link_id).delete(synchronize_session=False)
    log("delete_link", link.from_node, link_id, link.fiber_code)
    db.session.delete(link)
    db.session.commit()
    return jsonify(ok=True)


# ---------- Fiber and core status for a TJ ----------
@bp.get("/api/nodes/<int:node_id>/cores")
@login_required
def node_cores(node_id):
    node = db.session.get(Node, node_id)
    if not node:
        return err("Point not found", 404)

    links = FiberLink.query.filter(
        or_(FiberLink.from_node == node_id, FiberLink.to_node == node_id)
    ).order_by(FiberLink.id).all()
    link_map = {l.id: l for l in links}

    spl_rows = Splitter.query.filter_by(node_id=node_id).order_by(Splitter.id).all()
    spl_by_id = {s.id: s for s in spl_rows}
    ports = (SplitterPort.query.filter(SplitterPort.splitter_id.in_(list(spl_by_id))).all()
             if spl_by_id else [])
    node_splices = Splice.query.filter_by(node_id=node_id).all()
    need = {l.to_node if l.from_node == node_id else l.from_node for l in links}
    need |= {s.customer_id for s in node_splices if s.customer_id}
    need |= {p.customer_id for p in ports if p.customer_id}
    names = ({n.id: n.name for n in Node.query.filter(Node.id.in_(list(need)))}
             if need else {})

    here = {}   # (link_id, core_no) -> Splice ba SplitterPort
    for s in node_splices:
        here[(s.link_a, s.core_a)] = s
        if s.link_b:
            here[(s.link_b, s.core_b)] = s
    for p in ports:
        if p.link_id:
            here[(p.link_id, p.core_no)] = p

    result = []
    for l in links:
        other = l.to_node if l.from_node == node_id else l.from_node
        cores = CoreAllocation.query.filter_by(link_id=l.id)\
                                    .order_by(CoreAllocation.core_no).all()
        items = []
        for c in cores:
            s = here.get((l.id, c.core_no))
            h = None
            if isinstance(s, SplitterPort):
                sp = spl_by_id.get(s.splitter_id)
                h = dict(port_id=s.id, splitter_label=sp.label if sp else "?",
                         port_no=s.port_no, port_color=color_of(s.port_no))
            elif s:
                sp = spl_by_id.get(s.splitter_id)
                h = dict(splice_id=s.id, to_splitter=bool(s.to_splitter),
                         splitter_label=sp.label if sp else None,
                         customer_id=s.customer_id,
                         customer_name=names.get(s.customer_id),
                         onu_id=s.onu_id, to=None)
                if s.link_b:
                    ol, oc = ((s.link_b, s.core_b)
                              if (s.link_a, s.core_a) == (l.id, c.core_no)
                              else (s.link_a, s.core_a))
                    olink = link_map.get(ol)
                    h["to"] = dict(link_id=ol, core_no=oc, color=color_of(oc),
                                   fiber_code=olink.fiber_code if olink else "?")
            items.append(dict(no=c.core_no, color=c.color, tube=c.tube,
                              status=c.status, here=h))
        result.append(dict(link_id=l.id, fiber_code=l.fiber_code,
                           other_name=names.get(other, "?"),
                           core_count=l.core_count, cores=items))

    inputs = {s.splitter_id: s for s in node_splices if s.to_splitter}
    port_by = {(p.splitter_id, p.port_no): p for p in ports}
    splitters = []
    for sp in spl_rows:
        inp = inputs.get(sp.id)
        inp_d = None
        if inp:
            il = link_map.get(inp.link_a)
            inp_d = dict(splice_id=inp.id, link_id=inp.link_a, core_no=inp.core_a,
                         color=color_of(inp.core_a),
                         fiber_code=il.fiber_code if il else "?")
        plist = []
        for n in range(1, splitter_ports(sp.ratio) + 1):
            p = port_by.get((sp.id, n))
            d = dict(no=n, color=color_of(n), used=bool(p))
            if p:
                d["port_id"] = p.id
                if p.customer_id:
                    d.update(customer=names.get(p.customer_id), onu=p.onu_id)
                elif p.link_id:
                    pl = link_map.get(p.link_id)
                    d["to"] = dict(fiber_code=pl.fiber_code if pl else "?",
                                   core_no=p.core_no, color=color_of(p.core_no))
            plist.append(d)
        splitters.append(dict(id=sp.id, ratio=sp.ratio, label=sp.label,
                              input=inp_d, ports=plist))

    return jsonify(node=node.to_dict(), links=result, splitters=splitters)



# ---------- Add core splice ----------
@bp.post("/api/splice")
@login_required
def splice():
    d = request.get_json(silent=True) or {}
    try:
        node_id = int(d["node_id"])
        la, ca = int(d["link_a"]), int(d["core_a"])
        to_spl = bool(d.get("to_splitter"))
        lb = cb = sid = None
        if to_spl:
            sid = int(d["splitter_id"])
        else:
            lb, cb = int(d["link_b"]), int(d["core_b"])
    except (KeyError, TypeError, ValueError):
        return err("Invalid information")

    node = db.session.get(Node, node_id)
    if not node:
        return err("Point not found", 404)

    sides = [(la, ca)] if to_spl else [(la, ca), (lb, cb)]
    if len(set(sides)) < len(sides):
        return err("A core cannot be spliced to itself")

    for lid, cno in sides:
        link = db.session.get(FiberLink, lid)
        if not link or node_id not in (link.from_node, link.to_node):
            return err("This cable is not connected to this point")
        core = CoreAllocation.query.filter_by(link_id=lid, core_no=cno).first()
        if not core:
            return err("Core not found")
        if core.status != "free":
            return err(f"Core {cno} is marked cut or damaged")
        if core_use(node_id, lid, cno):
            return err(f"Core {cno} is already used at this point")

    if to_spl:
        sp = db.session.get(Splitter, sid)
        if not sp or sp.node_id != node_id:
            return err("Splitter not found")
        if Splice.query.filter_by(splitter_id=sid, to_splitter=True).first():
            return err("This splitter input is already connected")

    db.session.add(Splice(node_id=node_id, link_a=la, core_a=ca, link_b=lb, core_b=cb,
                          to_splitter=to_spl, splitter_id=sid, created_by=current_user.id))
    log("splice", node_id, la, f"Core {ca}" + (" → Splitter Input" if to_spl else f" ↔ Core {cb}"))
    db.session.commit()
    return jsonify(ok=True), 201


@bp.delete("/api/splice/<int:splice_id>")
@login_required
def unsplice(splice_id):
    s = db.session.get(Splice, splice_id)
    if not s:
        return err("Splice not found", 404)
    log("unsplice", s.node_id, s.link_a, f"Core {s.core_a}")
    db.session.delete(s)
    db.session.commit()
    return jsonify(ok=True)


# ---------- Core cut, damaged, or resolved status ----------
@bp.post("/api/core/status")
@login_required
def core_status():
    d = request.get_json(silent=True) or {}
    try:
        lid, cno = int(d["link_id"]), int(d["core_no"])
    except (KeyError, TypeError, ValueError):
        return err("Invalid information")
    status = d.get("status")
    if status not in ("free", "cut", "damaged"):
        return err("Invalid status")
    c = CoreAllocation.query.filter_by(link_id=lid, core_no=cno).first()
    if not c:
        return err("Core not found", 404)
    if status != "free" and SplitterPort.query.filter_by(link_id=lid, core_no=cno).first():
        return err("The core is connected to a splitter port; disconnect it first")
    if status != "free" and Splice.query.filter(or_(
            and_(Splice.link_a == lid, Splice.core_a == cno),
            and_(Splice.link_b == lid, Splice.core_b == cno))).first():
        return err("The core is spliced; disconnect the splice first")
    c.status = status
    log("core_" + status, None, lid, f"Core {cno}")
    db.session.commit()
    return jsonify(ok=True)


# ---------- Splitter ----------
@bp.post("/api/nodes/<int:node_id>/splitters")
@login_required
def add_splitter(node_id):
    node = db.session.get(Node, node_id)
    if not node or node.type != "tj":
        return err("TJ not found", 404)
    ratio = str((request.get_json(silent=True) or {}).get("ratio", ""))
    if ratio not in SPLITTERS or ratio == "none":
        return err("Invalid splitter type")
    labels = {s.label for s in Splitter.query.filter_by(node_id=node_id)}
    n = len(labels) + 1
    while f"S{n}" in labels:
        n += 1
    sp = Splitter(node_id=node_id, ratio=ratio, label=f"S{n}")
    db.session.add(sp)
    db.session.flush()
    log("add_splitter", node_id, None, f"{sp.label} {ratio}")
    db.session.commit()
    return jsonify(id=sp.id, label=sp.label), 201


@bp.delete("/api/splitters/<int:sid>")
@login_required
def delete_splitter(sid):
    sp = db.session.get(Splitter, sid)
    if not sp:
        return err("Splitter not found", 404)
    if (Splice.query.filter_by(splitter_id=sid).first()
            or SplitterPort.query.filter_by(splitter_id=sid).first()):
        return err("The splitter has connections; disconnect them first")
    log("delete_splitter", sp.node_id, None, f"{sp.label} {sp.ratio}")
    db.session.delete(sp)
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/api/splitters/<int:sid>/ports/<int:port>/link")
@login_required
def link_port(sid, port):
    """Connect a splitter output port to a downlink cable core."""
    sp = db.session.get(Splitter, sid)
    if not sp:
        return err("Splitter not found", 404)
    if not 1 <= port <= splitter_ports(sp.ratio):
        return err("Invalid port number")
    if SplitterPort.query.filter_by(splitter_id=sid, port_no=port).first():
        return err("This port is already used")
    d = request.get_json(silent=True) or {}
    try:
        lid, cno = int(d["link_id"]), int(d["core_no"])
    except (KeyError, TypeError, ValueError):
        return err("Invalid information")
    link = db.session.get(FiberLink, lid)
    if not link or sp.node_id not in (link.from_node, link.to_node):
        return err("This cable is not connected to this TJ")
    core = CoreAllocation.query.filter_by(link_id=lid, core_no=cno).first()
    if not core:
        return err("Core not found")
    if core.status != "free":
        return err("The core is marked cut or damaged")
    if core_use(sp.node_id, lid, cno):
        return err("The core is already used at this TJ")
    db.session.add(SplitterPort(splitter_id=sid, port_no=port, link_id=lid, core_no=cno,
                                created_by=current_user.id))
    log("splitter_port", sp.node_id, lid, f"{sp.label} Port {port} → Core {cno}")
    db.session.commit()
    return jsonify(ok=True), 201


@bp.delete("/api/splitter-ports/<int:pid>")
@login_required
def unlink_port(pid):
    p = db.session.get(SplitterPort, pid)
    if not p:
        return err("Port connection not found", 404)
    sp = db.session.get(Splitter, p.splitter_id)
    log("unlink_port", sp.node_id if sp else None, p.link_id,
        f"{sp.label if sp else ''} Port {p.port_no}")
    db.session.delete(p)
    db.session.commit()
    return jsonify(ok=True)




