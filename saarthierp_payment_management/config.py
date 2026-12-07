"""Fail-closed reading of the SaarthiERP safety switches. Pure module: callers pass the config mapping."""

from saarthierp_payment_management.constants import CONFIG_FINANCIAL_WRITES


def _strict_true(value) -> bool:
	# Only an explicit 1 / True / "1" / "true" enables a switch. Missing, malformed or any other value: OFF.
	if value is True or (isinstance(value, int) and not isinstance(value, bool) and value == 1):
		return True
	if isinstance(value, str) and value.strip().lower() in ("1", "true"):
		return True
	return False


def financial_writes_enabled(conf) -> bool:
	"""True only when site_config explicitly enables financial writes. Default (key absent): False."""
	try:
		value = conf.get(CONFIG_FINANCIAL_WRITES)
	except Exception:
		return False
	return _strict_true(value)
