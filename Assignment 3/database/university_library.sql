-- =====================================================================
-- QR-Based Digital Library System — ENTERPRISE EDITION v3.0
-- Sir Syed University - Computer Science & IT Department
-- Database: university_library (MySQL 8.0+)
-- =====================================================================



CREATE DATABASE university_library CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE university_library;

-- ---------------------------------------------------------------------
-- 1. ROLES (RBAC)
-- ---------------------------------------------------------------------
CREATE TABLE roles (
    role_id   INT AUTO_INCREMENT PRIMARY KEY,
    role_name VARCHAR(50) NOT NULL UNIQUE    -- 'student', 'librarian', 'admin'
) ENGINE=InnoDB;

INSERT INTO roles (role_name) VALUES ('student'), ('admin');

-- ---------------------------------------------------------------------
-- 2. BRANCHES (Multi-branch support)
-- ---------------------------------------------------------------------
CREATE TABLE branches (
    branch_id   INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    location    VARCHAR(200),
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

INSERT INTO branches (name, location) VALUES
('Main Library',        'Block A, Ground Floor'),
('CS&IT Branch',        'Block B, 2nd Floor'),
('Engineering Branch',  'Block C, 1st Floor');

-- ---------------------------------------------------------------------
-- 3. ADMINS (dedicated admin accounts, separate from students)
-- ---------------------------------------------------------------------
CREATE TABLE admins (
    admin_id      VARCHAR(20)  PRIMARY KEY,           -- e.g. ADMIN-001
    full_name     VARCHAR(120) NOT NULL,
    email         VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    phone         VARCHAR(20)  DEFAULT NULL,
    admin_role    ENUM('super_admin','librarian','staff') NOT NULL DEFAULT 'librarian',
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    last_login    DATETIME     DEFAULT NULL,
    created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Seed admin accounts (password: admin123)
INSERT INTO admins (admin_id, full_name, email, password_hash, phone, admin_role, is_active) VALUES
('ADMIN-001', 'System Admin',   'admin@ssuet.edu.pk',      '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW', '021-34988000', 'super_admin', TRUE),
('ADMIN-002', 'Head Librarian', 'librarian@ssuet.edu.pk',  '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW', '021-34988001', 'librarian',   TRUE),
('ADMIN-003', 'Library Staff',  'staff@ssuet.edu.pk',      '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW', NULL,           'staff',       TRUE);

-- ---------------------------------------------------------------------
-- 3b. ADMIN SESSIONS (separate sessions for admins table accounts)
-- ---------------------------------------------------------------------
CREATE TABLE admin_sessions (
    token       VARCHAR(512) PRIMARY KEY,
    admin_id    VARCHAR(20)  NOT NULL,
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME     NOT NULL,
    ip_address  VARCHAR(45)  DEFAULT NULL,
    user_agent  VARCHAR(255) DEFAULT NULL,
    CONSTRAINT fk_admsess_admin FOREIGN KEY (admin_id) REFERENCES admins(admin_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 4. STUDENTS
-- ---------------------------------------------------------------------
CREATE TABLE students (
    student_id        VARCHAR(20)  PRIMARY KEY,
    full_name         VARCHAR(120) NOT NULL,
    email             VARCHAR(120) NOT NULL UNIQUE,
    password_hash     VARCHAR(255) NOT NULL,
    department        VARCHAR(60)  NOT NULL DEFAULT 'CS&IT',
    enrollment_year   YEAR         NOT NULL,
    semester          TINYINT      NOT NULL DEFAULT 1,
    role_id           INT          NOT NULL DEFAULT 1,   -- 1=student, 2=admin
    status            ENUM('active','inactive','suspended','graduated')
                      NOT NULL DEFAULT 'active',
    created_at        TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_stu_role FOREIGN KEY (role_id) REFERENCES roles(role_id)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 4. BOOKS (one row per physical copy)
-- ---------------------------------------------------------------------
CREATE TABLE books (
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
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 5. TRANSACTIONS (permanent history)
-- ---------------------------------------------------------------------
CREATE TABLE transactions (
    transaction_id VARCHAR(32)  PRIMARY KEY,
    student_id     VARCHAR(20)  NOT NULL,
    book_id        INT          NOT NULL,
    branch_id      INT          NOT NULL DEFAULT 1,
    issue_date     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    due_date       DATETIME     NOT NULL,
    return_date    DATETIME     NULL,
    status         ENUM('issued','returned','overdue') NOT NULL DEFAULT 'issued',
    CONSTRAINT fk_txn_student FOREIGN KEY (student_id)
        REFERENCES students(student_id) ON DELETE RESTRICT,
    CONSTRAINT fk_txn_book    FOREIGN KEY (book_id)
        REFERENCES books(book_id)       ON DELETE RESTRICT,
    CONSTRAINT fk_txn_branch  FOREIGN KEY (branch_id)
        REFERENCES branches(branch_id),
    INDEX idx_student_status (student_id, status),
    INDEX idx_book_status    (book_id, status),
    INDEX idx_issue_date     (issue_date)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 6. SESSIONS (JWT-based token storage)
-- ---------------------------------------------------------------------
CREATE TABLE sessions (
    token       VARCHAR(512) PRIMARY KEY,      -- JWT token (longer)
    student_id  VARCHAR(20)  NOT NULL,
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME     NOT NULL,
    ip_address  VARCHAR(45)  DEFAULT NULL,
    user_agent  VARCHAR(255) DEFAULT NULL,
    CONSTRAINT fk_sess_student FOREIGN KEY (student_id)
        REFERENCES students(student_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 7. FINES
-- ---------------------------------------------------------------------
CREATE TABLE fines (
    fine_id        INT AUTO_INCREMENT PRIMARY KEY,
    transaction_id VARCHAR(32)    NOT NULL,
    student_id     VARCHAR(20)    NOT NULL,
    amount         DECIMAL(10,2)  NOT NULL DEFAULT 0.00,
    status         ENUM('unpaid','paid') NOT NULL DEFAULT 'unpaid',
    created_at     TIMESTAMP      DEFAULT CURRENT_TIMESTAMP,
    paid_at        DATETIME       NULL,
    CONSTRAINT fk_fines_txn     FOREIGN KEY (transaction_id)
        REFERENCES transactions(transaction_id) ON DELETE RESTRICT,
    CONSTRAINT fk_fines_student FOREIGN KEY (student_id)
        REFERENCES students(student_id)         ON DELETE RESTRICT,
    INDEX idx_fine_student (student_id, status)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 8. NOTIFICATIONS
-- ---------------------------------------------------------------------
CREATE TABLE notifications (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id      VARCHAR(20)  NOT NULL,
    title           VARCHAR(100) NOT NULL,
    message         TEXT         NOT NULL,
    type            ENUM('info','warning','critical') NOT NULL DEFAULT 'info',
    is_read         BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_notif_student FOREIGN KEY (student_id)
        REFERENCES students(student_id) ON DELETE CASCADE,
    INDEX idx_notif_student (student_id, is_read)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 9. ACTIVITY LOGS (every action logged)
-- ---------------------------------------------------------------------
CREATE TABLE activity_logs (
    log_id      BIGINT AUTO_INCREMENT PRIMARY KEY,
    student_id  VARCHAR(20)  NULL,               -- NULL for anonymous
    action      VARCHAR(50)  NOT NULL,            -- LOGIN, BOOK_ISSUE, BOOK_RETURN, FINE_PAYMENT, FAILED_LOGIN, etc.
    detail      TEXT         NULL,                -- JSON or description
    ip_address  VARCHAR(45)  DEFAULT NULL,
    user_agent  VARCHAR(255) DEFAULT NULL,
    status      ENUM('success','failure') NOT NULL DEFAULT 'success',
    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_log_student (student_id),
    INDEX idx_log_action  (action),
    INDEX idx_log_time    (created_at)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 10. RATE LIMITING (API throttling)
-- ---------------------------------------------------------------------
CREATE TABLE rate_limits (
    ip_address   VARCHAR(45) NOT NULL,
    endpoint     VARCHAR(100) NOT NULL,
    request_count INT         NOT NULL DEFAULT 1,
    window_start  DATETIME    NOT NULL,
    PRIMARY KEY (ip_address, endpoint)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 11. BOOK RECOMMENDATIONS CACHE
-- ---------------------------------------------------------------------
CREATE TABLE recommendation_cache (
    cache_id    INT AUTO_INCREMENT PRIMARY KEY,
    student_id  VARCHAR(20)  NOT NULL,
    book_id     INT          NOT NULL,
    score       FLOAT        NOT NULL DEFAULT 0.0,
    reason      VARCHAR(100) DEFAULT NULL,    -- 'history','department','popular','semester'
    generated_at TIMESTAMP   DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_rec_student (student_id),
    CONSTRAINT fk_rec_student FOREIGN KEY (student_id)
        REFERENCES students(student_id) ON DELETE CASCADE,
    CONSTRAINT fk_rec_book FOREIGN KEY (book_id)
        REFERENCES books(book_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- =====================================================================
-- VIEWS
-- =====================================================================

CREATE OR REPLACE VIEW v_active_loans AS
SELECT t.transaction_id, t.student_id, s.full_name, t.book_id,
       b.title, b.author, t.issue_date, t.due_date, br.name AS branch_name,
       CASE WHEN t.due_date < NOW() THEN 'overdue' ELSE 'on_time' END AS due_state
FROM transactions t
JOIN students s  ON s.student_id = t.student_id
JOIN books    b  ON b.book_id    = t.book_id
JOIN branches br ON br.branch_id = t.branch_id
WHERE t.status = 'issued';

CREATE OR REPLACE VIEW v_admin_metrics AS
SELECT
    (SELECT COUNT(*) FROM books)                                            AS total_books,
    (SELECT COUNT(*) FROM books WHERE is_available = FALSE)                AS books_issued,
    (SELECT COUNT(*) FROM transactions WHERE status = 'overdue')           AS overdue_loans,
    (SELECT COALESCE(SUM(amount), 0) FROM fines WHERE status = 'unpaid')   AS total_pending_fines,
    (SELECT COUNT(*) FROM students WHERE status = 'active')                AS active_students,
    (SELECT COUNT(*) FROM activity_logs WHERE DATE(created_at) = CURDATE()) AS logs_today;

-- Department-wise analytics view
CREATE OR REPLACE VIEW v_dept_stats AS
SELECT
    s.department,
    COUNT(DISTINCT t.student_id)  AS active_borrowers,
    COUNT(t.transaction_id)       AS total_borrows,
    COALESCE(SUM(f.amount), 0)    AS total_fines
FROM students s
LEFT JOIN transactions t ON t.student_id = s.student_id
LEFT JOIN fines f        ON f.student_id = s.student_id
GROUP BY s.department;

-- Peak issuing hours view
CREATE OR REPLACE VIEW v_peak_hours AS
SELECT
    HOUR(issue_date)        AS hour_of_day,
    COUNT(*)                AS issue_count
FROM transactions
GROUP BY HOUR(issue_date)
ORDER BY issue_count DESC;

-- Most active students view
CREATE OR REPLACE VIEW v_most_active_students AS
SELECT
    s.student_id, s.full_name, s.department,
    COUNT(t.transaction_id) AS total_borrows,
    COALESCE(SUM(f.amount), 0) AS total_fines_generated
FROM students s
LEFT JOIN transactions t ON t.student_id = s.student_id
LEFT JOIN fines f        ON f.student_id = s.student_id AND f.status = 'unpaid'
GROUP BY s.student_id, s.full_name, s.department
ORDER BY total_borrows DESC;

-- Fine trends view (monthly)
CREATE OR REPLACE VIEW v_fine_trends AS
SELECT
    DATE_FORMAT(created_at, '%Y-%m') AS month,
    COUNT(*)                          AS fines_issued,
    SUM(amount)                       AS total_amount,
    SUM(CASE WHEN status='paid' THEN amount ELSE 0 END) AS collected
FROM fines
GROUP BY DATE_FORMAT(created_at, '%Y-%m')
ORDER BY month DESC;

-- =====================================================================
-- TRIGGERS
-- =====================================================================
DELIMITER $$

-- (a) max 3 active books per student
CREATE TRIGGER trg_enforce_borrow_limit
BEFORE INSERT ON transactions
FOR EACH ROW
BEGIN
    DECLARE active_cnt INT;
    DECLARE stu_status VARCHAR(20);
    SELECT status INTO stu_status FROM students WHERE student_id = NEW.student_id;
    IF stu_status IS NULL OR stu_status <> 'active' THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Only active students can issue books';
    END IF;
    SELECT COUNT(*) INTO active_cnt
    FROM transactions
    WHERE student_id = NEW.student_id AND status = 'issued';
    IF active_cnt >= 3 THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Borrow limit reached (max 3 books)';
    END IF;
END$$

-- (b) mark book unavailable on issue
CREATE TRIGGER trg_book_unavailable_on_issue
AFTER INSERT ON transactions
FOR EACH ROW
BEGIN
    UPDATE books SET is_available = FALSE WHERE book_id = NEW.book_id;
END$$

-- (c) mark book available when returned
CREATE TRIGGER trg_book_available_on_return
AFTER UPDATE ON transactions
FOR EACH ROW
BEGIN
    IF NEW.return_date IS NOT NULL AND OLD.return_date IS NULL THEN
        UPDATE books SET is_available = TRUE WHERE book_id = NEW.book_id;
    END IF;
END$$

DELIMITER ;

-- =====================================================================
-- SEED DATA
-- =====================================================================
USE university_library;

-- Password for students: password123 | Admin password: admin123
-- role_id: 1 = student, 2 = admin
INSERT INTO students (student_id, full_name, email, password_hash, department, enrollment_year, semester, role_id, status) VALUES
('CS-2021-045', 'Muhammad Danish',  'Danish@ssuet.edu.pk',       '$2b$12$67u0.AL3qA9ICysRnWlpauuVVld2E.6px6m63LusLm99QIyl6If3O', 'CS&IT', 2021, 7, 1, 'active'),
('CS-2021-046', 'Muhammad Azhaan', 'Azhaan@ssuet.edu.pk',       '$2b$12$67u0.AL3qA9ICysRnWlpauuVVld2E.6px6m63LusLm99QIyl6If3O', 'CS&IT', 2021, 7, 1, 'active'),
('CS-2020-099', 'Misbah-ul-Haq',   'Misbah-ul-Haq@ssuet.edu.pk','$2b$12$67u0.AL3qA9ICysRnWlpauuVVld2E.6px6m63LusLm99QIyl6If3O', 'CS&IT', 2020, 1, 1, 'inactive'),
('ADMIN-001',   'System Admin',     'admin@ssuet.edu.pk',        '$2b$10$3HJ8.Pgv6Dk5Dtx6nxylzuQxr2nHVQjQ8OdVy0ZZzXGOElb/fRGwW', 'Admin',   2020, 1, 2, 'active');

INSERT INTO books (isbn, title, author, category, shelf_location, qr_code, branch_id) VALUES
('978-0132350884', 'Clean Code',                     'Robert C. Martin',  'Software Engineering', 'A1-12', 'SSUET-LIB-CS-001', 1),
('978-0201633610', 'Design Patterns',                'Erich Gamma',       'Software Engineering', 'A1-13', 'SSUET-LIB-CS-002', 1),
('978-0262033848', 'Introduction to Algorithms',     'Cormen et al.',     'Algorithms',           'B2-04', 'SSUET-LIB-CS-003', 2),
('978-0136042594', 'Artificial Intelligence',        'Russell & Norvig',  'AI',                   'C3-01', 'SSUET-LIB-CS-004', 2),
('978-0073523323', 'Database System Concepts',       'Silberschatz',      'Databases',            'D4-08', 'SSUET-LIB-CS-005', 1),
('978-0134610993', 'Computer Networking',            'Kurose & Ross',     'Networks',             'E5-02', 'SSUET-LIB-CS-006', 3),
('978-0131101630', 'The C Programming Language',     'Kernighan & Ritchie','Programming',         'A2-01', 'SSUET-LIB-CS-007', 1),
('978-0596517748', 'JavaScript: The Good Parts',     'Douglas Crockford', 'Web Development',      'A2-05', 'SSUET-LIB-CS-008', 2),
('978-1491950357', 'Python Data Science Handbook',   'Jake VanderPlas',   'Data Science',         'B3-10', 'SSUET-LIB-CS-009', 2),
('978-0321125217', 'Domain-Driven Design',           'Eric Evans',        'Software Engineering', 'A1-20', 'SSUET-LIB-CS-010', 1);

-- 30 additional books — modern CS courses
INSERT INTO books (isbn, title, author, category, shelf_location, qr_code, branch_id) VALUES
-- Machine Learning & Deep Learning
('978-1491962299', 'Hands-On Machine Learning',              'Aurélien Géron',        'Machine Learning',     'C3-05', 'SSUET-LIB-CS-011', 2),
('978-0262035613', 'Deep Learning',                          'Goodfellow et al.',     'Machine Learning',     'C3-06', 'SSUET-LIB-CS-012', 2),
('978-1617294433', 'Deep Learning with Python',              'François Chollet',      'Machine Learning',     'C3-07', 'SSUET-LIB-CS-013', 2),
('978-1492032649', 'Machine Learning with Scikit-Learn',     'Aurélien Géron',        'Machine Learning',     'C3-08', 'SSUET-LIB-CS-014', 1),

-- Cybersecurity & Ethical Hacking
('978-1492077862', 'The Web Application Hacker\'s Handbook', 'Stuttard & Pinto',      'Cybersecurity',        'F1-01', 'SSUET-LIB-CS-015', 1),
('978-0134685991', 'Computer Security: Art and Science',     'Matt Bishop',           'Cybersecurity',        'F1-02', 'SSUET-LIB-CS-016', 1),
('978-1492056553', 'Practical Malware Analysis',             'Sikorski & Honig',      'Cybersecurity',        'F1-03', 'SSUET-LIB-CS-017', 3),
('978-1119560326', 'Ethical Hacking and Penetration Testing','Rafay Baloch',          'Cybersecurity',        'F1-04', 'SSUET-LIB-CS-018', 2),

-- Cloud Computing & DevOps
('978-1492077053', 'Cloud Native Patterns',                  'Cornelia Davis',        'Cloud Computing',      'G2-01', 'SSUET-LIB-CS-019', 1),
('978-1491975459', 'Kubernetes in Action',                   'Marko Luksa',           'Cloud Computing',      'G2-02', 'SSUET-LIB-CS-020', 2),
('978-1492083504', 'Docker: Up & Running',                   'Sean Kane & Karl Matthias','DevOps',            'G2-03', 'SSUET-LIB-CS-021', 1),
('978-0321601919', 'Continuous Delivery',                    'Jez Humble & David Farley','DevOps',            'G2-04', 'SSUET-LIB-CS-022', 3),

-- Mobile & Web Development
('978-1491927007', 'Learning React',                         'Alex Banks & Eve Porcello','Web Development',   'A2-10', 'SSUET-LIB-CS-023', 2),
('978-1492052203', 'Flutter in Action',                      'Eric Windmill',         'Mobile Development',   'A2-11', 'SSUET-LIB-CS-024', 2),
('978-1617294631', 'Android Programming: Big Nerd Ranch',    'Phillips & Stewart',    'Mobile Development',   'A2-12', 'SSUET-LIB-CS-025', 1),
('978-0135264027', 'Node.js Design Patterns',                'Mario Casciaro',        'Web Development',      'A2-13', 'SSUET-LIB-CS-026', 1),

-- Data Structures & Algorithms (Advanced)
('978-0672324536', 'Data Structures & Algorithms in Java',   'Robert Lafore',         'Data Structures',      'B2-10', 'SSUET-LIB-CS-027', 1),
('978-0984782857', 'Cracking the Coding Interview',          'Gayle Laakmann McDowell','Algorithms',          'B2-11', 'SSUET-LIB-CS-028', 2),
('978-0486428987', 'Graph Theory',                           'Frank Harary',          'Algorithms',           'B2-12', 'SSUET-LIB-CS-029', 1),

-- Operating Systems & Systems Programming
('978-0133594681', 'Operating System Concepts',              'Silberschatz et al.',   'Operating Systems',    'H1-01', 'SSUET-LIB-CS-030', 1),
('978-0131429383', 'Modern Operating Systems',               'Andrew Tanenbaum',      'Operating Systems',    'H1-02', 'SSUET-LIB-CS-031', 2),
('978-0131411548', 'The Linux Programming Interface',        'Michael Kerrisk',       'Operating Systems',    'H1-03', 'SSUET-LIB-CS-032', 3),

-- Compiler Design & Theory
('978-0321486813', 'Compilers: Principles, Techniques & Tools','Aho et al.',          'Compiler Design',      'H2-01', 'SSUET-LIB-CS-033', 1),
('978-0262162708', 'Introduction to the Theory of Computation','Michael Sipser',      'Theory of Computation','H2-02', 'SSUET-LIB-CS-034', 2),

-- Software Testing & Quality
('978-0321534460', 'The Art of Software Testing',            'Myers et al.',          'Software Testing',     'A1-25', 'SSUET-LIB-CS-035', 1),
('978-1491950357', 'Agile Testing',                          'Lisa Crispin',          'Software Testing',     'A1-26', 'SSUET-LIB-CS-036', 2),

-- Computer Vision & NLP
('978-1491978238', 'Programming Computer Vision with Python','Jan Erik Solem',        'Computer Vision',      'C4-01', 'SSUET-LIB-CS-037', 2),
('978-1491954348', 'Natural Language Processing with Python','Bird, Klein & Loper',   'NLP',                  'C4-02', 'SSUET-LIB-CS-038', 2),

-- Blockchain & Distributed Systems
('978-1491920497', 'Mastering Bitcoin',                      'Andreas Antonopoulos',  'Blockchain',           'I1-01', 'SSUET-LIB-CS-039', 1),
('978-1492054238', 'Designing Distributed Systems',          'Brendan Burns',         'Distributed Systems',  'I1-02', 'SSUET-LIB-CS-040', 3);

-- Past overdue loan for testing
INSERT INTO transactions (transaction_id, student_id, book_id, branch_id, issue_date, due_date, return_date, status) VALUES
('TXN-DUMMY-999', 'CS-2021-045', 1, 1, '2026-05-01 10:00:00', '2026-05-15 10:00:00', NULL, 'issued');

UPDATE books SET is_available = FALSE WHERE book_id = 1;

INSERT INTO fines (transaction_id, student_id, amount, status) VALUES
('TXN-DUMMY-999', 'CS-2021-045', 250.00, 'unpaid');

INSERT INTO notifications (student_id, title, message, type) VALUES
('CS-2021-045', 'Overdue Book Warning',    '"Clean Code" was due May 15, 2026. Please return it immediately.',     'critical'),
('CS-2021-045', 'Library Fee Updated',     'The per-day overdue fine has been adjusted for Summer semester.',       'info');

-- Sample activity logs
INSERT INTO activity_logs (student_id, action, detail, status) VALUES
('CS-2021-045', 'LOGIN',       '{"student_id":"CS-2021-045"}',                     'success'),
('CS-2021-045', 'BOOK_ISSUE',  '{"book_id":1,"title":"Clean Code"}',               'success'),
('CS-2021-046', 'LOGIN',       '{"student_id":"CS-2021-046"}',                     'success'),
(NULL,          'FAILED_LOGIN','{"student_id":"UNKNOWN","reason":"bad_credentials"}','failure');
