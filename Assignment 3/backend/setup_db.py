"""
Database setup script — run this ONCE to create and populate university_library.
Usage:  python setup_db.py
        python setup_db.py --password yourpassword
"""

import sys
import mysql.connector
from mysql.connector import errorcode

# ── Connection settings ───────────────────────────────────────────────────────
HOST     = "127.0.0.1"
PORT     = 3306
USER     = "root"
PASSWORD = ""          # change or pass via --password arg
DB_NAME  = "university_library"

if "--password" in sys.argv:
    idx      = sys.argv.index("--password")
    PASSWORD = sys.argv[idx + 1]

# ── All DDL + DML split into individual statements ────────────────────────────
# Triggers are created separately using the connector's multi-statement mode.

TABLES = [
    ("roles", """
CREATE TABLE IF NOT EXISTS roles (
    role_id   INT AUTO_INCREMENT PRIMARY KEY,
    role_name VARCHAR(50) NOT NULL UNIQUE
) ENGINE=InnoDB"""),

    ("branches", """
CREATE TABLE IF NOT EXISTS branches (
    branch_id  INT AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    location   VARCHAR(200),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB"""),

    ("students", """
CREATE TABLE IF NOT EXISTS students (
    student_id      VARCHAR(20)  PRIMARY KEY,
    full_name       VARCHAR(120) NOT NULL,
    email           VARCHAR(120) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    department      VARCHAR(60)  NOT NULL DEFAULT 'CS&IT',
    enrollment_year YEAR         NOT NULL,
    semester        TINYINT      NOT NULL DEFAULT 1,
    role_id         INT          NOT NULL DEFAULT 1,
    status          ENUM('active','inactive','suspended','graduated') NOT NULL DEFAULT 'active',
    created_at      TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_stu_role FOREIGN KEY (role_id) REFERENCES roles(role_id)
) ENGINE=InnoDB"""),

    ("books", """
CREATE TABLE IF NOT EXISTS books (
    book_id        INT AUTO_INCREMENT PRIMARY KEY,
    isbn           VARCHAR(20)  NOT NULL,
    title          VARCHAR(200) NOT NULL,
    author         VARCHAR(150) NOT NULL,
    category       VARCHAR(80)  NOT NULL,
    shelf_location VARCHAR(40),
    qr_code        VARCHAR(64)  NOT NULL UNIQUE,
    is_available   BOOLEAN      NOT NULL DEFAULT TRUE,
    branch_id      INT          NOT NULL DEFAULT 1,
    added_on       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_book_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id),
    INDEX idx_qr    (qr_code),
    INDEX idx_avail (is_available),
    INDEX idx_cat   (category)
) ENGINE=InnoDB"""),

    ("transactions", """
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id VARCHAR(32)  PRIMARY KEY,
    student_id     VARCHAR(20)  NOT NULL,
    book_id        INT          NOT NULL,
    branch_id      INT          NOT NULL DEFAULT 1,
    issue_date     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    due_date       DATETIME     NOT NULL,
    return_date    DATETIME     NULL,
    status         ENUM('issued','returned','overdue') NOT NULL DEFAULT 'issued',
    CONSTRAINT fk_txn_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE RESTRICT,
    CONSTRAINT fk_txn_book    FOREIGN KEY (book_id)    REFERENCES books(book_id)       ON DELETE RESTRICT,
    CONSTRAINT fk_txn_branch  FOREIGN KEY (branch_id)  REFERENCES branches(branch_id),
    INDEX idx_student_status (student_id, status),
    INDEX idx_book_status    (book_id, status),
    INDEX idx_issue_date     (issue_date)
) ENGINE=InnoDB"""),

    ("sessions", """
CREATE TABLE IF NOT EXISTS sessions (
    token       VARCHAR(512) PRIMARY KEY,
    student_id  VARCHAR(20)  NOT NULL,
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME     NOT NULL,
    ip_address  VARCHAR(45)  DEFAULT NULL,
    user_agent  VARCHAR(255) DEFAULT NULL,
    CONSTRAINT fk_sess_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
) ENGINE=InnoDB"""),

    ("fines", """
CREATE TABLE IF NOT EXISTS fines (
    fine_id        INT AUTO_INCREMENT PRIMARY KEY,
    transaction_id VARCHAR(32)   NOT NULL,
    student_id     VARCHAR(20)   NOT NULL,
    amount         DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    status         ENUM('unpaid','paid') NOT NULL DEFAULT 'unpaid',
    created_at     TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
    paid_at        DATETIME      NULL,
    CONSTRAINT fk_fines_txn     FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id) ON DELETE RESTRICT,
    CONSTRAINT fk_fines_student FOREIGN KEY (student_id)     REFERENCES students(student_id)         ON DELETE RESTRICT,
    INDEX idx_fine_student (student_id, status)
) ENGINE=InnoDB"""),

    ("notifications", """
CREATE TABLE IF NOT EXISTS notifications (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id      VARCHAR(20)  NOT NULL,
    title           VARCHAR(100) NOT NULL,
    message         TEXT         NOT NULL,
    type            ENUM('info','warning','critical') NOT NULL DEFAULT 'info',
    is_read         BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_notif_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    INDEX idx_notif_student (student_id, is_read)
) ENGINE=InnoDB"""),

    ("activity_logs", """
CREATE TABLE IF NOT EXISTS activity_logs (
    log_id     BIGINT AUTO_INCREMENT PRIMARY KEY,
    student_id VARCHAR(20)  NULL,
    action     VARCHAR(50)  NOT NULL,
    detail     TEXT         NULL,
    ip_address VARCHAR(45)  DEFAULT NULL,
    user_agent VARCHAR(255) DEFAULT NULL,
    status     ENUM('success','failure') NOT NULL DEFAULT 'success',
    created_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_log_student (student_id),
    INDEX idx_log_action  (action),
    INDEX idx_log_time    (created_at)
) ENGINE=InnoDB"""),

    ("rate_limits", """
CREATE TABLE IF NOT EXISTS rate_limits (
    ip_address    VARCHAR(45)  NOT NULL,
    endpoint      VARCHAR(100) NOT NULL,
    request_count INT          NOT NULL DEFAULT 1,
    window_start  DATETIME     NOT NULL,
    PRIMARY KEY (ip_address, endpoint)
) ENGINE=InnoDB"""),

    ("recommendation_cache", """
CREATE TABLE IF NOT EXISTS recommendation_cache (
    cache_id     INT AUTO_INCREMENT PRIMARY KEY,
    student_id   VARCHAR(20) NOT NULL,
    book_id      INT         NOT NULL,
    score        FLOAT       NOT NULL DEFAULT 0.0,
    reason       VARCHAR(100) DEFAULT NULL,
    generated_at TIMESTAMP   DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_rec_student (student_id),
    CONSTRAINT fk_rec_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    CONSTRAINT fk_rec_book    FOREIGN KEY (book_id)    REFERENCES books(book_id)       ON DELETE CASCADE
) ENGINE=InnoDB"""),

    ("admins", """
CREATE TABLE IF NOT EXISTS admins (
    admin_id      VARCHAR(20)  PRIMARY KEY,
    full_name     VARCHAR(120) NOT NULL,
    email         VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    phone         VARCHAR(20)  DEFAULT NULL,
    admin_role    ENUM('super_admin','librarian','staff') NOT NULL DEFAULT 'librarian',
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    last_login    DATETIME     DEFAULT NULL,
    created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB"""),

    ("admin_sessions", """
CREATE TABLE IF NOT EXISTS admin_sessions (
    token       VARCHAR(512) PRIMARY KEY,
    admin_id    VARCHAR(20)  NOT NULL,
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME     NOT NULL,
    ip_address  VARCHAR(45)  DEFAULT NULL,
    user_agent  VARCHAR(255) DEFAULT NULL,
    CONSTRAINT fk_admsess_admin FOREIGN KEY (admin_id) REFERENCES admins(admin_id) ON DELETE CASCADE
) ENGINE=InnoDB"""),
]

