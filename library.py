import json
import os
import sqlite3
import sys
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

DB = "library.db"
JSON_DB = "library.json"

# Business rules (Refactoring 2: named constants instead of magic numbers)
MAX_LOANS = 3          # a member can have at most 3 unreturned loans
LOAN_DAYS = 14         # normal borrowing period
FINE_PER_DAY = 1       # fine for each full day late
ACTIVE_STATUS = "ACTIVE"


# ---------------------------------------------------------------------------
# MR-02: Repository Pattern. Business logic depends on this interface only,
# so the database implementation can be replaced without touching it.
# ---------------------------------------------------------------------------
class LibraryRepository(ABC):

    @abstractmethod
    def get_member(self, member_id):
        """Return (id, status) or None."""

    @abstractmethod
    def get_book(self, book_id):
        """Return (id, title, author, total_copies) or None."""

    @abstractmethod
    def count_member_loans(self, member_id):
        """Number of unreturned loans for a member."""

    @abstractmethod
    def count_book_loans(self, book_id):
        """Number of unreturned loans for a book (copies currently out)."""

    @abstractmethod
    def search_books(self, text):
        """Return a list of (id, title, author, total_copies)."""

    @abstractmethod
    def create_loan(self, member_id, book_id, borrow_date, due_date):
        """Store a new unreturned loan."""

    @abstractmethod
    def get_active_loan(self, member_id, book_id):
        """Return (loan_id, due_date) of an unreturned loan, or None."""

    @abstractmethod
    def close_loan(self, loan_id):
        """Mark a loan as returned."""

    def close(self):
        pass


