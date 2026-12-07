# Business UAT checklist — 0.2.0

> Run with financial writes OFF (`saarthierp_payments_financial_writes` absent / 0). Use test suppliers and amounts only.

| # | Role | Step | Expected | Pass / notes |
|---|---|---|---|---|
| 1 | any | Open `/saarthierp` signed out | SaarthiERP sign-in, no ERPNext Desk | |
| 2 | Creator | Sign in through the normal `/login` | Lands on SaarthiERP Overview | |
| 3 | Creator | New payment: company, supplier, bank mode, amount, reference, organisation fields | Inline errors until complete; draft created | |
| 4 | Creator | Pay invoices: select two invoices, allocate part of one | Allocated / unallocated totals correct; draft shows allocations | |
| 5 | Creator | Submit for verification | Status "Pending verification"; verifiers notified | |
| 6 | Verifier | Verification Centre → open → Return with reason | Creator sees the reason; status "Returned" | |
| 7 | Creator | Resubmit | Back in the verifier queue | |
| 8 | Verifier | Verify with comment | Status "Pending approval"; approvers notified | |
| 9 | Approver who verified it | Open the payment | No Approve button; direct attempt refused | |
| 10 | Approver | Approve | "Approved, not posted" (writes OFF); creator notified | |
| 11 | Approver | Reject another payment with reason | In Rejected Payments with reason and approver | |
| 12 | any | Activity tab / Audit Centre | Every step with actor, time, comments | |
| 13 | Other-company user | Open the payment URL | "Payment not found" | |
| 14 | User without a SaarthiERP role | Sign in at `/saarthierp` | "No access" screen | |
| 15 | Super Admin | Users & Roles | Role holders listed; changes made on the user record | |
| 16 | any | Phone: navigation drawer, lists, payment detail, dark mode | Usable, readable, no sideways scrolling | |
| 17 | any | Sign out | Back to sign-in; the back button shows no data | |

Sign-off: business owner ____________   date ________   finance owner ____________   date ________
