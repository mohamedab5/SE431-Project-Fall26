# SE431 Project – Library Management System (Reengineered)

SE431 Software Maintenance and Evolution, Fall 2026

## Team

| Name | Role |
|---|---|
| Mohammed Abdullah Al-jurbui | Code: repo setup, MR implementation, refactoring, metrics, final system |
| Faisal Ahmed al-mutairi | Phase 1 analysis, Phase 2 written analysis |
| Azzam Aldhaifi | Phase 4, project management, slides, video, report assembly |

## How to run

Requires Python 3. No installation needed.

```
python library.py          # uses the SQLite database (library.db)
python library.py json     # uses the JSON database (library.json)
```

The database file is created with sample data on the first run.
Sample members: S1, S2. Sample books: 1 (2 copies), 2 (1 copy), 3 (3 copies).

## How to run the tests

```
python -m unittest test_library.py -v
```

24 tests check the business rules on both databases and confirm that both produce the same output.

## Project structure

| File | Contents |
|---|---|
| `library.py` | The system: repository interface, SQLite and JSON repositories, business logic, menu |
| `test_library.py` | Unit tests for both databases |
| `docs/` | Phase 1, 2 and 5 documents and diagrams |

## What changed from the legacy system

| Change | Commit |
|---|---|
| Legacy code made runnable (indentation restored, `__main__` fixed) | 01 |
| MR-01: multiple copies per book (`total_copies` replaces the `available` flag) | 03 |
| MR-02: replaceable database (repository pattern with SQLite and JSON) | 03 |
| Refactoring: `borrow()` split into small functions, named constants, output separated from logic | 04 |

## Commit history

| Commit | Description |
|---|---|
| 01 | Initial legacy system |
| 02 | Program comprehension analysis |
| 03 | Maintenance Request incorporation |
| 04 | Refactor borrowing module |
| 05 | Add Equipment Borrowing System analysis for re-use |
| 06 | Final reengineered system |
