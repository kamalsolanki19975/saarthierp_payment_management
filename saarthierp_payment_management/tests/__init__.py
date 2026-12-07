"""Isolated Phase 1 tests. Importing this package installs the fake frappe module first (see fake_frappe),
unless an explicit real-site integration run is executing inside Frappe (SAARTHIERP_IT_SITE_OK)."""

import os
import sys

if not (os.environ.get("SAARTHIERP_IT_SITE_OK") and "frappe" in sys.modules and not getattr(sys.modules["frappe"], "_is_fake", False)):
	from saarthierp_payment_management.tests import fake_frappe

	fake_frappe.install()
