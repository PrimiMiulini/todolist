import os
from datetime import date, datetime, timedelta
from functools import wraps
from urllib.parse import quote_plus

from flask import (Flask, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import or_
from werkzeug.security import check_password_hash, generate_password_hash

# --------------------------------------------------------------------------
# Konfigurasi
# --------------------------------------------------------------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-ganti-di-produksi")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL") or (
    "mysql+pymysql://{u}:{p}@{h}:{port}/{d}?charset=utf8mb4".format(
        u=quote_plus(os.getenv("DB_USER", "root")),
        p=quote_plus(os.getenv("DB_PASSWORD", "")),
        h=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "3306"),
        d=os.getenv("DB_NAME", "todo_app"),
    )
)
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}

db = SQLAlchemy(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Masuk dulu untuk membuka halaman ini."
login_manager.login_message_category = "error"

ROLES = ("superadmin", "manager", "staff")
PRIORITIES = ("rendah", "sedang", "tinggi")
PRIORITY_ORDER = {"tinggi": 0, "sedang": 1, "rendah": 2}


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum(*ROLES, name="role_enum"), nullable=False)
    # Hanya dipakai untuk role staff: satu staff punya satu manager.
    manager_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, default=datetime.now, nullable=False)

    manager = db.relationship("User", remote_side=[id], foreign_keys=[manager_id])

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)


class Task(db.Model):
    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    deadline = db.Column(db.Date)
    priority = db.Column(
        db.Enum(*PRIORITIES, name="priority_enum"), nullable=False, default="sedang"
    )
    status = db.Column(
        db.Enum("belum", "selesai", name="status_enum"), nullable=False, default="belum"
    )
    assigned_to = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_by = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at = db.Column(db.DateTime, default=datetime.now, nullable=False)
    completed_at = db.Column(db.DateTime)

    assignee = db.relationship("User", foreign_keys=[assigned_to])
    creator = db.relationship("User", foreign_keys=[created_by])
    logs = db.relationship(
        "TaskLog",
        backref="task",
        cascade="all, delete-orphan",
        order_by="TaskLog.id",
    )

    @property
    def given_by_manager(self):
        """Tugas dari atasan = dibuat oleh orang lain, bukan staf itu sendiri."""
        return self.created_by != self.assigned_to

    @property
    def is_overdue(self):
        return (
            self.status == "belum"
            and self.deadline is not None
            and self.deadline < date.today()
        )


class TaskLog(db.Model):
    """Riwayat tugas. Nama disimpan sebagai teks supaya riwayat tetap terbaca
    walaupun akun yang terlibat sudah dihapus."""

    __tablename__ = "task_logs"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(
        db.Integer, db.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    action = db.Column(db.String(20), nullable=False)  # dibuat | dipindahkan | selesai
    by_name = db.Column(db.String(100), nullable=False)
    from_name = db.Column(db.String(100))
    to_name = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.now, nullable=False)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# --------------------------------------------------------------------------
# Helper
# --------------------------------------------------------------------------
def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def my_staff():
    """Daftar staf bawahan manager yang sedang login."""
    return (
        User.query.filter_by(role="staff", manager_id=current_user.id)
        .order_by(User.full_name)
        .all()
    )


def sort_tasks(tasks):
    return sorted(
        tasks,
        key=lambda t: (
            t.status == "selesai",
            t.deadline or date.max,
            PRIORITY_ORDER[t.priority],
        ),
    )


def add_log(task, action, from_user=None, to_user=None):
    db.session.add(
        TaskLog(
            task_id=task.id,
            action=action,
            by_name=current_user.full_name,
            from_name=from_user.full_name if from_user else None,
            to_name=to_user.full_name if to_user else None,
        )
    )


def can_view_task(task):
    if current_user.role == "superadmin":
        return True
    if task.assigned_to == current_user.id:
        return True
    return (
        current_user.role == "manager"
        and task.assignee.manager_id == current_user.id
    )


