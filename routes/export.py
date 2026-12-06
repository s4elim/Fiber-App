from xml.sax.saxutils import escape
from notify import notify_export_event
from flask import Blueprint, Response, abort
from flask_login import current_user, login_required

from models import (
    ActivityLog,
    CoreAllocation,
    FiberLink,
    Node,
    Splice,
    Splitter,
    SplitterPort,
    db,
)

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


def text(value):
    return "-" if value in (None, "") else str(value)


@bp.get("/export/kml")
@login_required
def export_kml():
    if not current_user.is_admin:
        abort(403)
    nodes = {n.id: n for n in Node.query.all()}
    onu = {s.customer_id: s.onu_id for s in
           Splice.query.filter(Splice.customer_id.isnot(None))}
    onu.update({
        p.customer_id: p.onu_id
        for p in SplitterPort.query.filter(SplitterPort.customer_id.isnot(None)).all()
    })

    fiber_links = FiberLink.query.all()
    core_allocations = CoreAllocation.query.all()
    splices = Splice.query.all()
    splitters = Splitter.query.all()
    splitter_ports = SplitterPort.query.all()

    cores_by_link = {}
    for core in core_allocations:
        cores_by_link.setdefault(core.link_id, []).append(core)

    splices_by_link_core = {}
    for splice in splices:
        splices_by_link_core.setdefault((splice.link_a, splice.core_a), []).append(splice)
        if splice.link_b is not None and splice.core_b is not None:
            splices_by_link_core.setdefault((splice.link_b, splice.core_b), []).append(splice)

    ports_by_link_core = {}
    for port in splitter_ports:
        if port.link_id is not None and port.core_no is not None:
            ports_by_link_core.setdefault((port.link_id, port.core_no), []).append(port)

    tjs, custs, olts = [], [], []
    for n in nodes.values():
        if n.type == "tj":
            ports = "Bamboo TJ" if n.tj_type == "bamboo" else f"{n.tj_type} Port"
            splitter_details = []
            for splitter in [s for s in splitters if s.node_id == n.id]:
                splitter_detail = f"Splitter {text(splitter.label)}; Ratio {splitter.ratio}"

                inputs = [s for s in splices
                          if s.splitter_id == splitter.id and s.to_splitter]
                if inputs:
                    input_parts = []
                    for splice in inputs:
                        input_link = db.session.get(FiberLink, splice.link_a)
                        input_parts.append(
                            f"Fiber {text(input_link.fiber_code if input_link else None)} "
                            f"Core {splice.core_a}"
                        )
                    splitter_detail += "; Input: " + " | ".join(input_parts)
                else:
                    splitter_detail += "; Input: None"

                output_parts = []
                for port in [p for p in splitter_ports if p.splitter_id == splitter.id]:
                    if port.customer_id:
                        customer = db.session.get(Node, port.customer_id)
                        output_parts.append(
                            f"Port {port.port_no}: Customer {text(customer.name if customer else None)}"
                            f"; ONU {text(port.onu_id)}"
                            f"; Patch Cord {text(port.patch_cord)}"
                        )
                    elif port.link_id and port.core_no:
                        output_link = db.session.get(FiberLink, port.link_id)
                        output_parts.append(
                            f"Port {port.port_no}: Fiber "
                            f"{text(output_link.fiber_code if output_link else None)} "
                            f"Core {port.core_no}"
                            f"; Patch Cord {text(port.patch_cord)}"
                        )
                    else:
                        output_parts.append(f"Port {port.port_no}: Free")
                splitter_detail += "; Outputs: " + (" | ".join(output_parts) if output_parts else "None")
                splitter_details.append(splitter_detail)

            description = f"{ports}; Node Splitter: {n.splitter}"
            if splitter_details:
                description += "; " + " || ".join(splitter_details)
            tjs.append(point(n, description))
        elif n.type == "customer":
            custs.append(point(n, f"ONU: {onu.get(n.id, '-')}"))
        else:
            olts.append(point(n, "OLT"))

    fibers = []
    for l in fiber_links:
        a, b = nodes.get(l.from_node), nodes.get(l.to_node)
        if a and b:
            core_details = []
            for core in sorted(cores_by_link.get(l.id, []),
                               key=lambda item: item.core_no):
                detail = (
                    f"Core {core.core_no}; Tube {text(core.tube)}; "
                    f"Color {text(core.color)}; Status {text(core.status)}"
                )

                usage_parts = []
                for splice in splices_by_link_core.get((l.id, core.core_no), []):
                    if splice.customer_id:
                        customer = db.session.get(Node, splice.customer_id)
                        usage_parts.append(
                            f"Customer {text(customer.name if customer else None)}"
                            f"; ONU {text(splice.onu_id)}"
                            f"; Patch Cord {text(splice.patch_cord)}"
                        )
                    elif splice.to_splitter:
                        splitter = db.session.get(Splitter, splice.splitter_id)
                        usage_parts.append(
                            f"Splitter {text(splitter.label if splitter else None)} input"
                        )
                    elif splice.link_b is not None and splice.core_b is not None:
                        if splice.link_a == l.id and splice.core_a == core.core_no:
                            paired_link_id = splice.link_b
                            paired_core_no = splice.core_b
                        else:
                            paired_link_id = splice.link_a
                            paired_core_no = splice.core_a
                        paired_link = db.session.get(FiberLink, paired_link_id)
                        usage_parts.append(
                            f"Spliced to Fiber "
                            f"{text(paired_link.fiber_code if paired_link else None)} "
                            f"Core {paired_core_no}"
                        )

                for port in ports_by_link_core.get((l.id, core.core_no), []):
                    splitter = db.session.get(Splitter, port.splitter_id)
                    if port.customer_id:
                        customer = db.session.get(Node, port.customer_id)
                        usage_parts.append(
                            f"Splitter {text(splitter.label if splitter else None)} "
                            f"Port {port.port_no}; Customer "
                            f"{text(customer.name if customer else None)}"
                            f"; ONU {text(port.onu_id)}"
                        )
                    else:
                        usage_parts.append(
                            f"Splitter {text(splitter.label if splitter else None)} "
                            f"Port {port.port_no} output"
                        )

                detail += "; Usage: " + (" | ".join(usage_parts) if usage_parts else "Free")
                core_details.append(detail)

            description = (
                f"Fiber Code {l.fiber_code}; Core Count {l.core_count}; "
                f"From {a.name}; To {b.name}"
            )
            if core_details:
                description += "; " + " || ".join(core_details)
            fibers.append(line(
                f"Fiber {l.fiber_code}",
                description,
                a,
                b,
                "fiber",
            ))

    drops = []
    for s in Splice.query.filter(Splice.customer_id.isnot(None)):
        tj, c = nodes.get(s.node_id), nodes.get(s.customer_id)
        if tj and c:
            drops.append(line(c.name, f"ONU: {s.onu_id or '-'}", tj, c, "drop"))
    for p in SplitterPort.query.filter(SplitterPort.customer_id.isnot(None)):
        splitter = db.session.get(Splitter, p.splitter_id)
        if splitter:
            tj, c = nodes.get(splitter.node_id), nodes.get(p.customer_id)
            if tj and c:
                drops.append(line(
                    c.name,
                    f"ONU: {text(p.onu_id)}; Splitter: {text(splitter.label)} "
                    f"Ratio: {splitter.ratio}; Port: {p.port_no}",
                    tj,
                    c,
                    "drop",
                ))

    kml = (HEAD + folder("TJ boxes", tjs) + folder("Customers", custs) + folder("OLTs", olts)
           + folder("Fiber cables", fibers) + folder("Drop cables", drops)
           + "</Document></kml>")

    db.session.add(ActivityLog(user_id=current_user.id, action="export_kml",
                               note=f"{len(nodes)} points"))
    notify_export_event(
        current_user,
        f"{current_user.name} downloaded a KML file ({len(nodes)} points)",
    )
    db.session.commit()
    return Response(kml.encode("utf-8"),
                    mimetype="application/vnd.google-earth.kml+xml",
                    headers={"Content-Disposition": "attachment; filename=fiber_network.kml"})