

from flask import Flask, render_template, redirect, url_for, flash, request, session, abort
import sqlite3
import os
import qrcode
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "secret-key"

DB = "database.db"
QR_FOLDER = "static/qrcodes"

os.makedirs(QR_FOLDER, exist_ok=True)

# ---------------- DB ----------------

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS qrcodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT,
            data TEXT,
            file TEXT
        )
    """)

    conn.commit()
    conn.close()


init_db()

# ---------------- AUTH ----------------

def current_user():
    return session.get("user_id")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if len(username) < 4:
            flash("Uživatelské jméno musí mít minimálně 4 znaky.", "danger")
            return render_template("register.html")

        if len(username) > 30:
            flash("Uživatelské jméno je příliš dlouhé.", "danger")
            return render_template("register.html")

        if len(password) < 4:
            flash("Heslo je příliš krátké.", "danger")
            return render_template("register.html")

        conn = get_db()

        try:
            conn.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, generate_password_hash(password))
            )

            conn.commit()

        except sqlite3.IntegrityError:
            flash("Tento uživatel již existuje.", "danger")
            return render_template("register.html")

        except sqlite3.Error:
            flash("Chyba databáze.", "danger")
            return render_template("register.html")

        finally:
            conn.close()

        flash("Registrace proběhla úspěšně.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (username,)
        ).fetchone()

        conn.close()

        if not user:
            flash("Uživatel neexistuje.", "danger")
            return render_template("login.html")

        if not check_password_hash(user["password"], password):
            flash("Špatné heslo.", "danger")
            return render_template("login.html")

        session["user_id"] = user["id"]

        flash("Přihlášení úspěšné.", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():

    session.clear()

    flash("Byl jste odhlášen.", "info")

    return redirect(url_for("index"))

# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
def dashboard():

    if not current_user():
        return redirect(url_for("login"))

    conn = get_db()

    qrs = conn.execute(
        "SELECT * FROM qrcodes WHERE user_id=?",
        (current_user(),)
    ).fetchall()

    conn.close()

    return render_template("dashboard.html", qrs=qrs)

# ---------------- CREATE QR ----------------

@app.route("/create", methods=["GET", "POST"])
def create():

    if not current_user():
        return redirect(url_for("login"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        data = request.form.get("data", "").strip()

        if not name or not data:
            flash("Vyplňte všechna pole.", "danger")
            return render_template("new_qr.html")

        if len(name) > 50:
            flash("Název je příliš dlouhý.", "danger")
            return render_template("new_qr.html")

        if len(data) > 2000:
            flash("Text QR kódu je příliš dlouhý.", "danger")
            return render_template("new_qr.html")

        filename = f"{current_user()}_{name}.png".replace(" ", "_")

        path = os.path.join(QR_FOLDER, filename)

        try:
            img = qrcode.make(data)
            img.save(path)

            conn = get_db()

            conn.execute(
                "INSERT INTO qrcodes (user_id, name, data, file) VALUES (?, ?, ?, ?)",
                (current_user(), name, data, filename)
            )

            conn.commit()
            conn.close()

        except Exception:
            flash("Chyba při vytváření QR kódu.", "danger")
            return render_template("new_qr.html")

        flash("QR kód byl vytvořen.", "success")

        return redirect(url_for("dashboard"))

    return render_template("new_qr.html")

# ---------------- DELETE QR ----------------

@app.route("/delete_qr/<int:qr_id>")
def delete_qr(qr_id):

    if not current_user():
        return redirect(url_for("login"))

    conn = get_db()

    qr = conn.execute(
        "SELECT * FROM qrcodes WHERE id=? AND user_id=?",
        (qr_id, current_user())
    ).fetchone()

    if not qr:
        abort(404)

    try:
        os.remove(os.path.join(QR_FOLDER, qr["file"]))
    except FileNotFoundError:
        pass

    conn.execute(
        "DELETE FROM qrcodes WHERE id=?",
        (qr_id,)
    )

    conn.commit()
    conn.close()

    flash("QR kód byl odstraněn.", "info")

    return redirect(url_for("dashboard"))

# ---------------- DELETE ACCOUNT ----------------

@app.route("/delete_account")
def delete_account():

    if not current_user():
        return redirect(url_for("login"))

    conn = get_db()

    qrs = conn.execute(
        "SELECT * FROM qrcodes WHERE user_id=?",
        (current_user(),)
    ).fetchall()

    for qr in qrs:
        try:
            os.remove(os.path.join(QR_FOLDER, qr["file"]))
        except FileNotFoundError:
            pass

    conn.execute(
        "DELETE FROM qrcodes WHERE user_id=?",
        (current_user(),)
    )

    conn.execute(
        "DELETE FROM users WHERE id=?",
        (current_user(),)
    )

    conn.commit()
    conn.close()

    session.clear()

    flash("Účet byl odstraněn.", "info")

    return redirect(url_for("index"))

# ---------------- ERRORS ----------------

@app.errorhandler(404)
def e404(e):
    return render_template("404.html"), 404


@app.errorhandler(500)
def e500(e):
    return render_template("500.html"), 500

# ---------------- RUN ----------------

if __name__ == "__main__":
    app.run(debug=True)