VIEWS = [
    """CREATE OR REPLACE VIEW v_active_loans AS
SELECT t.transaction_id, t.student_id, s.full_name, t.book_id,
       b.title, b.author, t.issue_date, t.due_date, br.name AS branch_name,
       CASE WHEN t.due_date < NOW() THEN 'overdue' ELSE 'on_time' END AS due_state
FROM transactions t
JOIN students s  ON s.student_id = t.student_id
JOIN books    b  ON b.book_id    = t.book_id
JOIN branches br ON br.branch_id = t.branch_id
WHERE t.status = 'issued'""",

    """CREATE OR REPLACE VIEW v_admin_metrics AS
SELECT
    (SELECT COUNT(*) FROM books) AS total_books,
    (SELECT COUNT(*) FROM books WHERE is_available = FALSE) AS books_issued,
    (SELECT COUNT(*) FROM transactions WHERE status = 'overdue') AS overdue_loans,
    (SELECT COALESCE(SUM(amount), 0) FROM fines WHERE status = 'unpaid') AS total_pending_fines,
    (SELECT COUNT(*) FROM students WHERE status = 'active') AS active_students,
    (SELECT COUNT(*) FROM activity_logs WHERE DATE(created_at) = CURDATE()) AS logs_today""",

    """CREATE OR REPLACE VIEW v_dept_stats AS
SELECT s.department,
       COUNT(DISTINCT t.student_id) AS active_borrowers,
       COUNT(t.transaction_id)      AS total_borrows,
       COALESCE(SUM(f.amount), 0)   AS total_fines
FROM students s
LEFT JOIN transactions t ON t.student_id = s.student_id
LEFT JOIN fines f        ON f.student_id = s.student_id
GROUP BY s.department""",

    """CREATE OR REPLACE VIEW v_peak_hours AS
SELECT HOUR(issue_date) AS hour_of_day, COUNT(*) AS issue_count
FROM transactions
GROUP BY HOUR(issue_date)
ORDER BY issue_count DESC""",

    """CREATE OR REPLACE VIEW v_most_active_students AS
SELECT s.student_id, s.full_name, s.department,
       COUNT(t.transaction_id)    AS total_borrows,
       COALESCE(SUM(f.amount), 0) AS total_fines_generated
FROM students s
LEFT JOIN transactions t ON t.student_id = s.student_id
LEFT JOIN fines f        ON f.student_id = s.student_id AND f.status = 'unpaid'
GROUP BY s.student_id, s.full_name, s.department
ORDER BY total_borrows DESC""",

    """CREATE OR REPLACE VIEW v_fine_trends AS
SELECT DATE_FORMAT(created_at, '%Y-%m') AS month,
       COUNT(*)                          AS fines_issued,
       SUM(amount)                       AS total_amount,
       SUM(CASE WHEN status='paid' THEN amount ELSE 0 END) AS collected
FROM fines
GROUP BY DATE_FORMAT(created_at, '%Y-%m')
ORDER BY month DESC""",
]

