import sqlite3
import datetime
import hashlib
from typing import List, Tuple, Optional, Dict

class Database:
    """SQLite database handler for attendance system"""

    def __init__(self, db_path: str = "attendance.db"):
        self.db_path = db_path
        self.init_database()

    # ================= CONNECTION =================
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # ================= INIT =================
    def init_database(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS students (
                    enrollment TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    enrollment TEXT NOT NULL,
                    name TEXT NOT NULL,
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Present',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(enrollment, date),
                    FOREIGN KEY(enrollment) REFERENCES students(enrollment)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS admin (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("CREATE INDEX IF NOT EXISTS idx_att_date ON attendance(date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_att_enroll ON attendance(enrollment)")

            # default admin
            cursor.execute("SELECT COUNT(*) FROM admin WHERE username = ?", ("admin",))
            if cursor.fetchone()[0] == 0:
                cursor.execute(
                    "INSERT INTO admin (username, password_hash) VALUES (?, ?)",
                    ("admin", self._hash_password("admin123"))
                )

            conn.commit()

    # ================= UTILS =================
    def _hash_password(self, password: str) -> str:
        return hashlib.sha256(password.encode()).hexdigest()

    # ================= STUDENTS =================
    def add_student(self, enrollment: str, name: str) -> bool:
        try:
            with self.get_connection() as conn:
                cur = conn.cursor()
                cur.execute(
                    "INSERT OR REPLACE INTO students (enrollment, name) VALUES (?, ?)",
                    (enrollment, name)
                )
                conn.commit()
            return True
        except Exception as e:
            print("[DB ERROR]", e)
            return False

    def get_student(self, enrollment: str) -> Optional[Dict]:
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM students WHERE enrollment = ?", (enrollment,))
            row = cur.fetchone()
        return dict(row) if row else None

    def get_all_students(self) -> List[Dict]:
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM students ORDER BY name")
            rows = cur.fetchall()
        return [dict(r) for r in rows]

    # ================= ATTENDANCE =================
    def mark_attendance(self, enrollment: str, name: str,
                        status: str = "Present") -> Tuple[bool, str]:

        today = datetime.date.today().isoformat()
        now = datetime.datetime.now().strftime("%H:%M:%S")

        try:
            with self.get_connection() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT 1 FROM attendance WHERE enrollment = ? AND date = ?",
                    (enrollment, today)
                )
                if cur.fetchone():
                    return False, "Already Present"

                cur.execute(
                    """INSERT INTO attendance
                       (enrollment, name, date, time, status)
                       VALUES (?, ?, ?, ?, ?)""",
                    (enrollment, name, today, now, status)
                )
                conn.commit()
            return True, "Present"

        except Exception as e:
            print("[DB ERROR]", e)
            return False, str(e)

    def get_students_attendance_for_date(self, date: str) -> List[Dict]:
        students = self.get_all_students()
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT enrollment FROM attendance WHERE date = ? AND status = 'Present'",
                (date,)
            )
            present = {r["enrollment"] for r in cur.fetchall()}

        result = []
        for s in students:
            result.append({
                "enrollment": s["enrollment"],
                "name": s["name"],
                "status": "Present" if s["enrollment"] in present else "Absent"
            })
        return result

    def get_attendance_for_export(self,
                                  start_date: Optional[str] = None,
                                  end_date: Optional[str] = None) -> List[Dict]:
        with self.get_connection() as conn:
            cur = conn.cursor()
            if start_date and end_date:
                cur.execute(
                    """SELECT enrollment, name, date, time, status
                       FROM attendance
                       WHERE date BETWEEN ? AND ?
                       ORDER BY date, time""",
                    (start_date, end_date)
                )
            else:
                cur.execute(
                    """SELECT enrollment, name, date, time, status
                       FROM attendance
                       ORDER BY date DESC, time DESC"""
                )
            rows = cur.fetchall()
        return [dict(r) for r in rows]

    # ================= ADMIN =================
    def verify_admin(self, username: str, password: str) -> bool:
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT 1 FROM admin WHERE username = ? AND password_hash = ?",
                (username, self._hash_password(password))
            )
            return cur.fetchone() is not None

    def change_admin_password(self, username: str,
                              old_password: str,
                              new_password: str) -> bool:
        if not self.verify_admin(username, old_password):
            return False
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE admin SET password_hash = ? WHERE username = ?",
                (self._hash_password(new_password), username)
            )
            conn.commit()
        return True