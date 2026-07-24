from datetime import datetime
from functools import wraps
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, send_from_directory, session, url_for
import pymysql
from pymysql.cursors import DictCursor
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
env_file = BASE_DIR / ".env"
if not env_file.exists():
    env_file = BASE_DIR / "resolvedesk.env"
load_dotenv(env_file)
UPLOAD_DIR = BASE_DIR / "uploads"
DATABASE = BASE_DIR / "complaints.db"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "pdf"}
DB_DRIVER = os.getenv("DB_DRIVER", "sqlite").lower()

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-before-production"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

DEMO_USERS = {
    "user": {"username": "rishi", "password": "user123", "name": "Rishi Jha", "initials": "RJ"},
    "admin": {"username": "admin", "password": "admin123", "name": "ResolveDesk Admin", "initials": "AD"},
}


def db():
    if "db" not in g:
        g.db = connect_database()
    return g.db


class MySQLConnection:
    def __init__(self):
        self.connection = pymysql.connect(
            host=os.getenv("DB_HOST", "127.0.0.1"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "resolve desk"),
            cursorclass=DictCursor,
            autocommit=False,
        )

    def execute(self, query, parameters=()):
        cursor = self.connection.cursor()
        cursor.execute(query.replace("?", "%s"), parameters)
        return cursor

    def executemany(self, query, parameters):
        cursor = self.connection.cursor()
        cursor.executemany(query.replace("?", "%s"), parameters)
        return cursor

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


def connect_database():
    if DB_DRIVER == "mysql":
        return MySQLConnection()
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


