
import json
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, abort, g
)

from flask_login import (
    LoginManager, UserMixin, login_user,
    logout_user, login_required, current_user
)

from werkzeug.security import (
    generate_password_hash, check_password_hash
)

from config import Config

app = Flask(__name__)
app.config.from_object(Config)

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db:
        db.close()

def init_db():
    db = sqlite3.connect(app.config["DATABASE"])

    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS polls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            description TEXT,
            options TEXT NOT NULL,
            created_by INTEGER,
            opening_date TEXT NOT NULL,
            closing_date TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(created_by) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            poll_id INTEGER NOT NULL,
            selected_option TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(user_id, poll_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(poll_id) REFERENCES polls(id)
        );
    """)

    db.commit()
    db.close()

init_db()

login_manager = LoginManager(app)
login_manager.login_view = "login"

def utcnow():
    return datetime.now(timezone.utc)

def to_db(value):
    return value.isoformat()

def from_db(value):
    return datetime.fromisoformat(value)

def poll_from_row(row):
    if not row:
        return None

    poll = dict(row)
    poll["_id"] = str(poll.pop("id"))
    poll["options"] = json.loads(poll["options"])
    poll["opening_date"] = from_db(poll["opening_date"])
    poll["closing_date"] = from_db(poll["closing_date"])
    poll["created_at"] = from_db(poll["created_at"])
    return poll

def get_poll(poll_id):
    row = get_db().execute(
        "SELECT * FROM polls WHERE id=?",
        (poll_id,)
    ).fetchone()

    return poll_from_row(row)

def poll_status(poll):
    now = utcnow()

    if now < poll["opening_date"]:
        return "upcoming"

    if now >= poll["closing_date"]:
        return "closed"

    return "active"

def user_has_voted(user_id, poll_id):
    return get_db().execute(
        "SELECT 1 FROM votes WHERE user_id=? AND poll_id=?",
        (user_id, poll_id)
    ).fetchone() is not None

def vote_count(poll_id):
    return get_db().execute(
        "SELECT COUNT(*) FROM votes WHERE poll_id=?",
        (poll_id,)
    ).fetchone()[0]

class User(UserMixin):
    def __init__(self, row):
        self.id = str(row["id"])
        self.name = row["name"]
        self.email = row["email"]
        self.role = row["role"]

@login_manager.user_loader
def load_user(user_id):
    row = get_db().execute(
        "SELECT * FROM users WHERE id=?",
        (user_id,)
    ).fetchone()

    return User(row) if row else None

def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)

        return view(*args, **kwargs)

    return wrapper

@app.context_processor
def helpers():
    return {
        "poll_status": poll_status,
        "now_utc": utcnow
    }

@app.route("/")
def index():
    rows = get_db().execute(
        "SELECT * FROM polls ORDER BY created_at DESC LIMIT 6"
    ).fetchall()

    polls = [poll_from_row(row) for row in rows]

    for poll in polls:
        poll["status"] = poll_status(poll)
        poll["has_voted"] = (
            current_user.is_authenticated
            and user_has_voted(current_user.id, poll["_id"])
        )

    return render_template("index.html", polls=polls)

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 8:
            flash("Enter valid details and an 8-character password.", "danger")
        else:
            try:
                db = get_db()

                db.execute("""
                    INSERT INTO users
                    (name, email, password, role, created_at)
                    VALUES (?, ?, ?, 'user', ?)
                """, (
                    name,
                    email,
                    generate_password_hash(password),
                    to_db(utcnow())
                ))

                db.commit()

                flash("Account created successfully.", "success")
                return redirect(url_for("login"))

            except sqlite3.IntegrityError:
                flash("Email already registered.", "warning")

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        row = get_db().execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()

        if row and check_password_hash(row["password"], password):
            login_user(User(row))

            flash("Login successful.", "success")

            if row["role"] == "admin":
                return redirect(url_for("admin_dashboard"))

            return redirect(url_for("dashboard"))

        flash("Incorrect email or password.", "danger")

    return render_template("login.html")

@app.post("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out successfully.", "info")
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    rows = get_db().execute(
        "SELECT * FROM polls ORDER BY created_at DESC"
    ).fetchall()

    polls = [poll_from_row(row) for row in rows]

    for poll in polls:
        poll["status"] = poll_status(poll)
        poll["has_voted"] = user_has_voted(
            current_user.id, poll["_id"]
        )
        poll["vote_count"] = vote_count(poll["_id"])

    history_rows = get_db().execute("""
        SELECT votes.*, polls.question
        FROM votes
        JOIN polls ON votes.poll_id = polls.id
        WHERE votes.user_id=?
        ORDER BY votes.created_at DESC
        LIMIT 8
    """, (current_user.id,)).fetchall()

    history = [dict(row) for row in history_rows]

    return render_template(
        "dashboard.html",
        polls=polls,
        history=history
    )

@app.route("/poll/<poll_id>")
def poll_detail(poll_id):
    poll = get_poll(poll_id)

    if not poll:
        abort(404)

    poll["status"] = poll_status(poll)

    already_voted = (
        current_user.is_authenticated
        and user_has_voted(current_user.id, poll_id)
    )

    return render_template(
        "poll_details.html",
        poll=poll,
        already_voted=already_voted,
        total=vote_count(poll_id)
    )

@app.post("/poll/<poll_id>/vote")
@login_required
def cast_vote(poll_id):
    poll = get_poll(poll_id)

    if not poll:
        abort(404)

    if poll_status(poll) != "active":
        flash("Poll is not open.", "warning")
        return redirect(url_for("poll_detail", poll_id=poll_id))

    selected = request.form.get("option", "")

    if selected not in poll["options"]:
        flash("Select a valid option.", "danger")
        return redirect(url_for("poll_detail", poll_id=poll_id))

    try:
        db = get_db()

        db.execute("""
            INSERT INTO votes
            (user_id, poll_id, selected_option, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            current_user.id,
            poll_id,
            selected,
            to_db(utcnow())
        ))

        db.commit()

        flash("Your vote has been recorded.", "success")

    except sqlite3.IntegrityError:
        flash("You have already voted.", "warning")

    return redirect(url_for("results", poll_id=poll_id))

