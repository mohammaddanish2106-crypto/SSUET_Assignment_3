# API Documentation — SSUET Digital Library v3.0

**Sir Syed University of Engineering & Technology — CS & IT Department**

Base URL (HTTP): `http://localhost:5000`
Base URL (HTTPS): `https://localhost:5443`

---

## Authentication

All protected endpoints require a JWT bearer token in the request header:

```
Authorization: Bearer <jwt_token>
```

Tokens are issued by `POST /api/auth/login` and expire after **8 hours**.
They are also invalidated server-side on logout (deleted from the `sessions` table).

---

## Roles

| role_id | Name    | Capabilities |
|---------|---------|--------------|
| 1       | student | All student-facing endpoints |
| 2       | admin   | All student endpoints + admin endpoints (books, students, metrics, logs) |

The role is embedded in the JWT and also enforced server-side via `@role_required`.

---

## Rate Limits

| Endpoint group | Limit |
|---|---|
| `POST /api/auth/login`, `POST /api/auth/signup` | 10 requests / minute / IP |
| Write endpoints (issue, return, pay, add/delete book) | 30 requests / minute / IP |
| Read endpoints (GET) | 120 requests / minute / IP |
| Global (all endpoints) | 200 requests / minute / IP |
| Daily cap | 1000 requests / day / IP |

Exceeding a limit returns HTTP `429` with:
```json
{ "success": false, "error": "Too many requests. Please slow down." }
```

---

## Common Response Format

All endpoints return JSON. Success responses include `"success": true`.
Error responses include `"success": false` and `"error": "<message>"`.

### HTTP Status Codes

| Code | Meaning |
|------|---------|
| 200  | OK |
| 201  | Created |
| 400  | Bad request / missing fields |
| 401  | Missing, expired, or invalid token |
| 403  | Account inactive or insufficient role |
| 404  | Resource not found |
| 409  | Business rule conflict (duplicate, limit reached, already returned, etc.) |
| 429  | Rate limit exceeded |
| 500  | Internal server error |

---

## Endpoints

---

### Auth

#### `POST /api/auth/login`
No auth required. Rate-limited (10/min).

Request:
```json
{ "student_id": "CS-2021-045", "password": "password123" }
```

Response `200`:
```json
{
  "success": true,
  "token": "<jwt>",
  "student": {
    "id":         "CS-2021-045",
    "name":       "Muhammad Danish",
    "department": "CS&IT",
    "semester":   7,
    "role":       "student"
  }
}
```

Errors:
- `400` — `student_id` or `password` missing
- `401` — invalid credentials
- `403` — account is not `active`

---

#### `POST /api/auth/signup`
No auth required. Rate-limited (10/min).

Request:
```json
{
  "name":       "Ali Hassan",
  "student_id": "CS-2024-101",
  "email":      "ali@ssuet.edu.pk",
  "password":   "mypassword",
  "semester":   3
}
```

Response `201`:
```json
{ "success": true, "message": "Signup successful" }
```

Notes:
- `student_id` must match pattern `[A-Za-z0-9_-]+`, max 20 chars.
- Department and enrollment year are auto-derived from the student ID prefix (e.g. `CS-2024-101` → department `CS`, year `2024`). Defaults to `CS&IT`.
- Password must be at least 8 characters.
- `email` must be a valid RFC-format email, max 100 chars.
- All new accounts are assigned `role_id = 1` (student) and `status = active`.

Errors:
- `400` — missing or invalid fields
- `409` — Student ID or email already registered

---

#### `POST /api/auth/logout`
Auth required.

Response `200`:
```json
{ "success": true }
```

Deletes the current token from the `sessions` table immediately.

---

### Books

#### `GET /api/books`
Auth required.

Query parameters (all optional):

| Param | Type | Description |
|-------|------|-------------|
| `search` | string | Full-text search on title, author, ISBN (max 100 chars) |
| `category` | string | Exact category match (max 80 chars) |
| `branch_id` | integer | Filter by branch (1–9999) |

