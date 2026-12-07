"""Hard gate: refuse to run anywhere except a disposable, owner-approved SaarthiERP integration site.

ALL of the following must hold, otherwise IntegrationEnvironmentRefused is raised before any fixture is written:

1. the site name starts with SITE_PREFIX;
2. site_config contains MARKER_KEY with the exact value MARKER_VALUE (written only when the owner-approved
   integration site is created; never present on production);
3. the database name is set and is not one of the operator-supplied production database names;
4. the bench path is not Frappe's default bench location nor an operator-supplied production bench path;
5. site_config has `allow_tests` = 1 (Frappe's own requirement for run-tests, commands/testing.py:350-355);
6. for HTTP tests, the base URL host is loopback (127.0.0.1 / localhost / ::1) and the port is not a production port.

Production identifiers are NOT shipped with the app (since release 0.1.1-rc.1). The operator supplies them, comma-separated,
in the environment of the process that runs the tests:
	SAARTHIERP_IT_DENY_DB_NAMES      production database name(s)
	SAARTHIERP_IT_DENY_BENCH_PATHS   production bench path(s)
They are names only (no credentials), compared and never used to connect. Without them the gate is still fail-safe:
a site is accepted only with the explicit integration marker, the site-name prefix and allow_tests (rules 1, 2, 5).
"""

import os
from urllib.parse import urlparse

SITE_PREFIX = "saarthierp-it-"
MARKER_KEY = "saarthierp_integration_site"
MARKER_VALUE = "disposable-phase1-4-2"
DEFAULT_DENY_BENCH_PATHS = frozenset({"/home/frappe/frappe-bench"})  # Frappe's default bench location
PRODUCTION_HTTP_PORTS = frozenset({80, 443, 8000})
LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


class IntegrationEnvironmentRefused(RuntimeError):
	pass


def _env_set(name):
	return frozenset(v.strip().rstrip("/") for v in os.environ.get(name, "").split(",") if v.strip())


def production_db_names():
	return _env_set("SAARTHIERP_IT_DENY_DB_NAMES")


def production_bench_paths():
	return DEFAULT_DENY_BENCH_PATHS | _env_set("SAARTHIERP_IT_DENY_BENCH_PATHS")


def check_site(site: str, conf: dict, bench_path: str) -> None:
	"""Pure check (unit-testable without Frappe)."""
	problems = []
	if not (site or "").startswith(SITE_PREFIX):
		problems.append(f"site name must start with {SITE_PREFIX!r}")
	if (conf or {}).get(MARKER_KEY) != MARKER_VALUE:
		problems.append(f"site_config must contain {MARKER_KEY} = {MARKER_VALUE!r}")
	if (conf or {}).get("db_name") in production_db_names() or not (conf or {}).get("db_name"):
		problems.append("database name is missing or is the production database")
	if str(bench_path).rstrip("/") in production_bench_paths():
		problems.append("bench path is the production bench")
	if str((conf or {}).get("allow_tests")) not in ("1", "True", "true"):
		problems.append("site_config allow_tests must be 1")
	if problems:
		raise IntegrationEnvironmentRefused("Refusing to run integration tests: " + "; ".join(problems))


def check_base_url(base_url: str) -> None:
	parsed = urlparse(base_url or "")
	port = parsed.port or (443 if parsed.scheme == "https" else 80)
	if parsed.hostname not in LOOPBACK:
		raise IntegrationEnvironmentRefused("HTTP integration tests run only against a loopback URL.")
	if port in PRODUCTION_HTTP_PORTS:
		raise IntegrationEnvironmentRefused(f"Port {port} is reserved for production; use the isolated bench's port.")


def assert_isolated_site() -> None:
	"""Call inside a Frappe context (bench run-tests / bench execute) before anything else."""
	import frappe
	from frappe.utils import get_bench_path

	check_site(frappe.local.site, dict(frappe.local.conf or {}), get_bench_path())
