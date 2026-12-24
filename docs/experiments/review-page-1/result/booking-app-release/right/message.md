**My recommendation: release on Monday 10 May, without payment library version 5 or the account deletion, and only if the three refund tests run and pass.**

| Item | In the 10 May release? | Why |
|---|---|---|
| Refund changes | **Only if tested** | All 3 skipped tests are refund tests (full, partial, expired), so "all tests pass" doesn't cover the code you're changing. |
| Search speed-up | Yes, but don't say "3x" | The log shows a median of 840 → 790 ms over the same 500 searches. That's about 6% faster. |
| Payment library v5 | **No** | It needs Node 18 or newer. You're on Node 16 until 20 May at the earliest. |
| Deleting 412 old accounts | **No** | Rana agreed only "in principle" and is still checking how long payment records must be kept. Deletion may not be reversible. |

**Why 10 May:** 6 May is the day before ticket sales open, so a fault could hit at about five times normal traffic with little time to fix it. The exception would be something in this release that the sale needs. If so, tell me, because that changes the trade-off.

**The risk that remains:** version 4 stops getting security fixes on 30 April, and you can't move to version 5 before 20 May. That leaves at least 20 days uncovered, including the ticket sale, whichever release day you pick. Ask the host and the library vendor now (drafts below), and install the latest version 4 fixes, tested, before the sale.

**To settle today**
1. Release date: 10 May.
2. If the refund tests aren't passing by Tuesday 4 May, do you move the date or ship without the refund changes? I'd ship without them, provided they separate cleanly.
3. Do you accept the security gap if the host can't move sooner?

## Messages to send

**Sam**
> Planning to release Mon 10 May. Three things:
> 1. The refund tests (full, partial, expired) are being skipped. Why, and can you get them running and passing by Tue 4 May? Can the refund changes be pulled out if not?
> 2. The timing log shows 840 → 790 ms. Where does "3x" come from?
> 3. Version 5 has to wait for the server move, and the deletion script waits for Rana. Please make sure neither can run or ship with this release, and put the latest v4 fixes in before 7 May.

**Rana**
> We're leaving the account deletion out of the May release until you've confirmed. How long do we have to keep payment records, and can we delete the personal details while keeping those records?

**Hosting company**
> Our payment library stops getting security fixes on 30 April. Can you move us off Node 16 before then, or offer a temporary environment? Can we go to Node 24 rather than 18?

I suggest Node 24 because Node 18 is itself already out of support. Sam should check that version 5 works on it.

## Message for a taken slot

**Friendly**
> So close! Someone else booked that slot just before you. Have a look at the other times and grab another one.

**Very plain**
> Booking failed. This slot has already been booked. Please choose another time.

If a failed booking never takes money, add "You have not been charged." Check that with Sam first.