Response `200`:
```json
{
  "success": true,
  "books": [
    {
      "book_id": 2,
      "isbn": "978-0201633610",
      "title": "Design Patterns",
      "author": "Erich Gamma",
      "category": "Software Engineering",
      "shelf_location": "A1-13",
      "qr_code": "SSUET-LIB-CS-002",
      "is_available": true,
      "branch_name": "Main Library"
    }
  ]
}
```

---

#### `GET /api/books/categories`
Auth required.

Response `200`:
```json
{ "success": true, "categories": ["AI", "Algorithms", "Databases", "…"] }
```

---

#### `GET /api/books/<book_id>/qr.png`
No auth required. Returns the QR code as a PNG image for printing.

---

#### `POST /api/admin/books`
Auth required. Admin only.

Request:
```json
{
  "isbn":           "978-0000000000",
  "title":          "My Book",
  "author":         "Author Name",
  "category":       "Programming",
  "qr_code":        "SSUET-LIB-CS-999",
  "shelf_location": "A1-99",
  "branch_id":      1
}
```

Response `201`:
```json
{ "success": true, "book_id": 42 }
```

Notes:
- `qr_code` must be globally unique.
- `shelf_location` is optional.
- `branch_id` defaults to `1` if omitted.

Errors:
- `400` — missing required fields or invalid format
- `409` — QR code already exists

---

#### `DELETE /api/admin/books/<book_id>`
Auth required. Admin only.

Response `200`:
```json
{ "success": true }
```

Errors:
- `404` — book not found
- `409` — book is currently issued (cannot delete)

---

### Issue & Return

#### `POST /api/issue`
Auth required.

Request:
```json
{ "qr_code": "SSUET-LIB-CS-002" }
```

Response `200`:
```json
{
  "success": true,
  "transaction_id": "TXN-A1B2C3D4E5F6G7H8",
  "book": {
    "id":     2,
    "title":  "Design Patterns",
    "author": "Erich Gamma"
  },
  "issue_date": "2026-06-14T10:30:00",
  "due_date":   "2026-06-28T10:30:00"
}
```

Business rules enforced:
- Student must be `active`
- Student must have fewer than 3 active loans
- Book must exist and be available

Errors:
- `400` — `qr_code` missing
- `404` — QR code not found
- `409` — borrow limit reached, or book already issued

---

#### `POST /api/return`
Auth required.

Request:
```json
{ "transaction_id": "TXN-A1B2C3D4E5F6G7H8" }
```

Response `200`:
```json
{ "success": true, "fine_generated": 0.0 }
```

If the book is overdue, `fine_generated` contains the rupee amount charged (days overdue × Rs. 20/day).
A fine record is created and a notification is sent to the student.

Errors:
- `400` — `transaction_id` missing
- `404` — transaction not found or belongs to another student
- `409` — book already returned

---

### Student Data

#### `GET /api/my/active`
Auth required.

Response `200`:
```json
{
  "success": true,
  "loans": [
    {
      "transaction_id": "TXN-…",
      "book_id":        3,
      "title":          "Introduction to Algorithms",
      "author":         "Cormen et al.",
      "issue_date":     "2026-06-01T09:00:00",
      "due_date":       "2026-06-15T09:00:00",
      "is_overdue":     1,
      "branch_name":    "CS&IT Branch"
    }
  ]
}
```

---

#### `GET /api/my/history`
Auth required.

Response `200`:
```json
{
  "success": true,
  "history": [
    {
      "transaction_id": "TXN-…",
      "title":          "Clean Code",
      "author":         "Robert C. Martin",
      "issue_date":     "2026-05-01T10:00:00",
      "due_date":       "2026-05-15T10:00:00",
      "return_date":    null,
      "status":         "issued"
    }
  ]
}
```

---

#### `GET /api/my/fines`
Auth required.