class SQLiteRepository(LibraryRepository):

    def __init__(self, path=DB):
        self.db = sqlite3.connect(path)
        self._setup()

    def _setup(self):
        c = self.db.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS members(
                id TEXT PRIMARY KEY,
                name TEXT,
                status TEXT
            )
        """)
        # MR-01: total_copies replaces the single-copy "available" flag
        c.execute("""
            CREATE TABLE IF NOT EXISTS books(
                id INTEGER PRIMARY KEY,
                title TEXT,
                author TEXT,
                total_copies INTEGER NOT NULL DEFAULT 1
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS loans(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id TEXT,
                book_id INTEGER,
                borrow_date TEXT,
                due_date TEXT,
                returned INTEGER
            )
        """)
        # A library.db created by the legacy version has no total_copies column
        columns = [row[1] for row in c.execute("PRAGMA table_info(books)")]
        if "total_copies" not in columns:
            c.execute("ALTER TABLE books ADD COLUMN total_copies INTEGER NOT NULL DEFAULT 1")

        c.execute("INSERT OR IGNORE INTO members(id, name, status) VALUES ('S1','Ali','ACTIVE')")
        c.execute("INSERT OR IGNORE INTO members(id, name, status) VALUES ('S2','Sara','ACTIVE')")
        c.execute("INSERT OR IGNORE INTO books(id, title, author, total_copies) "
                  "VALUES (1,'Clean Code','Robert Martin',2)")
        c.execute("INSERT OR IGNORE INTO books(id, title, author, total_copies) "
                  "VALUES (2,'Refactoring','Martin Fowler',1)")
        c.execute("INSERT OR IGNORE INTO books(id, title, author, total_copies) "
                  "VALUES (3,'Design Patterns','Gamma et al.',3)")
        self.db.commit()

    def get_member(self, member_id):
        c = self.db.cursor()
        c.execute("SELECT id, status FROM members WHERE id=?", (member_id,))
        return c.fetchone()

    def get_book(self, book_id):
        c = self.db.cursor()
        c.execute("SELECT id, title, author, total_copies FROM books WHERE id=?", (book_id,))
        return c.fetchone()

    def count_member_loans(self, member_id):
        c = self.db.cursor()
        c.execute("SELECT COUNT(*) FROM loans WHERE member_id=? AND returned=0", (member_id,))
        return c.fetchone()[0]

    def count_book_loans(self, book_id):
        c = self.db.cursor()
        c.execute("SELECT COUNT(*) FROM loans WHERE book_id=? AND returned=0", (book_id,))
        return c.fetchone()[0]

    def search_books(self, text):
        c = self.db.cursor()
        c.execute("""SELECT id, title, author, total_copies
                     FROM books
                     WHERE title LIKE ? OR author LIKE ?""",
                  ("%" + text + "%", "%" + text + "%"))
        return c.fetchall()

    def create_loan(self, member_id, book_id, borrow_date, due_date):
        c = self.db.cursor()
        c.execute("""INSERT INTO loans
                     (member_id, book_id, borrow_date, due_date, returned)
                     VALUES (?, ?, ?, ?, 0)""",
                  (member_id, book_id, borrow_date, due_date))
        self.db.commit()

    def get_active_loan(self, member_id, book_id):
        c = self.db.cursor()
        c.execute("""SELECT id, due_date FROM loans
                     WHERE member_id=? AND book_id=? AND returned=0""",
                  (member_id, book_id))
        return c.fetchone()

    def close_loan(self, loan_id):
        c = self.db.cursor()
        c.execute("UPDATE loans SET returned=1 WHERE id=?", (loan_id,))
        self.db.commit()

    def close(self):
        self.db.close()


class JSONRepository(LibraryRepository):
    """Second database implementation: a JSON document with three collections."""

    def __init__(self, path=JSON_DB):
        self.path = path
        if os.path.exists(path):
            with open(path) as f:
                self.data = json.load(f)
        else:
            self.data = {
                "members": [
                    {"id": "S1", "name": "Ali", "status": "ACTIVE"},
                    {"id": "S2", "name": "Sara", "status": "ACTIVE"},
                ],
                "books": [
                    {"id": 1, "title": "Clean Code", "author": "Robert Martin", "total_copies": 2},
                    {"id": 2, "title": "Refactoring", "author": "Martin Fowler", "total_copies": 1},
                    {"id": 3, "title": "Design Patterns", "author": "Gamma et al.", "total_copies": 3},
                ],
                "loans": [],
            }
            self._save()

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(self.data, f, indent=2)

    def _book_tuple(self, b):
        return (b["id"], b["title"], b["author"], b["total_copies"])

    def get_member(self, member_id):
        for m in self.data["members"]:
            if m["id"] == member_id:
                return (m["id"], m["status"])
        return None

    def get_book(self, book_id):
        for b in self.data["books"]:
            if b["id"] == book_id:
                return self._book_tuple(b)
        return None

    def count_member_loans(self, member_id):
        return sum(1 for l in self.data["loans"]
                   if l["member_id"] == member_id and l["returned"] == 0)

    def count_book_loans(self, book_id):
        return sum(1 for l in self.data["loans"]
                   if l["book_id"] == book_id and l["returned"] == 0)

    def search_books(self, text):
        t = text.lower()
        return [self._book_tuple(b) for b in self.data["books"]
                if t in b["title"].lower() or t in b["author"].lower()]

    def create_loan(self, member_id, book_id, borrow_date, due_date):
        next_id = max((l["id"] for l in self.data["loans"]), default=0) + 1
        self.data["loans"].append({
            "id": next_id, "member_id": member_id, "book_id": book_id,
            "borrow_date": borrow_date, "due_date": due_date, "returned": 0,
        })
        self._save()

    def get_active_loan(self, member_id, book_id):
        for l in self.data["loans"]:
            if l["member_id"] == member_id and l["book_id"] == book_id and l["returned"] == 0:
                return (l["id"], l["due_date"])
        return None

    def close_loan(self, loan_id):
        for l in self.data["loans"]:
            if l["id"] == loan_id:
                l["returned"] = 1
        self._save()


# ---------------------------------------------------------------------------
# Business logic: no SQL and no printing. Each function returns its result
# and main() decides how to show it (Refactoring 3).
# ---------------------------------------------------------------------------
def search_books(repo, text):
    """Return a list of (id, title, author, available_copies, total_copies)."""
    results = []
    for book_id, title, author, total in repo.search_books(text):
        available = total - repo.count_book_loans(book_id)
        results.append((book_id, title, author, available, total))
    return results


# Refactoring 1: borrow() split into small checks, one rule each
def check_member(repo, member_id):
    member = repo.get_member(member_id)
    if not member:
        return "Member not found"
    if member[1] != ACTIVE_STATUS:
        return "Member is not active"
    return None


def check_book_available(repo, book_id):
    book = repo.get_book(book_id)
    if not book:
        return "Book not found"
    if repo.count_book_loans(book_id) >= book[3]:
        return "Book is unavailable"
    return None


def check_loan_limit(repo, member_id):
    if repo.count_member_loans(member_id) >= MAX_LOANS:
        return "Borrowing limit reached"
    return None


def create_loan(repo, member_id, book_id):
    today = datetime.now()
    due = today + timedelta(days=LOAN_DAYS)
    repo.create_loan(member_id, book_id, today.isoformat(), due.isoformat())
    return due


def borrow(repo, member_id, book_id):
    """Return (success, message)."""
    error = (check_member(repo, member_id)
             or check_book_available(repo, book_id)
             or check_loan_limit(repo, member_id))
    if error:
        return False, error
    due = create_loan(repo, member_id, book_id)
    return True, "Book borrowed. Due: " + str(due.date())


def calculate_fine(due, today):
    days_late = (today - due).days
    return days_late * FINE_PER_DAY if days_late > 0 else 0


def return_book(repo, member_id, book_id):
    """Return (success, message)."""
    loan = repo.get_active_loan(member_id, book_id)
    if not loan:
        return False, "Active loan not found"

    loan_id, due_date = loan
    fine = calculate_fine(datetime.fromisoformat(due_date), datetime.now())
    repo.close_loan(loan_id)

    message = "Book returned"
    if fine:
        message += "\nFine: " + str(fine)
    return True, message


def create_repository(backend):
    if backend == "json":
        return JSONRepository()
    return SQLiteRepository()


# ---------------------------------------------------------------------------
# Presentation: the only place that reads input or prints.
# ---------------------------------------------------------------------------
def print_search_results(results):
    for book_id, title, author, available, total in results:
        print(book_id, title, "-", author,
              "Available copies:", available, "of", total)


def main():
    # MR-02: choose the database with one argument, e.g. "python library.py json"
    backend = sys.argv[1] if len(sys.argv) > 1 else "sqlite"
    repo = create_repository(backend)
    print("Database:", backend)

    while True:
        print("\nLIBRARY")
        print("1 Search")
        print("2 Borrow")
        print("3 Return")
        print("4 Exit")

        choice = input("Choice: ")

        if choice == "1":
            text = input("Search: ")
            print_search_results(search_books(repo, text))

        elif choice == "2":
            member = input("Member ID: ")
            book = int(input("Book ID: "))
            ok, message = borrow(repo, member, book)
            print(message)

        elif choice == "3":
            member = input("Member ID: ")
            book = int(input("Book ID: "))
            ok, message = return_book(repo, member, book)
            print(message)

        elif choice == "4":
            repo.close()
            break

        else:
            print("Invalid choice")


if __name__ == "__main__":
    main()