@app.teardown_appcontext
def close_db(error=None):
    connection = g.pop("db", None)
    if connection:
        connection.close()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def init_database():
    UPLOAD_DIR.mkdir(exist_ok=True)
    connection = connect_database()
    if DB_DRIVER == "mysql":
        schema = (BASE_DIR / "schema_mysql.sql").read_text(encoding="utf-8")
        for statement in schema.split(";"):
            if statement.strip():
                connection.execute(statement)
    else:
        connection.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
    count_row = connection.execute("SELECT COUNT(*) AS total FROM complaints").fetchone()
    count = count_row["total"] if DB_DRIVER == "mysql" else count_row[0]
    if not count:
        seed = [
            ("VPN access drops every few minutes", "Connection disconnects while working remotely.", "IT Support", "High", "In Progress", "Arjun Mehta", "AM", "2026-07-22 10:24:00"),
            ("Air conditioning not working - Floor 3", "The east wing is unusually warm.", "Facilities", "High", "Open", "Priya Shah", "PS", "2026-07-22 09:10:00"),
            ("Request for ergonomic keyboard", "Keyboard requested to support workstation ergonomics.", "IT Support", "Low", "Resolved", "Dev Kumar", "DK", "2026-07-21 14:00:00"),
            ("Update bank details in payroll", "Need help updating account details before payroll closure.", "Human Resources", "Medium", "Resolved", "Meera Nair", "MN", "2026-07-21 11:35:00"),
            ("Meeting room projector flickering", "Projector intermittently flickers during presentations.", "Facilities", "Medium", "Open", "Kabir Singh", "KS", "2026-07-19 15:40:00"),
        ]
        connection.executemany("""INSERT INTO complaints
            (title, description, category, priority, status, employee_name, employee_initials, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", seed)
    connection.commit()
    connection.close()


@app.context_processor
def globals_for_templates():
    account = DEMO_USERS.get(session.get("role"))
    return {"now": datetime.now(), "account": account, "role": session.get("role")}


@app.template_filter('date')
def format_date(value):
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    return value or ""


def login_required(role=None):
    def decorator(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            if not session.get("role"):
                return redirect(url_for("admin_login" if role == "admin" else "user_login"))
            if role and session.get("role") != role:
                return redirect(url_for("admin_dashboard" if session.get("role") == "admin" else "user_dashboard"))
            return view(*args, **kwargs)

        return wrapped_view

    return decorator


def render_login(role, error=None):
    return render_template("login.html", role=role, account=DEMO_USERS[role], error=error)


@app.route("/login/user", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        account = DEMO_USERS["user"]
        if request.form.get("username", "").strip().lower() == account["username"] and request.form.get("password", "") == account["password"]:
            session.clear()
            session["role"] = "user"
            return redirect(url_for("user_dashboard"))
        return render_login("user", "Invalid employee username or password.")
    return render_login("user")


@app.route("/login/admin", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        account = DEMO_USERS["admin"]
        if request.form.get("username", "").strip().lower() == account["username"] and request.form.get("password", "") == account["password"]:
            session.clear()
            session["role"] = "admin"
            return redirect(url_for("admin_dashboard"))
        return render_login("admin", "Invalid administrator username or password.")
    return render_login("admin")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    # Show a confirmation on GET, perform logout on POST
    if request.method == "POST":
        session.clear()
        flash("You have been signed out.", "success")
        return redirect(url_for("user_login"))
    return render_template("logout.html")


@app.route("/")
def dashboard():
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))
    if session.get("role") == "user":
        return redirect(url_for("user_dashboard"))
    return redirect(url_for("user_login"))


@app.route("/admin/dashboard")
@login_required("admin")
def admin_dashboard():
    connection = db()
    totals = connection.execute("""SELECT COUNT(*) AS total,
        SUM(status = 'Open') AS open_count, SUM(status = 'In Progress') AS progress_count,
        SUM(status = 'Resolved') AS resolved_count FROM complaints""").fetchone()
    recent = connection.execute("SELECT * FROM complaints ORDER BY created_at DESC LIMIT 5").fetchall()
    category_rows = connection.execute("SELECT category, COUNT(*) AS count FROM complaints GROUP BY category ORDER BY count DESC").fetchall()
    return render_template("dashboard.html", totals=totals, recent=recent, category_rows=category_rows)


@app.route("/user/dashboard")
@login_required("user")
def user_dashboard():
    connection = db()
    account = DEMO_USERS["user"]
    totals = connection.execute("""SELECT COUNT(*) AS total,
        SUM(status = 'Open') AS open_count, SUM(status = 'In Progress') AS progress_count,
        SUM(status = 'Resolved') AS resolved_count FROM complaints WHERE employee_name = ?""", (account["name"],)).fetchone()
    recent = connection.execute("SELECT * FROM complaints WHERE employee_name = ? ORDER BY created_at DESC LIMIT 5", (account["name"],)).fetchall()
    return render_template("user_dashboard.html", totals=totals, recent=recent)


@app.route("/about")
@login_required()
def about():
    return render_template("info.html", page_title="About ResolveDesk", intro="ResolveDesk is your internal issue tracking hub for employees and support teams.", sections=[
        ("A single source of truth", "All requests are recorded in one shared system, so teams stop chasing emails and duplicates."),
        ("Visible progress", "Every issue shows its current status, priority, and owner so employees know when work has started and when it’s done."),
        ("Designed for teams", "IT, facilities, HR, finance, and operations can collaborate in the same portal with clear accountability."),
        ("Actionable insights", "Built-in reporting highlights the most common request types and helps leaders improve response times."),
    ])


@app.route("/how-it-works")
@login_required()
def how_it_works():
    return render_template("info.html", page_title="How it works", intro="ResolveDesk keeps issue handling fast, clear, and consistent for every request.", sections=[
        ("Submit your request", "Choose the right category, add a brief title, and share the full details so support teams understand the problem immediately."),
        ("Review and prioritise", "The support team reviews each new request, sets the correct priority, and assigns it to the right resolver."),
        ("Track progress", "Status updates move issues from Open to In Progress to Resolved, keeping requesters informed at every step."),
        ("Resolve and improve", "Once completed, the issue is closed and the reports page makes it easy to spot trends and reduce repeat problems."),
    ])


@app.route("/support")
@login_required()
def support():
    return render_template("info.html", page_title="Support centre", intro="Need help using ResolveDesk or want to report a system issue? Start here.", sections=[
        ("Check existing requests", "Before submitting, look for a similar issue to avoid duplicate work and get a faster answer."),
        ("Provide clear details", "Use a descriptive title, category, and attachments so the support team can act quickly and accurately."),
        ("Urgent requests", "If your issue is preventing work, select a higher priority and follow up with your local support contact."),
        ("Need platform help?", "For login, access, or account support, contact IT Support or your administrator with the issue link."),
    ])


@app.route("/issues")
@login_required("admin")
def issues():
    query = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    priority = request.args.get("priority", "")
    clauses, parameters = [], []
    if query:
        clauses.append("(title LIKE ? OR employee_name LIKE ? OR CAST(id AS TEXT) LIKE ?)")
        parameters.extend([f"%{query}%"] * 3)
    if status:
        clauses.append("status = ?")
        parameters.append(status)
    if priority:
        clauses.append("priority = ?")
        parameters.append(priority)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db().execute(f"SELECT * FROM complaints {where} ORDER BY created_at DESC", parameters).fetchall()
    return render_template("issues.html", issues=rows, filters={"q": query, "status": status, "priority": priority}, page_title="All issues")


@app.route("/my-issues")
@login_required("user")
def my_issues():
    """Display the complaints raised by the current employee."""
    rows = db().execute(
        "SELECT * FROM complaints WHERE employee_name = ? ORDER BY created_at DESC",
        (DEMO_USERS["user"]["name"],),
    ).fetchall()
    return render_template(
        "issues.html",
        issues=rows,
        filters={"q": DEMO_USERS["user"]["name"], "status": "", "priority": ""},
        page_title="My issues",
    )


@app.route("/raise", methods=["GET", "POST"])
@login_required("user")
def raise_issue():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "Other")
        priority = request.form.get("priority", "Medium")
        if not title or not description:
            flash("Please provide an issue title and description.", "error")
            return render_template("raise.html")
        attachment = request.files.get("attachment")
        attachment_name = None
        if attachment and attachment.filename:
            if not allowed_file(attachment.filename):
                flash("Use PNG, JPG, GIF, WEBP, or PDF attachments only.", "error")
                return render_template("raise.html")
            attachment_name = f"{uuid4().hex}_{secure_filename(attachment.filename)}"
            attachment.save(UPLOAD_DIR / attachment_name)
        db().execute("""INSERT INTO complaints
            (title, description, category, priority, status, employee_name, employee_initials, attachment, created_at)
            VALUES (?, ?, ?, ?, 'Open', ?, ?, ?, ?)""",
            (title, description, category, priority, DEMO_USERS["user"]["name"], DEMO_USERS["user"]["initials"], attachment_name, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        db().commit()
        flash("Your issue has been submitted successfully.", "success")
        return redirect(url_for("my_issues"))
    return render_template("raise.html")


@app.post("/issues/<int:issue_id>/status")
@login_required("admin")
def update_status(issue_id):
    status = request.form.get("status")
    if status not in {"Open", "In Progress", "Resolved"}:
        abort(400)
    db().execute("UPDATE complaints SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (status, issue_id))
    db().commit()
    flash(f"Issue #{issue_id} updated to {status}.", "success")
    return redirect(request.referrer or url_for("issues"))


@app.route("/reports")
@login_required("admin")
def reports():
    connection = db()
    status_data = connection.execute("SELECT status, COUNT(*) AS count FROM complaints GROUP BY status").fetchall()
    priority_data = connection.execute("SELECT priority, COUNT(*) AS count FROM complaints GROUP BY priority").fetchall()
    category_data = connection.execute("SELECT category, COUNT(*) AS count FROM complaints GROUP BY category ORDER BY count DESC").fetchall()
    total_row = connection.execute("SELECT COUNT(*) AS total FROM complaints").fetchone()
    total = total_row["total"] if DB_DRIVER == "mysql" else total_row[0]
    
    # Convert Row/Dict objects to tuples for Jinja2 template access by index
    # Works for both SQLite Row objects and MySQL DictCursor results
    def row_to_tuple(row):
        return tuple(row) if not isinstance(row, dict) else tuple(row.values())
    
    status_data = [row_to_tuple(row) for row in status_data]
    priority_data = [row_to_tuple(row) for row in priority_data]
    category_data = [row_to_tuple(row) for row in category_data]
    
    return render_template("reports.html", status_data=status_data, priority_data=priority_data, category_data=category_data, total=total)


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


if __name__ == "__main__":
    init_database()
    app.run(debug=True)
