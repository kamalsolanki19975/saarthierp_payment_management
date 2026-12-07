# Payment workflow rules — 0.2.0

## Scope

Only **outgoing payments to suppliers** (Payment Entry with payment type *Pay* and party type *Supplier*) go
through the workflow. Receipts (including supplier refunds), customer and employee payments and internal transfers do not.

## Stages

Pending Verification → (Verification Completed) → Pending Approval → Approved → Submitted.

The other stages:
- **Returned by Verifier:** back to the original creator for correction.
- **Rejected by Approver:** final; a new Payment Entry is needed.
- **Accounting Submission Failed:** approval kept; retry possible.
- **Cancelled.**
- **Closed - Not Eligible.**

## People

| Rule | |
|---|---|
| Creator and Verifier may be the same person | yes |
| Approver must differ from Creator and Verifier | yes; anyone who submitted or edited the payment in the current review is also excluded |
| Who may verify / approve | any user with the Verifier / Approver role and access to the payment's company. The first action wins; others see who acted, when and why |
| Who submits for verification | only the payment's original creator |

## Changes to a payment

| Situation | Effect |
|---|---|
| Edit while Pending Verification, Pending Approval or Approved | the review restarts at Pending Verification (approval revoked); history kept |
| Edit while Returned | recorded; the creator resubmits for a fresh review |
| Supplier Bank Account **master** changed | no effect |
| The Payment Entry's own destination (`party_bank_account`) changed | review restarts |
| The payment stops being an outgoing supplier payment while under review | **closed** (`Closed - Not Eligible`), actor and reason recorded; no further review action. The original creator may submit the **same** Payment Entry again once it is an outgoing supplier payment again; this starts a fresh verification and approval cycle |

## Failed accounting submission

1. **The failure:** approval is kept, and the failure (what, why, which fields) is recorded.
2. **Approval-preserving corrections:** only completing **previously blank** `reference_no` and/or `reference_date`
   (required by ERPNext for bank payments). All of the following must hold:
   - the failure classified the field as missing;
   - the editor is the original Creator or an Approver;
   - the editor has write permission and field-level permission for those fields;
   - no other field and no company changed.

   The correction is audited with before and after values, the user, the time, and the label
   "post-approval correction after a failed accounting submission".
3. **Anything else** revokes approval and restarts verification. That includes:
   - changing or clearing an existing value;
   - any other field (amounts, party, beneficiary bank account, accounts, invoice references, deductions, custom fields);
   - an edit by anyone else.
4. **Retry:** by an Approver with submit permission who isn't excluded by separation of duties. Retry never submits twice.

## In-app notifications

In-app only (Frappe Notification Log, type Alert): no e-mail and no SMS. Notifications are created after the change is
committed. Every recipient must have access to the payment's company and read permission on the Payment Entry. The person
who acted is never notified. Delivery is best-effort: if the background queue (Redis) is unavailable, the action
still succeeds and is reported as done, the notification is not delivered, and the failure is written to the site log
(`notification_enqueue_failed`). Users always see pending work in their queue on the portal.

| Event | Who is notified |
|---|---|
| Submitted for verification | every eligible Verifier |
| Changed during review (review restarted) | every eligible Verifier |
| Verified | every eligible Approver, except the creator and anyone who submitted, verified or edited it in this review |
| Returned / approved / rejected | the original creator |
| Posted to accounts | the original creator |
| Posting failed | the original creator and the approver |
| Corrected after a failed posting (approval kept) | the approver |
| Review closed (no longer eligible) | the original creator |

## Submission boundary (0.2.0-rc.4)

Outgoing supplier Payment Entries cannot be submitted directly in ERPNext (Desk, REST, scripts or jobs). They are
posted only by SaarthiERP after a valid approval, and only while financial writes are enabled. Other Payment Entry
types and cancellation follow standard ERPNext permissions.

## Financial writes

Off by default. Approval never posts to accounts unless the site owner sets `saarthierp_payments_financial_writes: 1`.

## Branch

Not supported. ERPNext's Branch has no company link and Payment Entry has no branch field.