def get_results(poll):
    rows = get_db().execute("""
        SELECT selected_option, COUNT(*) AS amount
        FROM votes
        WHERE poll_id=?
        GROUP BY selected_option
    """, (poll["_id"],)).fetchall()

    counts = {
        row["selected_option"]: row["amount"]
        for row in rows
    }

    total = sum(counts.values())

    results = []

    for option in poll["options"]:
        count = counts.get(option, 0)

        results.append({
            "option": option,
            "votes": count,
            "percent": round(count / total * 100, 1) if total else 0
        })

    return results, total

@app.route("/poll/<poll_id>/results")
def results(poll_id):
    poll = get_poll(poll_id)

    if not poll:
        abort(404)

    rows, total = get_results(poll)

    return render_template(
        "results.html",
        poll=poll,
        rows=rows,
        total=total
    )

@app.route("/admin")
@admin_required
def admin_dashboard():
    rows = get_db().execute(
        "SELECT * FROM polls ORDER BY created_at DESC"
    ).fetchall()

    polls = [poll_from_row(row) for row in rows]

    for poll in polls:
        poll["status"] = poll_status(poll)
        poll["vote_count"] = vote_count(poll["_id"])

    db = get_db()

    stats = {
        "users": db.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0],

        "polls": db.execute(
            "SELECT COUNT(*) FROM polls"
        ).fetchone()[0],

        "votes": db.execute(
            "SELECT COUNT(*) FROM votes"
        ).fetchone()[0],

        "active": sum(
            p["status"] == "active" for p in polls
        ),

        "upcoming": sum(
            p["status"] == "upcoming" for p in polls
        ),

        "closed": sum(
            p["status"] == "closed" for p in polls
        )
    }

    recent_votes = db.execute("""
        SELECT votes.*, users.name AS user_name,
               polls.question AS poll_question
        FROM votes
        JOIN users ON votes.user_id=users.id
        JOIN polls ON votes.poll_id=polls.id
        ORDER BY votes.created_at DESC
        LIMIT 8
    """).fetchall()

    return render_template(
        "admin_dashboard.html",
        polls=polls,
        stats=stats,
        recent_votes=recent_votes
    )

