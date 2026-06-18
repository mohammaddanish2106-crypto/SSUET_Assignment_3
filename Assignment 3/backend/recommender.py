"""
AI Recommendation Engine — SSUET Digital Library
Combines four signals:
  1. borrowing_history  — books in same categories the student has read
  2. department         — books matched to department curriculum
  3. semester           — books suited to academic level
  4. popularity         — globally most-borrowed books
Uses a weighted score to rank and deduplicate results.
"""

from db import get_conn

# Department → preferred categories mapping
DEPT_CATEGORIES = {
    "CS&IT":   ["Software Engineering", "Algorithms", "AI", "Databases", "Networks", "Programming"],
    "CS":      ["Software Engineering", "Algorithms", "Programming", "AI"],
    "SE":      ["Software Engineering", "Design Patterns", "Programming", "Databases"],
    "IT":      ["Networks", "Databases", "Web Development", "Programming"],
    "CE":      ["Algorithms", "Programming", "Networks"],
    "EE":      ["Algorithms", "Programming"],
    "Admin":   [],
}

# Semester → complexity preference (higher semester = prefer advanced books)
def semester_boost(semester):
    if semester <= 2:
        return ["Introduction", "Fundamentals", "Basics"]
    elif semester <= 4:
        return ["Concepts", "Principles"]
    else:
        return ["Advanced", "Design", "Architecture", "Systems"]


def get_recommendations(student_id, department="CS&IT", semester=1, limit=6):
    """
    Returns a list of recommended books with scores and reasoning labels.
    """
    try:
        cn  = get_conn()
        cur = cn.cursor(dictionary=True)

        # 1. Books student already borrowed (to exclude)
        cur.execute(
            "SELECT DISTINCT book_id FROM transactions WHERE student_id=%s",
            (student_id,)
        )
        already_borrowed = {r["book_id"] for r in cur.fetchall()}

        # 2. Categories from borrowing history
        history_categories = []
        if already_borrowed:
            fmt = ",".join(["%s"] * len(already_borrowed))
            cur.execute(
                f"SELECT DISTINCT category FROM books WHERE book_id IN ({fmt})",
                list(already_borrowed)
            )
            history_categories = [r["category"] for r in cur.fetchall()]

        # 3. Fetch all available books the student hasn't read
        cur.execute(
            "SELECT book_id, title, author, category, isbn FROM books WHERE is_available=TRUE"
        )
        all_books = [b for b in cur.fetchall() if b["book_id"] not in already_borrowed]

        # 4. Popularity scores (borrow count per book)
        cur.execute(
            """SELECT book_id, COUNT(*) AS borrow_count
               FROM transactions GROUP BY book_id"""
        )
        popularity = {r["book_id"]: r["borrow_count"] for r in cur.fetchall()}
        max_pop    = max(popularity.values(), default=1)

        cur.close(); cn.close()

        dept_cats    = DEPT_CATEGORIES.get(department, [])
        sem_keywords = semester_boost(semester)

        scored = []
        for book in all_books:
            score  = 0.0
            reason = []

            # History signal (weight 0.4)
            if book["category"] in history_categories:
                score  += 0.4
                reason.append("history")

            # Department signal (weight 0.3)
            if book["category"] in dept_cats:
                score  += 0.3
                reason.append("department")

            # Semester / level signal (weight 0.15)
            title_lower = book["title"].lower()
            if any(kw.lower() in title_lower for kw in sem_keywords):
                score  += 0.15
                reason.append("semester")

            # Popularity signal (weight 0.15, normalized)
            pop_score  = popularity.get(book["book_id"], 0) / max_pop
            score     += 0.15 * pop_score
            if pop_score > 0.3:
                reason.append("popular")

            scored.append({
                "book_id":  book["book_id"],
                "title":    book["title"],
                "author":   book["author"],
                "category": book["category"],
                "score":    round(score, 4),
                "reason":   ", ".join(reason) if reason else "general",
            })

        # Sort by score descending, return top N
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:limit]

    except Exception as e:
        return []
