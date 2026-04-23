import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# --- Config ---
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "database" / "school_data.db"
DB_PATH: Optional[str] = None


def _resolve_db_path(db_path: Optional[str] = None) -> str:
    if db_path:
        return os.path.abspath(db_path)
    if DB_PATH:
        return DB_PATH
    env = os.environ.get("SCHOOL_DB_PATH")
    if env:
        return os.path.abspath(env)
    return str(DEFAULT_DB_PATH)


def _configure_db_path(db_path: str) -> str:
    global DB_PATH
    DB_PATH = os.path.abspath(db_path)
    return DB_PATH


def _safe_print(message: str) -> None:
    try:
        print(message)
    except UnicodeEncodeError:
        print(message.encode("ascii", errors="replace").decode("ascii"))


def get_db_connection(db_path: Optional[str] = None) -> Optional[sqlite3.Connection]:
    try:
        path = _resolve_db_path(db_path)
        db_dir = os.path.dirname(path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn
    except sqlite3.Error as e:
        print(f"Database connection error: {e}")
        return None


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row else None


def rows_to_list(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(row) for row in rows]


# --- Transaction helper ---
def _execute_in_transaction(func, *args, **kwargs):
    conn = kwargs.pop("conn", None)
    own_conn = conn is None
    if own_conn:
        conn = get_db_connection()
    if conn is None:
        return None
    try:
        result = func(conn, *args, **kwargs)
        if own_conn:
            conn.commit()
        return result
    except Exception as e:
        if own_conn:
            conn.rollback()
        print(f"Transaction error: {e}")
        raise
    finally:
        if own_conn and conn:
            conn.close()


# --- Database init ---
def init_db(db_path: Optional[str] = None) -> bool:
    if db_path:
        _configure_db_path(db_path)

    conn = get_db_connection()
    if conn is None:
        return False

    try:
        c = conn.cursor()
        c.execute("PRAGMA foreign_keys = ON;")
        c.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL
            );
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS subjects (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS terms (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS grades (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                term_id    INTEGER NOT NULL,
                score      REAL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                FOREIGN KEY (term_id)    REFERENCES terms(id)    ON DELETE CASCADE,
                CONSTRAINT unique_grade_per_subject_term UNIQUE (student_id, subject_id, term_id)
            );
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id            INTEGER NOT NULL,
                subject_id            INTEGER NOT NULL,
                attendance_percentage REAL DEFAULT 0,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                CONSTRAINT unique_attendance_per_subject UNIQUE (student_id, subject_id)
            );
        """)
        conn.commit()
        _safe_print("[OK] Database tables created/verified.")
        return True
    except sqlite3.Error as e:
        print(f"Error creating tables: {e}")
        return False
    finally:
        conn.close()


# --- Get or create ---
def get_or_create_student(
    name: str, conn: Optional[sqlite3.Connection] = None
) -> Optional[Dict[str, Any]]:
    def _fn(conn, student_name):
        student_name = student_name.strip()
        if not student_name:
            print("Error: Student name cannot be empty.")
            return None
        c = conn.cursor()
        c.execute("SELECT id, name FROM students WHERE name = ?", (student_name,))
        existing = c.fetchone()
        if existing:
            return row_to_dict(existing)
        c.execute("INSERT INTO students (name) VALUES (?)", (student_name,))
        c.execute("SELECT id, name FROM students WHERE id = ?", (c.lastrowid,))
        return row_to_dict(c.fetchone())

    return _execute_in_transaction(_fn, name, conn=conn)


def get_or_create_subject(
    name: str, conn: Optional[sqlite3.Connection] = None
) -> Optional[Dict[str, Any]]:
    def _fn(conn, subject_name):
        subject_name = subject_name.strip()
        if not subject_name:
            print("Error: Subject name cannot be empty.")
            return None
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO subjects (name) VALUES (?)", (subject_name,))
        c.execute("SELECT id, name FROM subjects WHERE name = ?", (subject_name,))
        return row_to_dict(c.fetchone())

    return _execute_in_transaction(_fn, name, conn=conn)


# --- Students ---
def add_student(
    name: str, conn: Optional[sqlite3.Connection] = None
) -> Optional[Dict[str, Any]]:
    return get_or_create_student(name, conn=conn)


def get_students(conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
    def _fn(conn):
        c = conn.cursor()
        c.execute("SELECT id, name FROM students ORDER BY name")
        return rows_to_list(c.fetchall())

    return _execute_in_transaction(_fn, conn=conn) or []


def get_student(
    student_id: int, conn: Optional[sqlite3.Connection] = None
) -> Optional[Dict[str, Any]]:
    def _fn(conn, sid):
        c = conn.cursor()
        c.execute("SELECT id, name FROM students WHERE id = ?", (sid,))
        return row_to_dict(c.fetchone())

    return _execute_in_transaction(_fn, student_id, conn=conn)


def delete_student(student_id: int, conn: Optional[sqlite3.Connection] = None) -> bool:
    def _fn(conn, sid):
        c = conn.cursor()
        c.execute("DELETE FROM students WHERE id = ?", (sid,))
        return c.rowcount > 0

    return _execute_in_transaction(_fn, student_id, conn=conn) or False


# --- Subjects ---
def add_subject(
    name: str, conn: Optional[sqlite3.Connection] = None
) -> Optional[Dict[str, Any]]:
    return get_or_create_subject(name, conn=conn)


def get_subjects(conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
    def _fn(conn):
        c = conn.cursor()
        c.execute("SELECT id, name FROM subjects ORDER BY name")
        return rows_to_list(c.fetchall())

    return _execute_in_transaction(_fn, conn=conn) or []


def delete_subject(subject_id: int, conn: Optional[sqlite3.Connection] = None) -> bool:
    def _fn(conn, sid):
        c = conn.cursor()
        c.execute("DELETE FROM subjects WHERE id = ?", (sid,))
        return c.rowcount > 0

    return _execute_in_transaction(_fn, subject_id, conn=conn) or False


# --- Terms ---
def get_or_create_term(
    term_name: str, conn: Optional[sqlite3.Connection] = None
) -> Optional[Dict[str, Any]]:
    def _fn(conn, tname):
        tname = tname.strip()
        if not tname:
            print("Error: Term name cannot be empty.")
            return None
        c = conn.cursor()
        c.execute("INSERT OR IGNORE INTO terms (name) VALUES (?)", (tname,))
        c.execute("SELECT id, name FROM terms WHERE name = ?", (tname,))
        return row_to_dict(c.fetchone())

    return _execute_in_transaction(_fn, term_name, conn=conn)


# --- Grades ---
def insert_grade(
    student_id: int,
    subject_id: int,
    term_id: int,
    score: float,
    conn: Optional[sqlite3.Connection] = None,
) -> Optional[Dict[str, Any]]:
    if not (0 <= score <= 100):
        print(f"Error: Score {score} out of range (0-100).")
        return None

    def _fn(conn, sid, subid, tid, sc):
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO grades (student_id, subject_id, term_id, score)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(student_id, subject_id, term_id)
            DO UPDATE SET score = excluded.score
        """,
            (sid, subid, tid, sc),
        )
        c.execute(
            """
            SELECT * FROM grades
            WHERE student_id = ? AND subject_id = ? AND term_id = ?
        """,
            (sid, subid, tid),
        )
        return row_to_dict(c.fetchone())

    return _execute_in_transaction(
        _fn, student_id, subject_id, term_id, score, conn=conn
    )