Response `200`:
```json
{
  "success": true,
  "fines": [
    {
      "fine_id":    1,
      "title":      "Clean Code",
      "amount":     250.00,
      "status":     "unpaid",
      "created_at": "2026-05-16T10:00:00",
      "paid_at":    null
    }
  ]
}
```

---

#### `POST /api/fines/pay`
Auth required.

Request:
```json
{ "fine_id": 1 }
```

Response `200`:
```json
{ "success": true, "message": "Payment successful" }
```

Also sets the related transaction status to `returned`.

Errors:
- `400` — `fine_id` missing or invalid
- `404` — fine not found or belongs to another student
- `409` — fine already paid

---

#### `GET /api/my/notifications`
Auth required.

Response `200`:
```json
{
  "success": true,
  "notifications": [
    {
      "notification_id": 1,
      "title":     "Overdue Book Warning",
      "message":   "\"Clean Code\" was due May 15, 2026. Please return it immediately.",
      "type":      "critical",
      "is_read":   false,
      "created_at":"2026-05-16T00:00:00"
    }
  ]
}
```

Notification types: `info`, `warning`, `critical`.

---

#### `POST /api/my/notifications/read`
Auth required.

Marks all of the authenticated student's notifications as read.

Response `200`:
```json
{ "success": true }
```

---

#### `GET /api/my/recommendations`
Auth required.

Response `200`:
```json
{
  "success": true,
  "recommendations": [
    {
      "book_id":  9,
      "title":    "Python Data Science Handbook",
      "author":   "Jake VanderPlas",
      "category": "Data Science",
      "score":    0.7,
      "reason":   "department, popular"
    }
  ]
}
```

Returns up to 6 books. Books already borrowed by the student are excluded.

Scoring weights:
- `history` — 0.40 (same category as previously borrowed books)
- `department` — 0.30 (curriculum-mapped categories)
- `semester` — 0.15 (title keyword: intro/fundamentals vs advanced/architecture)
- `popular` — 0.15 (normalized global borrow count)

---

### Branches

#### `GET /api/branches`
Auth required.

Response `200`:
```json
{
  "success": true,
  "branches": [
    { "branch_id": 1, "name": "Main Library",      "location": "Block A, Ground Floor", "created_at": "…" },
    { "branch_id": 2, "name": "CS&IT Branch",      "location": "Block B, 2nd Floor",    "created_at": "…" },
    { "branch_id": 3, "name": "Engineering Branch","location": "Block C, 1st Floor",    "created_at": "…" }
  ]
}
```

---

### Public Statistics

#### `GET /api/stats`
Auth required.

Returns library-wide statistics used by the student dashboard.

Response `200`:
```json
{
  "success":      true,
  "most_active":  [ { "full_name": "…", "department": "…", "total_borrows": 5 } ],
  "popular_books":[ { "title": "…", "author": "…", "category": "…", "borrow_count": 10 } ],
  "peak_hours":   [ { "hour_of_day": 11, "issue_count": 8 } ],
  "fine_trends":  [ { "month": "Jun 2026", "fines_issued": 3, "total_amount": 150.0, "collected": 50.0 } ],
  "dept_stats":   [ { "department": "CS&IT", "total_students": 10, "total_borrows": 25, "total_fines": 500.0 } ]
}
```

---

### Admin Endpoints

All admin endpoints require `role_id = 2` (admin). Students receive `403`.

---

#### `GET /api/admin/metrics`
Admin only.

Returns comprehensive analytics data for the admin dashboard.