# Triggers — each is a complete CREATE TRIGGER statement (no DELIMITER needed)
TRIGGERS = [
    ("trg_enforce_borrow_limit", """
CREATE TRIGGER trg_enforce_borrow_limit
BEFORE INSERT ON transactions
FOR EACH ROW
BEGIN
    DECLARE active_cnt INT;
    DECLARE stu_status VARCHAR(20);
    SELECT status INTO stu_status FROM students WHERE student_id = NEW.student_id;
    IF stu_status IS NULL OR stu_status <> 'active' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only active students can issue books';
    END IF;
    SELECT COUNT(*) INTO active_cnt FROM transactions
    WHERE student_id = NEW.student_id AND status = 'issued';
    IF active_cnt >= 3 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Borrow limit reached (max 3 books)';
    END IF;
END"""),

    ("trg_book_unavailable_on_issue", """
CREATE TRIGGER trg_book_unavailable_on_issue
AFTER INSERT ON transactions
FOR EACH ROW
BEGIN
    UPDATE books SET is_available = FALSE WHERE book_id = NEW.book_id;
END"""),

    ("trg_book_available_on_return", """
CREATE TRIGGER trg_book_available_on_return
AFTER UPDATE ON transactions
FOR EACH ROW
BEGIN
    IF NEW.return_date IS NOT NULL AND OLD.return_date IS NULL THEN
        UPDATE books SET is_available = TRUE WHERE book_id = NEW.book_id;
    END IF;
END"""),
]