# --------------------------------------------------------------------------
# Autentikasi
# --------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Username atau password salah.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


@app.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old = request.form.get("old_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not current_user.check_password(old):
            flash("Password lama tidak cocok.", "error")
        elif len(new) < 6:
            flash("Password baru minimal 6 karakter.", "error")
        elif new != confirm:
            flash("Konfirmasi password tidak sama.", "error")
        else:
            current_user.set_password(new)
            db.session.commit()
            flash("Password berhasil diganti.", "ok")
            return redirect(url_for("dashboard"))
    return render_template("change_password.html")


# --------------------------------------------------------------------------
# Dashboard & tugas
# --------------------------------------------------------------------------
def scoped_data():
    """Tugas dan daftar staf yang boleh dilihat user yang sedang login."""
    if current_user.role == "superadmin":
        staff = User.query.filter_by(role="staff").order_by(User.full_name).all()
        tasks = Task.query.all()
    elif current_user.role == "manager":
        staff = my_staff()
        ids = [s.id for s in staff]
        tasks = Task.query.filter(Task.assigned_to.in_(ids)).all() if ids else []
    else:
        staff = []
        tasks = Task.query.filter_by(assigned_to=current_user.id).all()
    return tasks, staff


def format_duration(seconds):
    hours = seconds / 3600
    if hours < 1:
        return f"{max(1, round(seconds / 60))} menit"
    if hours < 24:
        return f"{hours:.1f} jam".replace(".", ",")
    return f"{hours / 24:.1f} hari".replace(".", ",")


@app.route("/")
@login_required
def dashboard():
    tasks, staff = scoped_data()
    done = [t for t in tasks if t.status == "selesai"]
    pending = [t for t in tasks if t.status == "belum"]
    stats = {
        "total": len(tasks),
        "belum": len(pending),
        "selesai": len(done),
        "terlambat": sum(t.is_overdue for t in pending),
        "persen": round(len(done) * 100 / len(tasks)) if tasks else 0,
    }

    durations = [
        (t.completed_at - t.created_at).total_seconds()
        for t in done
        if t.completed_at
    ]
    avg_time = format_duration(sum(durations) / len(durations)) if durations else None

    # Tugas selesai per hari, 7 hari terakhir
    today = date.today()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    per_day = {d: 0 for d in days}
    for t in done:
        if t.completed_at and t.completed_at.date() in per_day:
            per_day[t.completed_at.date()] += 1
    trend = [{"label": d.strftime("%d/%m"), "n": per_day[d]} for d in days]
    trend_max = max([x["n"] for x in trend] + [1])

    # Tugas belum selesai per prioritas
    prio = [
        {"name": p, "n": sum(t.priority == p for t in pending)}
        for p in ("tinggi", "sedang", "rendah")
    ]
    prio_max = max([x["n"] for x in prio] + [1])

    upcoming = sorted(
        [t for t in pending if t.deadline],
        key=lambda t: (t.deadline, PRIORITY_ORDER[t.priority]),
    )[:5]

    # Penyelesaian per staf. Hanya tugas dari manager yang dihitung, supaya
    # tugas harian buatan sendiri tidak menggelembungkan peringkat.
    per_staff = []
    for s in staff:
        mine = [t for t in tasks if t.assigned_to == s.id and t.given_by_manager]
        n_done = sum(t.status == "selesai" for t in mine)
        n_late = sum(t.is_overdue for t in mine)
        per_staff.append(
            {
                "user": s,
                "total": len(mine),
                "done": n_done,
                "late": n_late,
                "open": len(mine) - n_done - n_late,
                "rate": round(n_done * 100 / len(mine)) if mine else 0,
            }
        )
    per_staff = [r for r in per_staff if r["total"] > 0]
    leaderboard = sorted(
        [r for r in per_staff if r["done"] > 0],
        key=lambda r: (-r["done"], -r["rate"], r["user"].full_name),
    )[:5]

    return render_template(
        "dashboard.html",
        stats=stats,
        avg_time=avg_time,
        trend=trend,
        trend_max=trend_max,
        prio=prio,
        prio_max=prio_max,
        upcoming=upcoming,
        per_staff=per_staff,
        leaderboard=leaderboard,
    )


@app.route("/tasks")
@login_required
def task_list():
    tasks, staff = scoped_data()
    return render_template("tasks.html", tasks=sort_tasks(tasks), staff=staff)


@app.route("/tasks/new", methods=["GET", "POST"])
@roles_required("manager", "staff")
def task_new():
    staff = my_staff() if current_user.role == "manager" else []

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        priority = request.form.get("priority", "sedang")
        deadline_raw = request.form.get("deadline", "").strip()
        error = None

        deadline = None
        if deadline_raw:
            try:
                deadline = datetime.strptime(deadline_raw, "%Y-%m-%d").date()
            except ValueError:
                error = "Format deadline tidak valid."

        if not error and not title:
            error = "Judul tugas wajib diisi."
        if not error and priority not in PRIORITIES:
            error = "Prioritas tidak valid."

        assignee = current_user
        if not error and current_user.role == "manager":
            assignee = next(
                (s for s in staff if s.id == request.form.get("assigned_to", type=int)),
                None,
            )
            if assignee is None:
                error = "Pilih staf dari daftar bawahan Anda."

        if error:
            flash(error, "error")
            return render_template("task_form.html", staff=staff, form=request.form)

        task = Task(
            title=title,
            description=description or None,
            deadline=deadline,
            priority=priority,
            assigned_to=assignee.id,
            created_by=current_user.id,
        )
        db.session.add(task)
        db.session.flush()
        add_log(task, "dibuat", to_user=assignee)
        db.session.commit()
        flash("Tugas berhasil dibuat.", "ok")
        return redirect(url_for("task_list"))

    return render_template("task_form.html", staff=staff, form={})


@app.route("/tasks/<int:task_id>")
@login_required
def task_detail(task_id):
    task = Task.query.get_or_404(task_id)
    if not can_view_task(task):
        abort(403)
    return render_template("task_detail.html", task=task)


@app.route("/tasks/<int:task_id>/complete", methods=["POST"])
@roles_required("staff")
def task_complete(task_id):
    task = Task.query.get_or_404(task_id)
    if task.assigned_to != current_user.id:
        abort(403)
    if task.status == "belum":
        task.status = "selesai"
        task.completed_at = datetime.now()
        add_log(task, "selesai")
        db.session.commit()
        flash("Tugas ditandai selesai.", "ok")
    return redirect(url_for("task_list"))


@app.route("/tasks/<int:task_id>/move", methods=["POST"])
@roles_required("manager")
def task_move(task_id):
    task = Task.query.get_or_404(task_id)
    # Hanya tugas yang diberikan manager ini ke bawahannya.
    if task.created_by != current_user.id or task.assignee.manager_id != current_user.id:
        abort(403)
    if task.status == "selesai":
        flash("Tugas yang sudah selesai tidak bisa dipindahkan.", "error")
        return redirect(url_for("task_list"))

    target_id = request.form.get("to_staff_id", type=int)
    target = db.session.get(User, target_id) if target_id else None
    if (
        target is None
        or target.role != "staff"
        or target.manager_id != current_user.id
        or target.id == task.assigned_to
    ):
        flash("Staf tujuan harus bawahan Anda dan berbeda dari staf saat ini.", "error")
        return redirect(url_for("task_list"))

    old = task.assignee
    task.assigned_to = target.id
    add_log(task, "dipindahkan", from_user=old, to_user=target)
    db.session.commit()
    flash(f"Tugas dipindahkan dari {old.full_name} ke {target.full_name}.", "ok")
    return redirect(url_for("task_list"))


@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
@roles_required("superadmin", "manager")
def task_delete(task_id):
    task = Task.query.get_or_404(task_id)
    # Tugas pribadi staf tidak boleh dihapus oleh siapa pun selain pemiliknya.
    if not task.given_by_manager:
        abort(403)
    if current_user.role == "manager" and (
        task.created_by != current_user.id
        or task.assignee.manager_id != current_user.id
    ):
        abort(403)
    db.session.delete(task)
    db.session.commit()
    flash("Tugas dihapus.", "ok")
    return redirect(url_for("task_list"))


# --------------------------------------------------------------------------
# Manajemen akun (superadmin)
# --------------------------------------------------------------------------
@app.route("/users", methods=["GET", "POST"])
@roles_required("superadmin")
def users():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        manager_id = request.form.get("manager_id", type=int)
        manager = None
        error = None

        if not username or not full_name:
            error = "Username dan nama lengkap wajib diisi."
        elif role not in ROLES:
            error = "Role tidak valid."
        elif len(password) < 6:
            error = "Password minimal 6 karakter."
        elif User.query.filter_by(username=username).first():
            error = "Username sudah dipakai."
        elif role == "staff":
            manager = db.session.get(User, manager_id) if manager_id else None
            if manager is None or manager.role != "manager":
                error = "Staff harus punya manager. Pilih manager dari daftar."

        if error:
            flash(error, "error")
        else:
            user = User(
                username=username,
                full_name=full_name,
                role=role,
                manager_id=manager.id if manager else None,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash(f"Akun {username} berhasil dibuat.", "ok")
            return redirect(url_for("users"))

    all_users = User.query.order_by(User.role, User.full_name).all()
    managers = [u for u in all_users if u.role == "manager"]
    return render_template("users.html", users=all_users, managers=managers)


@app.route("/users/<int:user_id>/manager", methods=["POST"])
@roles_required("superadmin")
def user_set_manager(user_id):
    user = User.query.get_or_404(user_id)
    manager_id = request.form.get("manager_id", type=int)
    manager = db.session.get(User, manager_id) if manager_id else None
    if user.role != "staff" or manager is None or manager.role != "manager":
        flash("Pilih manager yang valid untuk staff ini.", "error")
    else:
        user.manager_id = manager.id
        db.session.commit()
        flash(f"Manager {user.full_name} diubah ke {manager.full_name}.", "ok")
    return redirect(url_for("users"))


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@roles_required("superadmin")
def user_delete(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("Akun yang sedang dipakai tidak bisa dihapus.", "error")
        return redirect(url_for("users"))

    # Hapus tugas yang terkait akun ini, lepaskan staf dari manager yang dihapus.
    for t in Task.query.filter(
        or_(Task.assigned_to == user.id, Task.created_by == user.id)
    ).all():
        db.session.delete(t)
    User.query.filter_by(manager_id=user.id).update({"manager_id": None})
    db.session.delete(user)
    db.session.commit()
    flash(f"Akun {user.username} dihapus.", "ok")
    return redirect(url_for("users"))


@app.errorhandler(403)
def forbidden(_):
    return render_template("403.html"), 403


# --------------------------------------------------------------------------
# CLI: buat tabel + superadmin pertama
# --------------------------------------------------------------------------
@app.cli.command("init-db")
def init_db():
    db.create_all()
    if not User.query.filter_by(role="superadmin").first():
        username = os.getenv("ADMIN_USERNAME", "admin")
        admin = User(username=username, full_name="Super Admin", role="superadmin")
        admin.set_password(os.getenv("ADMIN_PASSWORD", "admin123"))
        db.session.add(admin)
        db.session.commit()
        print(f"Superadmin dibuat: {username}. Segera ganti passwordnya setelah login.")
    print("Database siap.")


if __name__ == "__main__":
    app.run(debug=True)
