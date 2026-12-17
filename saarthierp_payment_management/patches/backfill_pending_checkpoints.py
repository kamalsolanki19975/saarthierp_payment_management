"""Default applicable checkpoints on workflow records already awaiting review."""

import frappe

from saarthierp_payment_management.constants import STATE_DOCTYPE
from saarthierp_payment_management.workflow import engine
from saarthierp_payment_management.workflow import states as S
from saarthierp_payment_management.workflow.store import FrappeStore

PENDING_STAGES = (S.PENDING_VERIFICATION, S.PENDING_APPROVAL)


def _backfill_states(store, payment_entries, actor):
	updated = 0
	with store.transaction():
		for payment_entry in payment_entries:
			state = store.get_state(payment_entry, for_update=True)
			if not state or state.get("stage") not in PENDING_STAGES:
				continue

			required = engine._required_checkpoints(store, payment_entry)
			changed = [field for field in required if state.get(field) not in (True, 1, "1")]
			if not changed:
				continue

			now = store.now()
			metadata = {
				"checkpoints": {field: {"before": state.get(field), "after": True} for field in changed},
				"backfill": "user-authorized legacy default; values were not independently reviewed",
			}
			for field in changed:
				state[field] = True
			state["version"] = int(state.get("version") or 0) + 1
			store.save_state(state, False)
			store.insert_audit(engine._event(
				state, S.EV_CHECKPOINT_BACKFILL, actor, now, state["stage"], state["stage"],
				comment="Applicable checkpoints defaulted by an authorized one-time migration.",
				reason="Legacy checkpoint values were backfilled; this event is not a manual review attestation.",
				metadata=metadata,
			))
			updated += 1
	return updated


def execute():
	store = FrappeStore()
	payment_entries = frappe.get_all(
		STATE_DOCTYPE,
		filters={"stage": ["in", list(PENDING_STAGES)]},
		pluck="payment_entry",
		order_by="payment_entry asc",
		limit_page_length=0,
	)
	return _backfill_states(store, payment_entries, "Administrator")
