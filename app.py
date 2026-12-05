
import calendar
from datetime import date
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Flask, render_template, request, redirect, session

app = Flask(__name__)
app.secret_key = "sams_demo_secret"

DATABASE = "sams.db"


# DATABASE CONNECTION
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# CREATE DATABASE TABLES
def init_db():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            student_id TEXT UNIQUE NOT NULL,
            course TEXT NOT NULL,
            password_hash TEXT
        )
    """)

    # Add password column to existing databases
    columns = [
        row["name"] for row in
        conn.execute("PRAGMA table_info(students)").fetchall()
    ]

    if "password_hash" not in columns:
        conn.execute(
            "ALTER TABLE students ADD COLUMN password_hash TEXT"
        )

    # Assign unique passwords to existing students
    students = conn.execute(
        "SELECT id, name, password_hash FROM students"
    ).fetchall()

    for student in students:
        stored_password = student["password_hash"]

        if (
            not stored_password
            or check_password_hash(stored_password, "student123")
        ):
            new_password = student["name"].replace(" ", "") + "123"

            conn.execute("""
                UPDATE students
                SET password_hash = ?
                WHERE id = ?
            """, (
                generate_password_hash(new_password),
                student["id"]
            ))

    conn.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_db_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (student_db_id) REFERENCES students(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS marks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_db_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            marks INTEGER NOT NULL,
            FOREIGN KEY (student_db_id) REFERENCES students(id)
        )
    """)

    conn.commit()
    conn.close()


# HOME PAGE
@app.route("/")
def home():
    return render_template("login.html")


# PUBLIC STUDENT REGISTRATION DISABLED
@app.route("/register", methods=["GET", "POST"])
def register():
    return redirect("/student-login")


# STUDENT LOGIN
@app.route("/student-login", methods=["GET", "POST"])
def student_login():

    if request.method == "POST":

        username = request.form["username"].strip()
        password = request.form["password"]

        conn = get_db()

        student = conn.execute(
            "SELECT * FROM students WHERE student_id = ?",
            (username,)
        ).fetchone()

        valid = False

        if student:
            stored_password = student["password_hash"]

            if stored_password:
                valid = check_password_hash(
                    stored_password, password
                )

            else:
                # Old accounts can still use the old password
                valid = password == "student123"

                if valid:
                    conn.execute("""
                        UPDATE students
                        SET password_hash = ?
                        WHERE id = ?
                    """, (
                        generate_password_hash(
                            student["name"].replace(" ", "") + "123"
                        ),
                        student["id"]
                    ))
                    conn.commit()

        conn.close()

        if student and valid:
            session["student"] = username
            return redirect("/student-dashboard")

        return "Invalid Student ID or Password!"

    return render_template("student_login.html")


# STUDENT DASHBOARD
@app.route("/student-dashboard")
def student_dashboard():

    if "student" not in session:
        return redirect("/student-login")

    conn = get_db()

    student = conn.execute(
        "SELECT * FROM students WHERE student_id = ?",
        (session["student"],)
    ).fetchone()

    if student is None:
        conn.close()
        session.clear()
        return redirect("/student-login")

    marks = conn.execute(
        "SELECT * FROM marks WHERE student_db_id = ?",
        (student["id"],)
    ).fetchall()

    attendance = conn.execute(
        "SELECT * FROM attendance WHERE student_db_id = ?",
        (student["id"],)
    ).fetchall()

    total_days = len(attendance)

    present_days = sum(
        1 for record in attendance
        if record["status"] == "Present"
    )

    attendance_percentage = (
        (present_days / total_days) * 100
        if total_days > 0 else 0
    )

    conn.close()

    return render_template(
        "student_dashboard.html",
        student=student,
        marks=marks,
        attendance_percentage=attendance_percentage
    )


# ADMIN LOGIN
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        if username == "admin" and password == "admin123":
            session["admin"] = username
            return redirect("/admin-dashboard")

        return "Invalid Admin Username or Password!"

    return render_template("admin_login.html")