def parse_datetime(value):
    return datetime.strptime(
        value, "%Y-%m-%dT%H:%M"
    ).replace(tzinfo=timezone.utc)

@app.route("/admin/polls/new", methods=["GET", "POST"])
@admin_required
def create_poll():
    if request.method == "POST":
        question = request.form.get("question", "").strip()
        description = request.form.get("description", "").strip()

        options = [
            x.strip()
            for x in request.form.getlist("options")
            if x.strip()
        ]

        try:
            opening = parse_datetime(
                request.form.get("opening_date", "")
            )

            closing = parse_datetime(
                request.form.get("closing_date", "")
            )

            if (
                not question
                or len(options) < 2
                or len(set(options)) != len(options)
                or closing <= opening
            ):
                raise ValueError

            db = get_db()

            db.execute("""
                INSERT INTO polls
                (question, description, options, created_by,
                 opening_date, closing_date, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                question,
                description,
                json.dumps(options),
                current_user.id,
                to_db(opening),
                to_db(closing),
                to_db(utcnow())
            ))

            db.commit()

            flash("Poll created successfully.", "success")
            return redirect(url_for("admin_dashboard"))

        except ValueError:
            flash("Check your question, options and dates.", "danger")

    return render_template("create_poll.html", poll=None)

@app.route("/admin/polls/<poll_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_poll(poll_id):
    poll = get_poll(poll_id)

    if not poll:
        abort(404)

    if request.method == "POST":
        question = request.form.get("question", "").strip()
        description = request.form.get("description", "").strip()

        options = [
            x.strip()
            for x in request.form.getlist("options")
            if x.strip()
        ]

        try:
            opening = parse_datetime(
                request.form.get("opening_date", "")
            )

            closing = parse_datetime(
                request.form.get("closing_date", "")
            )

            if (
                not question
                or len(options) < 2
                or len(set(options)) != len(options)
                or closing <= opening
            ):
                raise ValueError

            db = get_db()

            db.execute("""
                UPDATE polls
                SET question=?, description=?, options=?,
                    opening_date=?, closing_date=?
                WHERE id=?
            """, (
                question,
                description,
                json.dumps(options),
                to_db(opening),
                to_db(closing),
                poll_id
            ))

            db.commit()

            flash("Poll updated.", "success")
            return redirect(url_for("admin_dashboard"))

        except ValueError:
            flash("Check your poll details.", "danger")

    return render_template("create_poll.html", poll=poll)

@app.post("/admin/polls/<poll_id>/delete")
@admin_required
def delete_poll(poll_id):
    db = get_db()

    db.execute(
        "DELETE FROM votes WHERE poll_id=?",
        (poll_id,)
    )

    db.execute(
        "DELETE FROM polls WHERE id=?",
        (poll_id,)
    )

    db.commit()

    flash("Poll deleted.", "info")
    return redirect(url_for("admin_dashboard"))

@app.errorhandler(403)
def forbidden(error):
    return render_template(
        "error.html",
        code=403,
        message="You do not have permission to view this page."
    ), 403

@app.errorhandler(404)
def not_found(error):
    return render_template(
        "error.html",
        code=404,
        message="Page not found."
    ), 404

@app.cli.command("create-admin")
def create_admin():
    import getpass

    name = input("Admin name: ").strip()
    email = input("Admin email: ").strip().lower()
    password = getpass.getpass("Admin password: ")

    if not name or not email or len(password) < 8:
        print("Enter valid details and an 8-character password.")
        return

    try:
        db = get_db()

        db.execute("""
            INSERT INTO users
            (name, email, password, role, created_at)
            VALUES (?, ?, ?, 'admin', ?)
        """, (
            name,
            email,
            generate_password_hash(password),
            to_db(utcnow())
        ))

        db.commit()
        print("Administrator created successfully.")

    except sqlite3.IntegrityError:
        print("Email already exists.")

if __name__ == "__main__":
    app.run(debug=True)