def fetch_grades_by_student(
    student_id: int, conn: Optional[sqlite3.Connection] = None
) -> List[Dict[str, Any]]:
    def _fn(conn, sid):
        c = conn.cursor()
        c.execute(
            """
            SELECT g.id, g.score, s.name AS student_name,
                   sub.name AS subject_name, t.name AS term_name
            FROM grades g
            JOIN students s   ON g.student_id = s.id
            JOIN subjects sub ON g.subject_id = sub.id
            JOIN terms t      ON g.term_id    = t.id
            WHERE g.student_id = ?
            ORDER BY t.name, sub.name
        """,
            (sid,),
        )
        return rows_to_list(c.fetchall())

    return _execute_in_transaction(_fn, student_id, conn=conn) or []


def fetch_grades_by_subject(
    subject_id: int, conn: Optional[sqlite3.Connection] = None
) -> List[Dict[str, Any]]:
    def _fn(conn, subid):
        c = conn.cursor()
        c.execute(
            """
            SELECT g.id, g.score, s.name AS student_name,
                   sub.name AS subject_name, t.name AS term_name
            FROM grades g
            JOIN students s   ON g.student_id = s.id
            JOIN subjects sub ON g.subject_id = sub.id
            JOIN terms t      ON g.term_id    = t.id
            WHERE g.subject_id = ?
            ORDER BY t.name, s.name
        """,
            (subid,),
        )
        return rows_to_list(c.fetchall())

    return _execute_in_transaction(_fn, subject_id, conn=conn) or []