# ADMIN DASHBOARD
@app.route("/admin-dashboard")
def admin_dashboard():

    if "admin" not in session:
        return redirect("/admin-login")

    return render_template("admin_dashboard.html")


# STUDENT MANAGEMENT
@app.route("/students", methods=["GET", "POST"])
def manage_students():

    if "admin" not in session:
        return redirect("/admin-login")

    conn = get_db()

    if request.method == "POST":

        name = request.form["name"].strip()
        student_id = request.form["student_id"].strip()
        course = request.form["course"].strip()

        # Automatically create a unique password
        student_password = name.replace(" ", "") + "123"

        try:
            conn.execute("""
                INSERT INTO students
                (name, student_id, course, password_hash)
                VALUES (?, ?, ?, ?)
            """, (
                name,
                student_id,
                course,
                generate_password_hash(student_password)
            ))

            conn.commit()

        except sqlite3.IntegrityError:
            conn.close()
            return "This Student ID already exists!"

        conn.close()
        return redirect("/students")

    students = conn.execute(
        "SELECT * FROM students ORDER BY student_id ASC"
    ).fetchall()

    conn.close()

    return render_template(
        "students.html",
        students=students
    )


# EDIT STUDENT
@app.route("/edit-student/<int:id>", methods=["GET", "POST"])
def edit_student(id):

    if "admin" not in session:
        return redirect("/admin-login")

    conn = get_db()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?", (id,)
    ).fetchone()

    if student is None:
        conn.close()
        return redirect("/students")

    if request.method == "POST":

        name = request.form["name"].strip()
        student_id = request.form["student_id"].strip()
        course = request.form["course"].strip()

        try:
            conn.execute("""
                UPDATE students
                SET name = ?, student_id = ?, course = ?
                WHERE id = ?
            """, (name, student_id, course, id))

            conn.commit()

        except sqlite3.IntegrityError:
            conn.close()
            return "This Student ID already exists!"

        conn.close()
        return redirect("/students")

    conn.close()

    return render_template(
        "edit_student.html",
        student=student
    )


# DELETE STUDENT
@app.route("/delete-student/<int:id>", methods=["POST"])
def delete_student(id):

    if "admin" not in session:
        return redirect("/admin-login")

    conn = get_db()

    conn.execute(
        "DELETE FROM marks WHERE student_db_id = ?", (id,)
    )

    conn.execute(
        "DELETE FROM attendance WHERE student_db_id = ?", (id,)
    )

    conn.execute(
        "DELETE FROM students WHERE id = ?", (id,)
    )

    conn.commit()
    conn.close()

    return redirect("/students")


# MARKS MANAGEMENT
@app.route("/marks", methods=["GET", "POST"])
def manage_marks():

    if "admin" not in session:
        return redirect("/admin-login")

    conn = get_db()

    if request.method == "POST":

        student_id = request.form["student_id"]
        subject = request.form["subject"].strip()
        marks = int(request.form["marks"])

        conn.execute("""
            INSERT INTO marks
            (student_db_id, subject, marks)
            VALUES (?, ?, ?)
        """, (student_id, subject, marks))

        conn.commit()
        conn.close()

        return redirect("/marks")

    # Students arranged by Student ID
    students = conn.execute("""
        SELECT * FROM students
        ORDER BY student_id ASC
    """).fetchall()

    # Marks arranged by Student ID and subject
    marks = conn.execute("""
        SELECT
            students.name,
            students.student_id,
            marks.subject,
            marks.marks
        FROM marks
        JOIN students
        ON students.id = marks.student_db_id
        ORDER BY
            students.student_id ASC,
            CASE LOWER(marks.subject)
                WHEN 'python' THEN 1
                WHEN 'english' THEN 2
                WHEN 'maths' THEN 3
                WHEN 'computer science' THEN 4
                WHEN 'cs' THEN 4
                ELSE 5
            END ASC,
            marks.subject ASC
    """).fetchall()

    conn.close()

    return render_template(
        "marks.html",
        students=students,
        marks=marks
    )