SEED_DATA = [
    # Roles — student=1, admin=2 only
    "INSERT IGNORE INTO roles (role_name) VALUES ('student'), ('admin')",

    # Branches
    """INSERT IGNORE INTO branches (branch_id, name, location) VALUES
       (1,'Main Library','Block A, Ground Floor'),
       (2,'CS&IT Branch','Block B, 2nd Floor'),
       (3,'Engineering Branch','Block C, 1st Floor')""",

    # Students — role_id 1=student, 2=admin
    # student password: password123 | admin password: admin123
    """INSERT IGNORE INTO students (student_id, full_name, email, password_hash, department, enrollment_year, semester, role_id, status) VALUES
       ('CS-2021-045','Muhammad Danish','Danish@ssuet.edu.pk','$2b$12$67u0.AL3qA9ICysRnWlpauuVVld2E.6px6m63LusLm99QIyl6If3O','CS&IT',2021,7,1,'active'),
       ('CS-2021-046','Muhammad Azhaan','Azhaan@ssuet.edu.pk','$2b$12$67u0.AL3qA9ICysRnWlpauuVVld2E.6px6m63LusLm99QIyl6If3O','CS&IT',2021,7,1,'active'),
       ('CS-2020-099','Misbah-ul-Haq','Misbah-ul-Haq@ssuet.edu.pk','$2b$12$67u0.AL3qA9ICysRnWlpauuVVld2E.6px6m63LusLm99QIyl6If3O','CS&IT',2020,1,1,'inactive'),
       ('ADMIN-001','System Admin','admin@ssuet.edu.pk','$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW','Admin',2020,1,2,'active')""",

    # Books
    """INSERT IGNORE INTO books (isbn, title, author, category, shelf_location, qr_code, branch_id) VALUES
       ('978-0132350884','Clean Code','Robert C. Martin','Software Engineering','A1-12','SSUET-LIB-CS-001',1),
       ('978-0201633610','Design Patterns','Erich Gamma','Software Engineering','A1-13','SSUET-LIB-CS-002',1),
       ('978-0262033848','Introduction to Algorithms','Cormen et al.','Algorithms','B2-04','SSUET-LIB-CS-003',2),
       ('978-0136042594','Artificial Intelligence','Russell & Norvig','AI','C3-01','SSUET-LIB-CS-004',2),
       ('978-0073523323','Database System Concepts','Silberschatz','Databases','D4-08','SSUET-LIB-CS-005',1),
       ('978-0134610993','Computer Networking','Kurose & Ross','Networks','E5-02','SSUET-LIB-CS-006',3),
       ('978-0131101630','The C Programming Language','Kernighan & Ritchie','Programming','A2-01','SSUET-LIB-CS-007',1),
       ('978-0596517748','JavaScript: The Good Parts','Douglas Crockford','Web Development','A2-05','SSUET-LIB-CS-008',2),
       ('978-1491950357','Python Data Science Handbook','Jake VanderPlas','Data Science','B3-10','SSUET-LIB-CS-009',2),
       ('978-0321125217','Domain-Driven Design','Eric Evans','Software Engineering','A1-20','SSUET-LIB-CS-010',1)""",

    # Overdue transaction seed
    """INSERT IGNORE INTO transactions (transaction_id, student_id, book_id, branch_id, issue_date, due_date, return_date, status)
       VALUES ('TXN-DUMMY-999','CS-2021-045',1,1,'2026-05-01 10:00:00','2026-05-15 10:00:00',NULL,'issued')""",

    "UPDATE books SET is_available = FALSE WHERE book_id = 1",

    """INSERT IGNORE INTO fines (transaction_id, student_id, amount, status)
       VALUES ('TXN-DUMMY-999','CS-2021-045',250.00,'unpaid')""",

    """INSERT INTO notifications (student_id, title, message, type) VALUES
       ('CS-2021-045','Overdue Book Warning','"Clean Code" was due May 15, 2026. Please return it immediately.','critical'),
       ('CS-2021-045','Library Fee Updated','The per-day overdue fine has been adjusted for Summer semester.','info')""",

    """INSERT INTO activity_logs (student_id, action, detail, status) VALUES
       ('CS-2021-045','LOGIN','{"student_id":"CS-2021-045"}','success'),
       ('CS-2021-045','BOOK_ISSUE','{"book_id":1,"title":"Clean Code"}','success'),
       ('CS-2021-046','LOGIN','{"student_id":"CS-2021-046"}','success'),
       (NULL,'FAILED_LOGIN','{"student_id":"UNKNOWN","reason":"bad_credentials"}','failure')""",

    # Admins table seed (password: admin123)
    """INSERT IGNORE INTO admins (admin_id, full_name, email, password_hash, phone, admin_role, is_active) VALUES
       ('ADMIN-001','System Admin',   'admin@ssuet.edu.pk',     '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW','021-34988000','super_admin',TRUE),
       ('ADMIN-002','Head Librarian', 'librarian@ssuet.edu.pk', '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW','021-34988001','librarian',  TRUE),
       ('ADMIN-003','Library Staff',  'staff@ssuet.edu.pk',     '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW',NULL,          'staff',      TRUE)""",
]