# --- Attendance ---
def insert_attendance(
    student_id: int,
    subject_id: int,
    attendance_percentage: float,
    conn: Optional[sqlite3.Connection] = None,
) -> Optional[Dict[str, Any]]:
    if not (0 <= attendance_percentage <= 100):
        print(f"Error: Attendance {attendance_percentage} out of range (0-100).")
        return None

    def _fn(conn, sid, subid, att):
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO attendance (student_id, subject_id, attendance_percentage)
            VALUES (?, ?, ?)
            ON CONFLICT(student_id, subject_id)
            DO UPDATE SET attendance_percentage = excluded.attendance_percentage
        """,
            (sid, subid, att),
        )
        c.execute(
            """
            SELECT * FROM attendance WHERE student_id = ? AND subject_id = ?
        """,
            (sid, subid),
        )
        return row_to_dict(c.fetchone())

    return _execute_in_transaction(
        _fn, student_id, subject_id, attendance_percentage, conn=conn
    )


def fetch_attendance_by_student(
    student_id: int, conn: Optional[sqlite3.Connection] = None
) -> List[Dict[str, Any]]:
    def _fn(conn, sid):
        c = conn.cursor()
        c.execute(
            """
            SELECT a.id, a.attendance_percentage, s.name AS student_name,
                   sub.name AS subject_name
            FROM attendance a
            JOIN students s   ON a.student_id = s.id
            JOIN subjects sub ON a.subject_id = sub.id
            WHERE a.student_id = ?
            ORDER BY sub.name
        """,
            (sid,),
        )
        return rows_to_list(c.fetchall())

    return _execute_in_transaction(_fn, student_id, conn=conn) or []


# --- Analytics ---
def calculate_student_average(
    student_id: int, conn: Optional[sqlite3.Connection] = None
) -> float:
    def _fn(conn, sid):
        c = conn.cursor()
        c.execute("SELECT AVG(score) FROM grades WHERE student_id = ?", (sid,))
        avg = c.fetchone()[0]
        return avg if avg is not None else 0.0

    return _execute_in_transaction(_fn, student_id, conn=conn) or 0.0


def calculate_subject_average(
    subject_id: int, conn: Optional[sqlite3.Connection] = None
) -> float:
    def _fn(conn, subid):
        c = conn.cursor()
        c.execute("SELECT AVG(score) FROM grades WHERE subject_id = ?", (subid,))
        avg = c.fetchone()[0]
        return avg if avg is not None else 0.0

    return _execute_in_transaction(_fn, subject_id, conn=conn) or 0.0


def get_top_students(
    limit: int = 5, conn: Optional[sqlite3.Connection] = None
) -> List[Dict[str, Any]]:
    def _fn(conn, lim):
        c = conn.cursor()
        c.execute(
            """
            SELECT s.name AS student_name, AVG(g.score) AS average_score
            FROM students s
            JOIN grades g ON s.id = g.student_id
            GROUP BY s.id
            ORDER BY average_score DESC
            LIMIT ?
        """,
            (lim,),
        )
        return rows_to_list(c.fetchall())

    return _execute_in_transaction(_fn, limit, conn=conn) or []


def get_db_analytics_summary(
    conn: Optional[sqlite3.Connection] = None,
) -> Dict[str, Any]:
    def _fn(conn):
        c = conn.cursor()

        c.execute("SELECT COUNT(id) FROM students")
        total_students = c.fetchone()[0] or 0

        c.execute("SELECT COUNT(id) FROM subjects")
        total_subjects = c.fetchone()[0] or 0

        c.execute("SELECT AVG(score) FROM grades")
        class_avg = c.fetchone()[0] or 0.0

        c.execute("""
            SELECT sub.name, AVG(g.score) AS avg_score
            FROM grades g
            JOIN subjects sub ON g.subject_id = sub.id
            GROUP BY sub.id
            ORDER BY avg_score DESC
            LIMIT 1
        """)
        strongest = c.fetchone()
        strongest_subject = strongest["name"] if strongest else "N/A"
        strongest_score = strongest["avg_score"] if strongest else 0.0

        c.execute("""
            SELECT sub.name, AVG(g.score) AS avg_score
            FROM grades g
            JOIN subjects sub ON g.subject_id = sub.id
            GROUP BY sub.id
            HAVING avg_score < 60
            ORDER BY avg_score
        """)
        weak_subjects = [row["name"] for row in c.fetchall()]

        c.execute("""
            SELECT s.name, AVG(g.score) AS avg_score
            FROM grades g
            JOIN students s ON g.student_id = s.id
            GROUP BY s.id
            ORDER BY avg_score DESC
            LIMIT 1
        """)
        top = c.fetchone()
        top_student = top["name"] if top else "N/A"
        top_score = top["avg_score"] if top else 0.0

        c.execute("SELECT AVG(attendance_percentage) FROM attendance")
        attendance_avg = c.fetchone()[0] or 0.0

        summary = {
            "total_students": total_students,
            "total_subjects": total_subjects,
            "class_average": class_avg,
            "strongest_subject": strongest_subject,
            "strongest_subject_score": strongest_score,
            "weak_subjects": weak_subjects,
            "top_student": top_student,
            "top_student_score": top_score,
            "attendance_average": attendance_avg,
        }

        try:
            import pandas as pd

            df_grades = pd.read_sql_query(
                """
                SELECT s.name AS Student, sub.name AS Subject, t.name AS Quarter, g.score
                FROM grades g
                JOIN students s   ON g.student_id = s.id
                JOIN subjects sub ON g.subject_id = sub.id
                JOIN terms t      ON g.term_id    = t.id
            """,
                conn,
            )
            df_att = pd.read_sql_query(
                """
                SELECT s.name AS Student, sub.name AS Subject, a.attendance_percentage
                FROM attendance a
                JOIN students s   ON a.student_id = s.id
                JOIN subjects sub ON a.subject_id = sub.id
            """,
                conn,
            )
            summary["overall_grades_df"] = df_grades
            summary["overall_attendance_df"] = df_att
        except ImportError:
            pass

        return summary

    return _execute_in_transaction(_fn, conn=conn) or {}


# --- Excel upload ---
def upload_grades_from_excel(
    file_path: str, clear_existing: bool = False
) -> Tuple[bool, str]:
    try:
        import pandas as pd
    except ImportError:
        return False, "pandas is required for Excel upload. Please install it."

    conn = get_db_connection()
    if conn is None:
        return False, "Could not connect to database."

    try:
        try:
            df = pd.read_excel(file_path)
        except ImportError as e:
            return False, f"Excel support dependency missing: {e}"

        required = {"student_name", "subject", "score", "attendance_percentage", "term"}
        if not required.issubset(df.columns):
            return False, f"Missing columns. Required: {required}"

        if clear_existing:
            c = conn.cursor()
            for tbl in ["grades", "attendance", "students", "subjects", "terms"]:
                c.execute(f"DELETE FROM {tbl}")
            conn.commit()

        for _, row in df.iterrows():
            student_name = str(row["student_name"]).strip()
            subject_name = str(row["subject"]).strip()
            term_name = str(row["term"]).strip()
            score = float(row["score"]) if pd.notna(row["score"]) else 0.0
            attendance_pct = (
                float(row["attendance_percentage"])
                if pd.notna(row["attendance_percentage"])
                else 0.0
            )

            if not (0 <= score <= 100):
                raise ValueError(
                    f"Score {score} out of range for student {student_name}"
                )
            if not (0 <= attendance_pct <= 100):
                raise ValueError(
                    f"Attendance {attendance_pct} out of range for student {student_name}"
                )

            student = get_or_create_student(student_name, conn=conn)
            if student is None:
                raise ValueError(f"Failed to get/create student '{student_name}'")

            subject = get_or_create_subject(subject_name, conn=conn)
            if subject is None:
                raise ValueError(f"Failed to get/create subject '{subject_name}'")

            term = get_or_create_term(term_name, conn=conn)
            if term is None:
                raise ValueError(f"Failed to get/create term '{term_name}'")

            grade = insert_grade(
                student["id"], subject["id"], term["id"], score, conn=conn
            )
            if grade is None:
                raise ValueError(
                    f"Failed to insert grade for {student_name}, {subject_name}, {term_name}"
                )

            att = insert_attendance(
                student["id"], subject["id"], attendance_pct, conn=conn
            )
            if att is None:
                raise ValueError(
                    f"Failed to insert attendance for {student_name}, {subject_name}"
                )

        conn.commit()
        return True, "Excel data successfully uploaded."
    except Exception as e:
        conn.rollback()
        return False, f"Error processing Excel upload: {e}"
    finally:
        conn.close()


def insert_subjects_manually(
    subjects_list: List[str], conn: Optional[sqlite3.Connection] = None
) -> int:
    count = 0

    def _fn(conn, subjects):
        nonlocal count
        c = conn.cursor()
        for name in subjects:
            cleaned = name.strip()
            if not cleaned:
                continue
            try:
                c.execute("INSERT INTO subjects (name) VALUES (?)", (cleaned,))
                count += 1
            except sqlite3.IntegrityError:
                pass
        return count

    return _execute_in_transaction(_fn, subjects_list, conn=conn) or 0


if __name__ == "__main__":
    init_db()
