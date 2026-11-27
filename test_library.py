"""Tests for the library system (MR-01, MR-02 and the Phase 3 refactoring).
Every rule is tested against BOTH repositories (SQLite and JSON).
Run with:  python -m unittest test_library.py -v
"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from unittest import mock

import library


class RepositoryContract:
    """Shared tests; subclasses provide make_repo()."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = self.make_repo()

    def tearDown(self):
        self.repo.close()

    # MR-01 -----------------------------------------------------------------
    def test_two_members_can_borrow_a_book_with_two_copies(self):
        self.assertTrue(library.borrow(self.repo, "S1", 1)[0])
        self.assertTrue(library.borrow(self.repo, "S2", 1)[0])

    def test_book_unavailable_when_all_copies_are_out(self):
        library.borrow(self.repo, "S1", 2)                 # only 1 copy
        self.assertEqual(library.borrow(self.repo, "S2", 2),
                         (False, "Book is unavailable"))

    def test_return_frees_a_copy(self):
        library.borrow(self.repo, "S1", 2)
        library.return_book(self.repo, "S1", 2)
        self.assertTrue(library.borrow(self.repo, "S2", 2)[0])

    def test_search_shows_available_copies(self):
        library.borrow(self.repo, "S1", 1)
        self.assertEqual(library.search_books(self.repo, "Clean"),
                         [(1, "Clean Code", "Robert Martin", 1, 2)])

    # Original rules must still hold ------------------------------------------
    def test_borrowing_limit_of_three(self):
        for book in (1, 2, 3):
            library.borrow(self.repo, "S1", book)
        self.assertEqual(library.borrow(self.repo, "S1", 3),
                         (False, "Borrowing limit reached"))

    def test_unknown_member_and_book(self):
        self.assertEqual(library.borrow(self.repo, "X9", 1), (False, "Member not found"))
        self.assertEqual(library.borrow(self.repo, "S1", 99), (False, "Book not found"))

    def test_due_date_is_14_days(self):
        due = (datetime.now() + timedelta(days=14)).date()
        self.assertEqual(library.borrow(self.repo, "S1", 1),
                         (True, "Book borrowed. Due: " + str(due)))

    def test_late_return_gives_fine(self):
        past = datetime.now() - timedelta(days=17)
        self.repo.create_loan("S1", 3, past.isoformat(),
                              (past + timedelta(days=14)).isoformat())
        self.assertEqual(library.return_book(self.repo, "S1", 3),
                         (True, "Book returned\nFine: 3"))

    def test_return_without_loan(self):
        self.assertEqual(library.return_book(self.repo, "S1", 1),
                         (False, "Active loan not found"))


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
        library.borrow(self.repo, "S1", 1)
        reopened = library.JSONRepository(self.repo.path)
        self.assertEqual(reopened.count_book_loans(1), 1)


class RefactoredHelpersTest(unittest.TestCase):
    """Phase 3: the extracted functions can now be tested on their own."""

    def test_calculate_fine(self):
        due = datetime(2026, 11, 1)
        self.assertEqual(library.calculate_fine(due, datetime(2026, 11, 4)), 3)
        self.assertEqual(library.calculate_fine(due, datetime(2026, 10, 30)), 0)

    def test_constants_hold_the_original_rules(self):
        self.assertEqual((library.MAX_LOANS, library.LOAN_DAYS, library.FINE_PER_DAY),
                         (3, 14, 1))


class SameScreenOutputTest(unittest.TestCase):
    """The menu must print the same text on both databases (MR-02)
    and the same text as before the refactoring (Phase 3)."""

    SESSION = ["2", "S1", "2", "2", "S2", "2", "1", "Martin",
               "3", "S1", "2", "2", "S2", "2", "4"]

    def run_menu(self, backend):
        tmp = tempfile.mkdtemp()

        def temp_repository(name):
            if name == "json":
                return library.JSONRepository(os.path.join(tmp, "x.json"))
            return library.SQLiteRepository(os.path.join(tmp, "x.db"))

        out = io.StringIO()
        with mock.patch.object(library, "create_repository", temp_repository), \
             mock.patch.object(sys, "argv", ["library.py", backend]), \
             mock.patch("builtins.input", side_effect=self.SESSION), \
             redirect_stdout(out):
            library.main()
        return out.getvalue().replace("Database: " + backend, "")

    def test_same_output_on_both_databases(self):
        self.assertEqual(self.run_menu("sqlite"), self.run_menu("json"))

    def test_expected_messages(self):
        out = self.run_menu("sqlite")
        due = str((datetime.now() + timedelta(days=14)).date())
        self.assertIn("Book borrowed. Due: " + due, out)
        self.assertIn("Book is unavailable", out)
        self.assertIn("2 Refactoring - Martin Fowler Available copies: 0 of 1", out)
        self.assertIn("Book returned", out)


if __name__ == "__main__":
    unittest.main()
