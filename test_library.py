"""Tests for MR-01 (multiple copies) and MR-02 (replaceable database).
Every test runs against BOTH repositories, so the business behaviour
must be identical whichever database is used.
Run with:  python -m unittest test_library.py -v
"""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta

import library


class RepositoryContract:
    """Shared tests; subclasses provide make_repo()."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = self.make_repo()

    def tearDown(self):
        self.repo.close()

    def run_quiet(self, func, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            result = func(self.repo, *args)
        return result, out.getvalue()

    # MR-01 -----------------------------------------------------------------
    def test_two_members_can_borrow_a_book_with_two_copies(self):
        self.assertTrue(self.run_quiet(library.borrow, "S1", 1)[0])
        self.assertTrue(self.run_quiet(library.borrow, "S2", 1)[0])

    def test_book_unavailable_when_all_copies_are_out(self):
        self.run_quiet(library.borrow, "S1", 2)          # only 1 copy
        ok, out = self.run_quiet(library.borrow, "S2", 2)
        self.assertFalse(ok)
        self.assertIn("Book is unavailable", out)

    def test_return_frees_a_copy(self):
        self.run_quiet(library.borrow, "S1", 2)
        self.run_quiet(library.return_book, "S1", 2)
        self.assertTrue(self.run_quiet(library.borrow, "S2", 2)[0])

    def test_search_shows_available_copies(self):
        self.run_quiet(library.borrow, "S1", 1)
        _, out = self.run_quiet(library.search_books, "Clean")
        self.assertIn("Available copies: 1 of 2", out)

    # Original rules must still hold (behaviour unchanged) -------------------
    def test_borrowing_limit_of_three(self):
        for book in (1, 2, 3):
            self.run_quiet(library.borrow, "S1", book)
        ok, out = self.run_quiet(library.borrow, "S1", 3)
        self.assertFalse(ok)
        self.assertIn("Borrowing limit reached", out)

    def test_unknown_member_and_book(self):
        self.assertIn("Member not found", self.run_quiet(library.borrow, "X9", 1)[1])
        self.assertIn("Book not found", self.run_quiet(library.borrow, "S1", 99)[1])

    def test_due_date_is_14_days(self):
        _, out = self.run_quiet(library.borrow, "S1", 1)
        self.assertIn(str((datetime.now() + timedelta(days=14)).date()), out)

    def test_late_return_prints_fine(self):
        past = datetime.now() - timedelta(days=17)
        self.repo.create_loan("S1", 3, past.isoformat(),
                              (past + timedelta(days=14)).isoformat())
        _, out = self.run_quiet(library.return_book, "S1", 3)
        self.assertIn("Fine: 3", out)

    def test_return_without_loan(self):
        self.assertIn("Active loan not found",
                      self.run_quiet(library.return_book, "S1", 1)[1])


class SQLiteRepositoryTest(RepositoryContract, unittest.TestCase):
    def make_repo(self):
        return library.SQLiteRepository(os.path.join(self.tmp, "t.db"))

    def test_upgrades_a_legacy_database(self):
        import sqlite3
        path = os.path.join(self.tmp, "legacy.db")
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE books(id INTEGER PRIMARY KEY, title TEXT, author TEXT, available INTEGER)")
        db.commit(); db.close()
        repo = library.SQLiteRepository(path)
        self.assertEqual(repo.get_book(1)[3], 2)
        repo.close()


class JSONRepositoryTest(RepositoryContract, unittest.TestCase):
    def make_repo(self):
        return library.JSONRepository(os.path.join(self.tmp, "t.json"))

    def test_data_persists_after_reopening(self):
        self.run_quiet(library.borrow, "S1", 1)
        reopened = library.JSONRepository(self.repo.path)
        self.assertEqual(reopened.count_book_loans(1), 1)


class SameBehaviourTest(unittest.TestCase):
    """MR-02: the same session must print the same thing on both databases."""

    def session(self, repo):
        out = io.StringIO()
        with redirect_stdout(out):
            library.borrow(repo, "S1", 2)
            library.borrow(repo, "S2", 2)
            library.search_books(repo, "Martin")
            library.return_book(repo, "S1", 2)
            library.borrow(repo, "S2", 2)
        repo.close()
        return out.getvalue()

    def test_identical_output(self):
        tmp = tempfile.mkdtemp()
        a = self.session(library.SQLiteRepository(os.path.join(tmp, "a.db")))
        b = self.session(library.JSONRepository(os.path.join(tmp, "b.json")))
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
