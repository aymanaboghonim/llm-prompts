**I recommend releasing on Monday 10 May, staying on payment library version 4, and leaving the account deletion out.** The release should go only if the three refund tests have run and passed.

## What goes in

| Item | Call | Why |
|---|---|---|
| Refund changes | **In, on condition** | All three skipped tests are refund tests (full, partial, expired), so "all tests pass" doesn't cover the code you're changing. |
| Search change | **In**, but don't call it 3x faster | The median went from 840 to 790 ms, about 6% less time. Sam may have measured something else. |
| Payment library v5 | **Out** | It needs Node 18 or newer, and you're on Node 16 until 20 May at the earliest. Neither release date works. |
| Account deletion script | **Out** | Rana agreed only "in principle" and was still checking how long payment records must be kept. Deletion may be impossible to undo. |

## When
**Monday 10 May.** Thursday 6 May is the day before ticket sales, so a fault could hit you at about five times normal traffic. I'd only choose the 6th if the sale depends on something in this release.

## The risk the date doesn't fix
Version 4 stops getting security fixes on 30 April, and you'll still be on it until at least 20 May, plus however long the version 5 release takes. That includes ticket day. You have about four months, so ask the host now for an earlier move, and ask the library's maker about extended support.

## Messages to send
**Sam**
> Planning on Monday 10 May. Can you get the three refund tests running and passing by 30 April? What did "3x faster" measure? The log shows median search going from 840 to 790 ms. v5 can't go in while we're on Node 16, so we're staying on v4. Please take the deletion script out of the release so it can't run with it. Does it touch payment records?

**Rana**
> We're leaving the account deletion out of the release until you've confirmed how long we have to keep payment records. It covers 412 accounts with no login in three years. What must we keep, and for how long, and can the rest be deleted? Could you let me know by 15 January?

**Hosting company**
> Security fixes for our payment library end on 30 April, and upgrading needs a newer Node than our 16. Can you move us before then? We'd want Node 24 if possible. If 20 May really is the earliest, can you confirm that date is firm?

Node 16 and 18 no longer get security fixes themselves, hence the request for 24. Sam should check that version 5 runs on it.

## Booking failure message
- **Friendly:** "So close! Someone else grabbed that slot just before you. Have a look at the other times and we'll get you on court."
- **Very plain:** "Someone else has booked this slot. Please choose another time."

If a failed booking never takes payment, add "You have not been charged." Check that with Sam first.

## For you to settle
1. 10 May, unless ticket sales need something from this release.
2. Whether you accept running version 4 without security fixes if the host can't move sooner.
3. Friendly or plain.

This covers only the items you sent me, so add anything else planned for the release.
