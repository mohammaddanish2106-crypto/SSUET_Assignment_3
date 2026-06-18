# ER / EER Diagram — SSUET Digital Library

**Sir Syed University of Engineering & Technology — CS & IT Department**

---

## Entities Overview

| Table | Type | Primary Key | Description |
|---|---|---|---|
| `roles` | Master | `role_id` | Two roles: student (1), admin (2) |
| `branches` | Master | `branch_id` | Physical library locations |
| `students` | Core | `student_id` | All users (students and admins) |
| `books` | Core | `book_id` | One row per physical book copy |
| `transactions` | Event | `transaction_id` | Borrow/return event, never deleted |
| `sessions` | Auth | `token` | Active JWT sessions |
| `fines` | Financial | `fine_id` | Overdue fines per transaction |
| `notifications` | Messaging | `notification_id` | In-app alerts per student |
| `activity_logs` | Audit | `log_id` | Full audit trail of all actions |
| `rate_limits` | Security | `(ip_address, endpoint)` | DB-backed request throttling |
| `recommendation_cache` | Cache | `cache_id` | AI recommendation pre-computed scores |

---

## Entity-Relationship Diagram (Mermaid)

Paste the block below into [mermaid.live](https://mermaid.live) to render.

```mermaid
erDiagram

  ROLES {
    int     role_id     PK
    varchar role_name   UK
  }

  BRANCHES {
    int     branch_id  PK
    varchar name
    varchar location
    timestamp created_at
  }

  STUDENTS {
    varchar   student_id      PK
    varchar   full_name
    varchar   email           UK
    varchar   password_hash
    varchar   department
    year      enrollment_year
    tinyint   semester
    int       role_id         FK
    enum      status
    timestamp created_at
  }

  BOOKS {
    int       book_id        PK
    varchar   isbn
    varchar   title
    varchar   author
    varchar   category
    varchar   shelf_location
    varchar   qr_code        UK
    boolean   is_available
    int       branch_id      FK
    timestamp added_on
  }

  TRANSACTIONS {
    varchar  transaction_id  PK
    varchar  student_id      FK
    int      book_id         FK
    int      branch_id       FK
    datetime issue_date
    datetime due_date
    datetime return_date
    enum     status
  }

  SESSIONS {
    varchar   token       PK
    varchar   student_id  FK
    timestamp created_at
    datetime  expires_at
    varchar   ip_address
    varchar   user_agent
  }

  FINES {
    int      fine_id        PK
    varchar  transaction_id FK
    varchar  student_id     FK
    decimal  amount
    enum     status
    timestamp created_at
    datetime  paid_at
  }

  NOTIFICATIONS {
    int       notification_id PK
    varchar   student_id      FK
    varchar   title
    text      message
    enum      type
    boolean   is_read
    timestamp created_at
  }

  ACTIVITY_LOGS {
    bigint    log_id     PK
    varchar   student_id FK
    varchar   action
    text      detail
    varchar   ip_address
    varchar   user_agent
    enum      status
    timestamp created_at
  }

  RATE_LIMITS {
    varchar  ip_address     PK
    varchar  endpoint       PK
    int      request_count
    datetime window_start
  }

  RECOMMENDATION_CACHE {
    int      cache_id     PK
    varchar  student_id   FK
    int      book_id      FK
    float    score
    varchar  reason
    timestamp generated_at
  }

  ROLES         ||--o{ STUDENTS             : "assigned to"
  BRANCHES      ||--o{ BOOKS                : "shelved in"
  BRANCHES      ||--o{ TRANSACTIONS         : "processed at"
  STUDENTS      ||--o{ TRANSACTIONS         : "borrows"
  STUDENTS      ||--o{ SESSIONS             : "owns"
  STUDENTS      ||--o{ FINES                : "charged"
  STUDENTS      ||--o{ NOTIFICATIONS        : "receives"
  STUDENTS      ||--o{ ACTIVITY_LOGS        : "generates"
  STUDENTS      ||--o{ RECOMMENDATION_CACHE : "has"
  BOOKS         ||--o{ TRANSACTIONS         : "borrowed in"
  BOOKS         ||--o{ RECOMMENDATION_CACHE : "referenced in"
  TRANSACTIONS  ||--o| FINES                : "generates"
```

---

## Relationships & Cardinality

| Relationship | Type | Notes |
|---|---|---|
| ROLES → STUDENTS | 1 : N | Each student has exactly one role |
| BRANCHES → BOOKS | 1 : N | Each book belongs to one branch |
| BRANCHES → TRANSACTIONS | 1 : N | Each transaction records its branch |
| STUDENTS → TRANSACTIONS | 1 : N | A student can have many transactions over time, but max **3** with `status = issued` simultaneously |
| STUDENTS → SESSIONS | 1 : N | One student can have multiple active JWT sessions |
| STUDENTS → FINES | 1 : N | A student can accumulate many fines |
| STUDENTS → NOTIFICATIONS | 1 : N | Notifications are per-student |
| STUDENTS → ACTIVITY_LOGS | 1 : N | Every login, issue, return, payment is logged |
| BOOKS → TRANSACTIONS | 1 : N | A book has one transaction history, but at most **1** active (`is_available = FALSE`) |
| TRANSACTIONS → FINES | 1 : 0..1 | At most one fine per transaction (generated on overdue return) |

---

## EER Notes

### Specialisation: `STUDENTS.status`
Controls system access and eligibility:
- `active` — can log in, borrow books
- `inactive` — cannot log in
- `suspended` — cannot log in
- `graduated` — cannot log in

### Specialisation: `STUDENTS.role_id`
Controls page access:
- `1` (student) — student dashboard
- `2` (admin) — admin control panel

### Weak Entity: `TRANSACTIONS`
`TRANSACTIONS` is the central event entity. It is uniquely identified by `transaction_id` (a `TXN-` prefixed UUID). Rows are **never deleted** — a return is modeled by setting `return_date` and updating `status`. This preserves complete history.

`status` values:
- `issued` — currently borrowed
- `returned` — returned on time
- `overdue` — returned late (fine generated)

### Derived Attribute: `BOOKS.is_available`
`is_available` could be derived from `transactions` (check if any row with this `book_id` has `status = issued`), but it is **materialized** as a column for O(1) lookup performance. It is kept in sync by two database triggers:
- `trg_book_unavailable_on_issue` — sets `FALSE` after INSERT on transactions
- `trg_book_available_on_return` — sets `TRUE` after UPDATE when `return_date` is set

### Audit: `ACTIVITY_LOGS`
`student_id` is nullable — anonymous actions such as `FAILED_LOGIN` from unknown IDs are also recorded. This provides a complete security audit trail.

---

## Database Indexes

| Table | Index | Columns | Purpose |
|---|---|---|---|
| `books` | `idx_qr` | `qr_code` | Fast QR scan lookup |
| `books` | `idx_avail` | `is_available` | Fast availability filter |
| `books` | `idx_cat` | `category` | Category filter on catalog |
| `transactions` | `idx_student_status` | `student_id, status` | Active loan count per student |
| `transactions` | `idx_book_status` | `book_id, status` | Check if book is issued |
| `transactions` | `idx_issue_date` | `issue_date` | Date-range analytics queries |
| `fines` | `idx_fine_student` | `student_id, status` | My fines lookup |
| `notifications` | `idx_notif_student` | `student_id, is_read` | Unread notification count |
| `activity_logs` | `idx_log_student` | `student_id` | Per-student log filter |
| `activity_logs` | `idx_log_action` | `action` | Admin log filter by action |
| `activity_logs` | `idx_log_time` | `created_at` | Time-range log queries |
| `recommendation_cache` | `idx_rec_student` | `student_id` | Cached recs per student |

---

## Database Views

| View | Description |
|---|---|
| `v_active_loans` | All currently issued books with student name, branch, and due state |
| `v_admin_metrics` | Single-row KPI summary: total books, issued, overdue, fines, active students, logs today |
| `v_dept_stats` | Per-department: active borrowers, total borrows, total fines |
| `v_peak_hours` | Transactions grouped by hour of day |
| `v_most_active_students` | Students ranked by total borrows with unpaid fines |
| `v_fine_trends` | Monthly fine issuance and collection totals |

---

## Database Triggers

| Trigger | Event | Purpose |
|---|---|---|
| `trg_enforce_borrow_limit` | BEFORE INSERT on `transactions` | Blocks issue if student is not `active` or already has 3 active loans |
| `trg_book_unavailable_on_issue` | AFTER INSERT on `transactions` | Sets `books.is_available = FALSE` |
| `trg_book_available_on_return` | AFTER UPDATE on `transactions` | Sets `books.is_available = TRUE` when `return_date` is set |

These triggers act as the **database-layer enforcement** of business rules, independent of the application layer. The application also enforces the same rules at the API level, giving defense in depth.

---

## ASCII Relationship Overview

```
┌─────────┐        ┌──────────────┐        ┌──────────┐
│  ROLES  │ 1    N │   STUDENTS   │ 1    N │ SESSIONS │
│  role_id│───────>│  student_id  │───────>│  token   │
└─────────┘        │  role_id  FK │        └──────────┘
                   │  status      │
                   └──────┬───────┘
                          │ 1
          ┌───────────────┼───────────────┐
          │ N             │ N             │ N
   ┌──────┴──────┐  ┌─────┴──────┐  ┌────┴──────────┐
   │TRANSACTIONS │  │   FINES    │  │ NOTIFICATIONS │
   │ txn_id   PK │  │ fine_id PK │  │ notif_id   PK │
   │ student_id  │  │ txn_id  FK │  │ student_id FK │
   │ book_id  FK │  │ student_id │  └───────────────┘
   │ branch_id FK│  └────────────┘
   │ status      │
   └──────┬──────┘
          │ N
   ┌──────┴──────┐        ┌──────────┐
   │    BOOKS    │        │ BRANCHES │
   │  book_id PK │ N    1 │branch_id │
   │  qr_code UK │───────>│  name    │
   │ is_available│        └──────────┘
   │ branch_id FK│
   └─────────────┘
```
