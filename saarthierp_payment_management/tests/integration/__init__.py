"""Phase 1.4.2 REAL Frappe integration tests IT-35 ... IT-40 (prepared, NOT RUN).

These modules run only on a disposable, owner-approved integration site (see it_guard.py). File names deliberately do
not match `test*.py`, so the mocked suite (tests/run_tests.py, unittest discovery) never imports them, and so a stray
`bench run-tests --app saarthierp_payment_management` on any other site does not pick them up either.
"""
