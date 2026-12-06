from collections import Counter
from datetime import date, timedelta
from urllib.parse import urlencode

from flask import Blueprint, abort, current_app, render_template, request
from flask_login import current_user, login_required

from models import ActivityLog, Team, User
from utils import local_today, utc_bounds

bp = Blueprint("reports", __name__, url_prefix="/reports")

COLUMNS = [
    ("New TJ/OLT", {"add_tj", "add_olt"}),
    ("Customer point", {"add_customer"}),
    ("Connection", {"connect_customer"}),
    ("Cable", {"add_link"}),
    ("Splice", {"splice"}),
    ("Cut/Damaged", {"core_cut", "core_damaged"}),
]

LABELS = {
    "add_tj": "Added TJ", "add_olt": "Added OLT", "add_customer": "Added customer point",
    "add_link": "Added cable", "splice": "Core splice", "unsplice": "Removed splice",
    "connect_customer": "Customer connection", "update_customer": "Changed connection information",
    "move_node": "Moved location", "delete_node": "Deleted point", "delete_link": "Deleted cable",
    "core_cut": "Marked core cut", "core_damaged": "Marked core damaged", "core_free": "Resolved core",
    "export_kml": "Downloaded KML",
    "login": "Logged in",
    "logout": "Logged out",
}


def parse_range(offset):
    today = local_today(offset)
    rng = request.args.get("range", "today")
    if rng == "week":
        return rng, today - timedelta(days=6), today
    if rng == "custom":
        try:
            start = date.fromisoformat(request.args.get("from", ""))
            end = date.fromisoformat(request.args.get("to", ""))
        except ValueError:
            return "today", today, today
        if end < start:
            start, end = end, start
        return rng, start, end
    return "today", today, today


@bp.route("/")
@login_required
def report():
    if not current_user.is_admin:
        abort(403)
    offset = current_app.config["UTC_OFFSET_HOURS"]
    rng, start, end = parse_range(offset)
    s_utc, e_utc = utc_bounds(start, end, offset)

    team_id = request.args.get("team", type=int)
    show_all = request.args.get("all") == "1"
    detail_uid = request.args.get("user", type=int)

    uq = User.query
    if not show_all:
        uq = uq.filter_by(is_active_user=True)
    if team_id:
        uq = uq.filter_by(team_id=team_id)
    users = uq.order_by(User.name).all()
    ids = [u.id for u in users]

    logs = []
    if ids:
        logs = (ActivityLog.query
                .filter(ActivityLog.created_at >= s_utc, ActivityLog.created_at < e_utc,
                        ActivityLog.user_id.in_(ids))
                .order_by(ActivityLog.id.desc()).all())

    team_names = {t.id: t.name for t in Team.query.all()}
    rows = []
    for u in users:
        mine = [l for l in logs if l.user_id == u.id]
        acts = Counter(l.action for l in mine)
        rows.append(dict(user=u, team=team_names.get(u.team_id, "No team"),
                         cells=[sum(acts[a] for a in s) for _, s in COLUMNS],
                         total=len(mine)))

    by_team = {}
    for r in rows:
        t = by_team.setdefault(r["team"], [0] * (len(COLUMNS) + 1))
        for i, v in enumerate(r["cells"]):
            t[i] += v
        t[-1] += r["total"]

    unames = {u.id: u.name for u in users}
    shift = timedelta(hours=offset)
    detail = [dict(time=(l.created_at + shift).strftime("%m-%d %H:%M"),
                   user=unames.get(l.user_id, "-"),
                   action=LABELS.get(l.action, l.action), note=l.note or "")
              for l in logs if not detail_uid or l.user_id == detail_uid][:200]

    base_qs = urlencode({k: v for k, v in request.args.items() if k != "user"})
    return render_template(
        "reports.html", rng=rng, start=start, end=end,
        teams=Team.query.order_by(Team.name).all(), team_id=team_id,
        show_all=show_all, col_names=[c for c, _ in COLUMNS], rows=rows,
        by_team=by_team, detail=detail, detail_uid=detail_uid, base_qs=base_qs)