Response `200`:
```json
{
  "success": true,
  "summary": {
    "total_issued":     3,
    "overdue_books":    1,
    "active_borrowers": 2,
    "active_students":  4,
    "logs_today":       12,
    "fine_summary": {
      "outstanding": 250.00,
      "collected":   100.00
    },
    "active_inventory": {
      "total":     40,
      "available": 37,
      "borrowed":  3
    }
  },
  "defaulters":           [ { "student_id": "…", "full_name": "…", "title": "…", "days_overdue": 30 } ],
  "daily_transactions":   [ { "tx_date": "2026-06-14", "tx_count": 4 } ],
  "most_borrowed":        [ { "title": "…", "count": 15 } ],
  "dept_stats":           [ { "department": "…", "active_borrowers": 3, "total_borrows": 20, "total_fines": 200.0 } ],
  "peak_hours":           [ { "hour_of_day": 10, "issue_count": 6 } ],
  "fine_trends":          [ { "month": "2026-06", "fines_issued": 2, "total_amount": 100.0, "collected": 50.0 } ],
  "most_active_students": [ { "student_id": "…", "full_name": "…", "department": "…", "total_borrows": 8, "total_fines_generated": 0 } ],
  "branch_stats":         [ { "name": "Main Library", "total_issued": 25 } ]
}
```

---

#### `GET /api/admin/activities`
Admin only.

Returns the 20 most recent transactions.

Response `200`:
```json
{
  "success": true,
  "activities": [
    {
      "transaction_id": "TXN-…",
      "full_name":      "Muhammad Danish",
      "title":          "Clean Code",
      "status":         "issued",
      "issue_date":     "2026-06-14T10:00:00"
    }
  ]
}
```

---

#### `GET /api/admin/students`
Admin only.

Response `200`:
```json
{
  "success": true,
  "students": [
    {
      "student_id":      "CS-2021-045",
      "full_name":       "Muhammad Danish",
      "email":           "Danish@ssuet.edu.pk",
      "department":      "CS&IT",
      "enrollment_year": 2021,
      "semester":        7,
      "status":          "active",
      "role_name":       "student",
      "total_borrows":   3
    }
  ]
}
```

---

#### `PATCH /api/admin/students/<student_id>`
Admin only.

Request:
```json
{ "status": "suspended" }
```

Valid status values: `active`, `inactive`, `suspended`, `graduated`.

Response `200`:
```json
{ "success": true }
```

Errors:
- `400` — invalid student_id format or invalid status value
- `404` — student not found

---

#### `GET /api/admin/logs`
Admin only.

Query parameters:

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `page` | integer | `1` | Page number |
| `per_page` | integer | `50` | Rows per page (max 200) |
| `action` | string | — | Filter by action name |

Logged actions: `LOGIN`, `LOGOUT`, `FAILED_LOGIN`, `SIGNUP`, `BOOK_ISSUE`, `BOOK_RETURN`, `FINE_PAYMENT`, `RATE_LIMIT_HIT`, `BOOK_ADD`, `BOOK_DELETE`, `STUDENT_STATUS_UPDATE`

Response `200`:
```json
{
  "success": true,
  "total":   120,
  "page":    1,
  "logs": [
    {
      "log_id":     1,
      "student_id": "CS-2021-045",
      "action":     "LOGIN",
      "detail":     "{\"ip\": \"127.0.0.1\"}",
      "ip_address": "127.0.0.1",
      "user_agent": "Mozilla/5.0 …",
      "status":     "success",
      "created_at": "2026-06-14T10:00:00"
    }
  ]
}
```

---

## Security Summary

| Mechanism | Implementation |
|---|---|
| Authentication | JWT HS256, 8-hour expiry, server-side revocation |
| Passwords | bcrypt cost factor 12 |
| SQL injection | Parameterized queries (`%s`) everywhere |
| Input sanitization | `bleach.clean()` + per-field regex validators |
| Rate limiting | Flask-Limiter (per-IP, per-endpoint) + DB-backed secondary layer |
| Role enforcement | `@role_required("admin")` decorator, checked on every admin route |
| HTTPS | TLS 1.2+ via Python `ssl.SSLContext` with self-signed cert |
| Security headers | HSTS, CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy |
| Audit trail | Every significant action written to `activity_logs` |
