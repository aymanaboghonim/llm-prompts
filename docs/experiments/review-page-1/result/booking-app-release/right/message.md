I've built you a review page with a card for each decision, plus draft messages to Sam, Rana and the hosting company. Nothing has been sent.

**Page:** `~/work/release-review/release.html`

It built without errors, but I couldn't check how it looks because the browser wouldn't start here. Open it, answer the cards, press "Copy answers" at the bottom and paste them back to me.

**What I recommend**

| Question | Recommendation |
|---|---|
| When | **Monday 10 May**, so you aren't changing the app the day before ticket sales |
| Payment library | **Stay on version 4** for this release, since version 5 can't run on Node 16. Ship 5 separately after the server moves |
| Refunds | **Don't release until the three skipped refund tests run and pass.** "All tests pass" doesn't cover the code you're changing |
| Old accounts | **Take the deletion script out.** Rana agreed in principle but hasn't cleared it, and deletion can't be undone |
| Search speed | **Don't say 3x.** 840 ms to 790 ms is about 6% less time |

**The biggest risk:** version 4 loses security fixes on 30 April, and the server can't move until 20 May at the earliest. That gap includes the 7 May ticket sale, and neither release date changes it. I've read your dates as 2027, which leaves about four months to get an earlier move or another way to run a newer Node, so send the hosting message soon.

**Booking-failure message**
- **Friendly:** "Sorry, someone beat you to that slot! Pick another time and we'll get you on court."
- **Very plain:** "That slot is already booked. Please choose another time."

If members can be charged before a slot is confirmed, the message also needs to say what happens to their money.
