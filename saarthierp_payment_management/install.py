"""Install / uninstall lifecycle hooks (registered in hooks.py)."""

import frappe

from saarthierp_payment_management import adoption, config, setup
from saarthierp_payment_management.constants import AUDIT_DOCTYPE, STATE_DOCTYPE

# site_config key that must be explicitly true before uninstalling a site that holds workflow or audit records.
CONFIG_ALLOW_UNINSTALL_WITH_DATA = "saarthierp_payment_management_allow_uninstall_with_data"


def before_install():
	"""Adopt DocTypes left by an earlier build (no-op on a fresh site). Refuses, changing nothing, when unsafe."""
	adoption.adopt_existing_doctypes()


def override_conflicts() -> dict:
	"""Frappe resolves an overridden whitelisted method to the LAST app's override (frappe.override_whitelisted_method).
	Another app overriding one of our eight methods after us would silently remove a SaarthiERP protection. Returns
	{original method: effective target} for every method where our wrapper is not the one in effect."""
	from saarthierp_payment_management.frappe_overrides import OVERRIDES

	return {m: frappe.override_whitelisted_method(m) for m, ours in OVERRIDES.items()
		if frappe.override_whitelisted_method(m) != ours}


CONFLICT_MESSAGE = (
	"Another installed app overrides the same standard methods as SaarthiERP Payment Management, and its override is "
	"the one in effect, so SaarthiERP read and deletion protections would not apply: {0}. Resolve the conflict "
	"(app order or the other app's hooks) before using SaarthiERP Payment Management."
)


def after_install():
	"""Create the four SaarthiERP roles if missing (assigned to nobody), then refuse to finish the installation if
	another app's override would replace one of ours. Financial writes stay OFF: the switch lives in site_config and is
	never written by this app."""
	setup.ensure_roles()
	conflicts = override_conflicts()
	if conflicts:
		frappe.throw(CONFLICT_MESSAGE.format(conflicts), title="Override conflict")


def after_migrate():
	"""Re-check override precedence after every migrate (apps may have been added). Never blocks the site's migrate:
	the problem is logged to Error Log and printed for the operator."""
	conflicts = override_conflicts()
	if conflicts:
		frappe.log_error(title="SaarthiERP Payment Management: override conflict", message=CONFLICT_MESSAGE.format(conflicts))
		print("WARNING: " + CONFLICT_MESSAGE.format(conflicts))


def records_present() -> dict:
	counts = {}
	for doctype in (STATE_DOCTYPE, AUDIT_DOCTYPE):
		counts[doctype] = frappe.db.count(doctype) if frappe.db.table_exists(doctype) else 0
	return counts


def before_uninstall():
	"""Uninstalling drops this app's DocTypes and therefore their tables (frappe/installer.py remove_app), which would
	delete the payment audit history. Refuse while records exist unless the site owner has explicitly allowed it in
	site_config after taking and verifying a backup."""
	counts = records_present()
	if any(counts.values()) and not config._strict_true(frappe.conf.get(CONFIG_ALLOW_UNINSTALL_WITH_DATA)):
		frappe.throw(
			"SaarthiERP Payment Management holds workflow and audit records ("
			+ ", ".join(f"{dt}: {n}" for dt, n in counts.items())
			+ "). Uninstalling would permanently delete the payment audit history. Take and verify a backup, then set "
			f"`{CONFIG_ALLOW_UNINSTALL_WITH_DATA}: 1` in site_config.json if you really intend to delete it.",
			title="Uninstall refused",
		)
