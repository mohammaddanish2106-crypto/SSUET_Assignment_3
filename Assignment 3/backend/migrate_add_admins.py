"""
Migration: Add admins + admin_sessions tables to university_library.
Run once:  python migrate_add_admins.py
           python migrate_add_admins.py --password yourpassword
"""

import sys
import mysql.connector
from mysql.connector import errorcode

HOST     = "127.0.0.1"
PORT     = 3306
USER     = "root"
PASSWORD = ""
DB_NAME  = "university_library"

if "--password" in sys.argv:
    PASSWORD = sys.argv[sys.argv.index("--password") + 1]

STEPS = [
    # ── 1. admins table ──────────────────────────────────────────────
    ("Create admins table", """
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
) ENGINE=InnoDB
"""),

    # ── 2. admin_sessions table ───────────────────────────────────────
    ("Create admin_sessions table", """
CREATE TABLE IF NOT EXISTS admin_sessions (
    token       VARCHAR(512) PRIMARY KEY,
    admin_id    VARCHAR(20)  NOT NULL,
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME     NOT NULL,
    ip_address  VARCHAR(45)  DEFAULT NULL,
    user_agent  VARCHAR(255) DEFAULT NULL,
    CONSTRAINT fk_admsess_admin
        FOREIGN KEY (admin_id) REFERENCES admins(admin_id) ON DELETE CASCADE
) ENGINE=InnoDB
"""),

    # ── 3. Seed admin accounts (password for all: admin123) ───────────
    # Hash: $2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW
    ("Seed admin accounts", """
INSERT IGNORE INTO admins
    (admin_id, full_name, email, password_hash, phone, admin_role, is_active)
VALUES
    ('ADMIN-001', 'System Admin',
     'admin@ssuet.edu.pk',
     '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW',
     '021-34988000', 'super_admin', TRUE),

    ('ADMIN-002', 'Head Librarian',
     'librarian@ssuet.edu.pk',
     '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW',
     '021-34988001', 'librarian', TRUE),

    ('ADMIN-003', 'Library Staff',
     'staff@ssuet.edu.pk',
     '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW',
     NULL, 'staff', TRUE)
"""),
]


def run():
    print(f"Connecting to {HOST}:{PORT} / {DB_NAME} as {USER} ...")
    try:
        cn  = mysql.connector.connect(
            host=HOST, port=PORT, user=USER,
            password=PASSWORD, database=DB_NAME
        )
        cur = cn.cursor()

        for label, sql in STEPS:
            print(f"  → {label} ...", end=" ")
            try:
                cur.execute(sql)
                cn.commit()
                print("OK")
            except mysql.connector.Error as e:
                cn.rollback()
                if e.errno == 1062:          # duplicate entry — seed already there
                    print("already exists, skipped")
                else:
                    print(f"ERROR: {e}")
                    raise

        cur.close()
        cn.close()

        print()
        print("=" * 50)
        print("  Migration complete!")
        print()
        print("  Admin login credentials (password: admin123):")
        print("    ADMIN-001  System Admin    (super_admin)")
        print("    ADMIN-002  Head Librarian  (librarian)")
        print("    ADMIN-003  Library Staff   (staff)")
        print("=" * 50)

    except mysql.connector.Error as e:
        if e.errno == errorcode.ER_ACCESS_DENIED_ERROR:
            print("ERROR: Wrong MySQL username or password.")
            print("  Run:  python migrate_add_admins.py --password YOUR_PASSWORD")
        elif e.errno == errorcode.CR_CONN_HOST_ERROR:
            print("ERROR: Cannot connect to MySQL. Is it running on port 3306?")
        else:
            print(f"ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    run()
