from xml.sax.saxutils import escape
from notify import notify_admins
from flask import Blueprint, Response, abort
from flask_login import current_user, login_required

from models import ActivityLog, FiberLink, Node, Splice, db

bp = Blueprint("export", __name__)

HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Fiber Network</name>
<Style id="tj"><IconStyle><color>ff6e6e0b</color></IconStyle></Style>
<Style id="customer"><IconStyle><color>ff1a73d9</color></IconStyle></Style>
<Style id="olt"><IconStyle><color>ffa63e5b</color></IconStyle></Style>
<Style id="fiber"><LineStyle><color>ff6e6e0b</color><width>4</width></LineStyle></Style>
<Style id="drop"><LineStyle><color>ff1a73d9</color><width>3</width></LineStyle></Style>
"""


def point(n, desc):
    return (f"<Placemark><name>{escape(n.name)}</name><description>{escape(desc)}</description>"
            f"<styleUrl>#{n.type}</styleUrl>"
            f"<Point><coordinates>{n.lng},{n.lat},0</coordinates></Point></Placemark>")


def line(name, desc, a, b, style):
    return (f"<Placemark><name>{escape(name)}</name><description>{escape(desc)}</description>"
            f"<styleUrl>#{style}</styleUrl><LineString><tessellate>1</tessellate>"
            f"<coordinates>{a.lng},{a.lat},0 {b.lng},{b.lat},0</coordinates></LineString></Placemark>")


def folder(name, items):
    return f"<Folder><name>{escape(name)}</name>{''.join(items)}</Folder>"


@bp.get("/export/kml")
@login_required
def export_kml():
    if not current_user.is_admin:
        abort(403)
    nodes = {n.id: n for n in Node.query.all()}
    onu = {s.customer_id: s.onu_id for s in
           Splice.query.filter(Splice.customer_id.isnot(None))}

    tjs, custs, olts = [], [], []
    for n in nodes.values():
        if n.type == "tj":
            ports = "Bamboo TJ" if n.tj_type == "bamboo" else f"{n.tj_type} Port"
            tjs.append(point(n, f"{ports}, Splitter: {n.splitter}"))
        elif n.type == "customer":
            custs.append(point(n, f"ONU: {onu.get(n.id, '-')}"))
        else:
            olts.append(point(n, "OLT"))

    fibers = []
    for l in FiberLink.query.all():
        a, b = nodes.get(l.from_node), nodes.get(l.to_node)
        if a and b:
            fibers.append(line(f"Fiber {l.fiber_code}", f"{l.core_count} cores • {a.name} ↔ {b.name}",
                               a, b, "fiber"))

    drops = []
    for s in Splice.query.filter(Splice.customer_id.isnot(None)):
        tj, c = nodes.get(s.node_id), nodes.get(s.customer_id)
        if tj and c:
            drops.append(line(c.name, f"ONU: {s.onu_id or '-'}", tj, c, "drop"))

    kml = (HEAD + folder("TJ boxes", tjs) + folder("Customers", custs) + folder("OLTs", olts)
           + folder("Fiber cables", fibers) + folder("Drop cables", drops)
           + "</Document></kml>")

    db.session.add(ActivityLog(user_id=current_user.id, action="export_kml",
                               note=f"{len(nodes)} points"))
    notify_admins(f"{current_user.name} downloaded a KML file ({len(nodes)} points)",
                  exclude_id=current_user.id)
    db.session.commit()
    return Response(kml.encode("utf-8"),
                    mimetype="application/vnd.google-earth.kml+xml",
                    headers={"Content-Disposition": "attachment; filename=fiber_network.kml"})