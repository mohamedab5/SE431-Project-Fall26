import json
import os
import sqlite3
import sys
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

DB = "library.db"
JSON_DB = "library.json"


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
# Business logic: no SQL here any more, only calls to the repository.
# ---------------------------------------------------------------------------
def search_books(repo, text):
    rows = repo.search_books(text)
    for row in rows:
        # MR-01: available copies are derived from active loans
        available = row[3] - repo.count_book_loans(row[0])
        print(row[0], row[1], "-", row[2],
              "Available copies:", available, "of", row[3])
    return rows


def borrow(repo, member_id, book_id):
    member = repo.get_member(member_id)

    if not member:
        print("Member not found")
        return False

    if member[1] != "ACTIVE":
        print("Member is not active")
        return False

    book = repo.get_book(book_id)

    if not book:
        print("Book not found")
        return False

    # MR-01: unavailable only when every copy is on loan
    if repo.count_book_loans(book_id) >= book[3]:
        print("Book is unavailable")
        return False

    if repo.count_member_loans(member_id) >= 3:
        print("Borrowing limit reached")
        return False

    today = datetime.now()
    due = today + timedelta(days=14)

    repo.create_loan(member_id, book_id, today.isoformat(), due.isoformat())

    print("Book borrowed. Due:", due.date())

    return True


def return_book(repo, member_id, book_id):
    loan = repo.get_active_loan(member_id, book_id)

    if not loan:
        print("Active loan not found")
        return False

    loan_id = loan[0]
    due = datetime.fromisoformat(loan[1])
    today = datetime.now()

    late = (today - due).days
    fine = late if late > 0 else 0

    # MR-01: no "available" flag to reset; closing the loan frees the copy
    repo.close_loan(loan_id)

    print("Book returned")

    if fine:
        print("Fine:", fine)

    return True


def create_repository(backend):
    if backend == "json":
        return JSONRepository()
    return SQLiteRepository()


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
            search_books(repo, text)

        elif choice == "2":
            member = input("Member ID: ")
            book = int(input("Book ID: "))
            borrow(repo, member, book)

        elif choice == "3":
            member = input("Member ID: ")
            book = int(input("Book ID: "))
            return_book(repo, member, book)

        elif choice == "4":
            repo.close()
            break

        else:
            print("Invalid choice")


if __name__ == "__main__":
    main()
