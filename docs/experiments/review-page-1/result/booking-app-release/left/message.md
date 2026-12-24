**My recommendation: release on Monday 10 May, without version 5 and without the account deletion.**

| Item | In 10 May release? | Why |
|---|---|---|
| Search change | Yes | Describe it as "slightly faster" |
| Refund change | Only if the 3 refund tests run and pass | It's currently untested by them |
| Booking-failure message | Yes, once you pick one | |
| Payment library v5 | **No** | It needs Node 18, and you're on 16 until at least 20 May |
| Account deletion script | **No** | Rana hasn't cleared it yet |

**Why Monday:** Thursday 6 May is the day before ticket sales, so a fault could hit at around five times normal traffic with little time to fix it. If something in this release is needed *for* the sale, tell me, because that changes the trade-off.

**What you need to know**
- **Speed:** 840 ms to 790 ms is about 6% faster, not 3x. Sam may have measured something else, but don't repeat "3x" to members.
- **Tests:** "All pass" leaves out that all three skipped tests cover refunds (full, partial and expired).
- **Security gap:** fixes for v4 stop on 30 April, and v5 can't go in before 20 May. You'd run unsupported payment code for at least three weeks, including ticket day, on either release date. It's still only December, so ask the host now for a move before April, and ask the library vendor about extended support.
- **Deletion:** "in principle" isn't a go-ahead, and deletion can't easily be undone. Make sure the script can't run automatically when you deploy.

**To send to Sam**
> Planning the release for Mon 10 May. 1) The timing log shows 840 → 790 ms median. Where does 3x come from? 2) The three refund tests were skipped. Why, and can you get them running and passing by Wed 5 May? If not, the refund change comes out. 3) v5 has to wait for the Node move, so please plan it as its own release after that. 4) Please take the deletion script out of this release and make sure the deploy can't run it.

**To send to Rana**
> We're holding the deletion of the 412 inactive accounts until you've confirmed how long we must keep payment records. Do we need to keep anything linked to those accounts, and for how long? Could you let me know by 31 March?

**To send to the hosting company**
> Security fixes for our payment library end on 30 April, and the upgrade needs Node 18 or newer. Can you move us before April, rather than 20 May? If not, what are our options?

**Booking-failure message**
- **Friendly:** "Oh no, someone just beat you to that slot! Have a look at the other times and grab another."
- **Plain:** "That slot has already been booked. Please choose another."

If members can be charged before the slot is confirmed, the message also needs to say what happens to their money, so check that with Sam.

**For you to settle**
1. Monday 10 May, with the contents above?
2. Which message?
3. If the host won't move earlier, do you accept the security gap, or look at changing hosting?

I've taken the dates to be in 2027 and worked only from what you pasted; I haven't checked the code or run the tests.