# ATTENDANCE MANAGEMENT
@app.route("/attendance", methods=["GET", "POST"])
def manage_attendance():

    if "admin" not in session:
        return redirect("/admin-login")

    conn = get_db()

    students = conn.execute("""
        SELECT * FROM students
        ORDER BY student_id ASC
    """).fetchall()

    if request.method == "POST":

        student_db_id = request.form["student_id"]
        selected_month = request.form["month"]

        try:
            year, month = map(int, selected_month.split("-"))
            days_in_month = calendar.monthrange(year, month)[1]
        except (ValueError, TypeError):
            conn.close()
            return "Invalid month selected!"

        student = conn.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_db_id,)
        ).fetchone()

        if student is None:
            conn.close()
            return "Invalid student!"

        for day in range(1, days_in_month + 1):

            status = request.form.get(f"day_{day}")

            if status not in ["Present", "Absent"]:
                continue

            attendance_date = f"{selected_month}-{day:02d}"

            existing = conn.execute("""
                SELECT id FROM attendance
                WHERE student_db_id = ? AND date = ?
            """, (student_db_id, attendance_date)).fetchone()

            if existing:

                conn.execute("""
                    UPDATE attendance
                    SET status = ?
                    WHERE id = ?
                """, (status, existing["id"]))

            else:

                conn.execute("""
                    INSERT INTO attendance
                    (student_db_id, date, status)
                    VALUES (?, ?, ?)
                """, (
                    student_db_id,
                    attendance_date,
                    status
                ))

        conn.commit()
        conn.close()

        return redirect(
            f"/attendance?student_id={student_db_id}&month={selected_month}"
        )

    selected_student_id = request.args.get("student_id")

    selected_month = request.args.get(
        "month", date.today().strftime("%Y-%m")
    )

    if not selected_student_id and students:
        selected_student_id = str(students[0]["id"])

    try:
        year, month = map(int, selected_month.split("-"))
        days_in_month = calendar.monthrange(year, month)[1]
    except (ValueError, TypeError):
        year, month = date.today().year, date.today().month
        selected_month = date.today().strftime("%Y-%m")
        days_in_month = calendar.monthrange(year, month)[1]

    selected_student = None
    attendance_map = {}
    present_count = 0
    absent_count = 0

    if selected_student_id:

        selected_student = conn.execute("""
            SELECT * FROM students WHERE id = ?
        """, (selected_student_id,)).fetchone()

        if selected_student:

            records = conn.execute("""
                SELECT date, status FROM attendance
                WHERE student_db_id = ?
                AND date LIKE ?
            """, (
                selected_student_id,
                selected_month + "%"
            )).fetchall()

            for record in records:
                day = int(record["date"].split("-")[2])
                attendance_map[day] = record["status"]

            present_count = sum(
                1 for status in attendance_map.values()
                if status == "Present"
            )

            absent_count = sum(
                1 for status in attendance_map.values()
                if status == "Absent"
            )

    total_marked = present_count + absent_count

    percentage = (
        (present_count / total_marked) * 100
        if total_marked > 0 else 0
    )

    first_weekday, days_in_month = calendar.monthrange(
        year, month
    )

    conn.close()

    return render_template(
        "attendance.html",
        students=students,
        selected_student=selected_student,
        selected_student_id=selected_student_id,
        selected_month=selected_month,
        attendance_map=attendance_map,
        days_in_month=days_in_month,
        first_weekday=first_weekday,
        present_count=present_count,
        absent_count=absent_count,
        total_marked=total_marked,
        percentage=round(percentage, 1)
    )


# LOGOUT
@app.route("/logout")
def logout():

    session.clear()
    return redirect("/")


# RUN APPLICATION
if __name__ == "__main__":
    init_db()
    app.run(debug=True)