def run():
    print(f"Connecting to MySQL at {HOST}:{PORT} as {USER}...")
    try:
        # Step 1: Create database
        cn = mysql.connector.connect(host=HOST, port=PORT, user=USER, password=PASSWORD)
        cur = cn.cursor()
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        print(f"  Database `{DB_NAME}` ready.")
        cur.close(); cn.close()

        # Step 2: Connect to the database
        cn = mysql.connector.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, database=DB_NAME)
        cur = cn.cursor()

        # Step 3: Create tables
        print("\nCreating tables...")
        for name, ddl in TABLES:
            cur.execute(ddl)
            print(f"  ✓ {name}")
        cn.commit()

        # Step 4: Create views
        print("\nCreating views...")
        for view_sql in VIEWS:
            cur.execute(view_sql)
        cn.commit()
        print("  ✓ All views created")

        # Step 5: Create triggers (drop existing first)
        print("\nCreating triggers...")
        for trig_name, trig_sql in TRIGGERS:
            cur.execute(f"DROP TRIGGER IF EXISTS {trig_name}")
            cur.execute(trig_sql)
            print(f"  ✓ {trig_name}")
        cn.commit()

        # Step 6: Seed data
        print("\nInserting seed data...")
        for stmt in SEED_DATA:
            try:
                cur.execute(stmt)
                cn.commit()
            except mysql.connector.Error as e:
                if e.errno == 1062:  # duplicate entry — skip silently
                    cn.rollback()
                else:
                    print(f"  ! Warning: {e}")
                    cn.rollback()
        print("  ✓ Seed data inserted")

        cur.close(); cn.close()
        print(f"\n{'='*50}")
        print(f"  Setup complete! Database: {DB_NAME}")
        print(f"  Demo login:  CS-2021-045 / password123")
        print(f"  Admin login: ADMIN-001  / admin123")
        print(f"{'='*50}\n")

    except mysql.connector.Error as e:
        if e.errno == errorcode.ER_ACCESS_DENIED_ERROR:
            print("ERROR: Wrong MySQL username or password.")
            print("  Run: python setup_db.py --password YOUR_PASSWORD")
        elif e.errno == errorcode.CR_CONN_HOST_ERROR:
            print("ERROR: Cannot connect to MySQL. Is it running on port 3306?")
        else:
            print(f"ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    run()
