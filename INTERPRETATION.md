# Findings and Interpretation

**Course/NetID:** ACC 625, fmpuccio

This file is entirely yours — `bot.py` never reads or writes it. `FACTS.md`, the CSVs, and the charts are the computed half of this lab; this file is the judgment half. Replace every bracketed placeholder below with your actual answer. A few sentences per item is normally enough.

## Part 2 — Logins by day of week

Yes, the pattern fits a company whose staff work Monday–Friday and log in many times a day. Each weekday has 232,287–252,117 attempts, while Saturday has 59,952 (about a quarter of a weekday) and Sunday 22,234 (under a tenth). Some weekend use is normal (catching up, on-call staff), though Saturday at almost three times Sunday is worth noting. Monday (235,521) and Thursday (232,287) are the lowest weekdays, but that is explained by the holidays: Memorial Day, Labor Day (both Mondays) and Thanksgiving (a Thursday) each had under 200 logins. On a typical day every weekday is within about 1% of the others (roughly 8,000–8,100).

The chart makes the weekday-versus-weekend drop and the Saturday-versus-Sunday gap obvious at a glance, which is hard to see by comparing six-digit numbers. It can also mislead slightly: Monday and Thursday look a little short, as if that were a weekly habit, when the real cause is three holidays.

## Part 3 — The failure-rate list

Two usernames stand far apart from everyone else (overall failure rate 19.85%). **`Admin`** failed all 1,277 of its attempts (100%) and is not in the employee file: it looks like someone guessing a generic account name, and the attempts came from 42 countries and 330 IP addresses. **`EJeanneau51`** failed 81.99% of 10,526 attempts, one of the busiest accounts and 25 points above the next user (57.07%). That is not an employee forgetting a password: 8,444 of those failures were a single burst from North Korea on July 4 (see Part 5), so this real employee's account was the target of a password-guessing attack. Below these two, the rates fall off gradually (57% to 37%) with no sharp break.

**Post-termination logins:** 4,595 logins happened at least one day after the employee's termination date (3,413 successful, 1,182 failed), from five former employees; 88 more on the termination day itself were excluded. The most serious is **`KMathwen54`**, terminated on 2013-09-14 yet used throughout the whole log period (3,255 logins, 2,289 successful). The four 2022 leavers (`BAldington1`, `DOlech99`, `HMacMenamin51`, `RGiannoni72`) all kept logging in successfully until the end of the log, which suggests access is not removed when people leave.

**Inactive accounts (30+ days, not terminated):** Two still-employed people have not logged in successfully for 30+ days as of December 1, 2022: **`AFilon70`** (last login 2022-08-16, 107 days) and **`EJeanneau51`** (last login 2022-10-17, 45 days). `EJeanneau51` is the same account attacked on July 4, so its going quiet deserves follow-up; both accounts should be reviewed and disabled if the people are no longer active. Three more still-employed people never logged in at all during the period.

**Non-employee logins:** 1,277 attempts used a username not in the employee file, all of them `Admin`, and none succeeded. The failures came from 42 countries (none from the U.S.), led by China (220), Canada (168) and Germany (159), spread over 191 days and 330 IP addresses. This looks like automated guessing of a generic account name; the control held (no success), but the activity should be reported and blocked.

## Part 4 — Who deleted the records

Your candidate and one-sentence reasoning:

**ECarluccio12.** ECarluccio12 appears directly next to 11 of the 810 log rows that border the 418 gaps in `LogEntry`, about 7.4 times what their share of overall login activity (0.18%) would predict and the highest ratio among the 36 users with enough neighbor rows to rank reliably. These rows are spread across 7 of the 13 dates on which gaps occur (May 28 – Aug 9, 2022), during which the account was continuously active, so the pattern is hard to attribute to chance or to one coincidental session, though it remains circumstantial because the log records logins, not deletions.

Additional test before concluding: confirm whether ECarluccio12 had write or delete rights on the authentication log table during May–August 2022, and review the database's own change history (audit trail or transaction log) for deletions made under that account on the 13 gap dates. If they had no delete rights, the pattern points to coincidence or to someone else using their credentials; if the change history shows deletions under their account, the circumstantial case becomes direct evidence.

The agent's take:
- Agent's answer: Claude ranked users by how often they appear next to a gap compared with their overall share of logins (only users with at least 5 neighbor rows). ECarluccio12 is the strongest candidate: 11 neighbor rows where about 1.5 would be expected (ratio 7.41), spread across 7 of the 13 gap days, and active throughout the gap period. EWigmore69 (#2) rests on only 5 rows, so CBelvin7 (#3, 12 rows, ratio 4.72) is the sturdier second candidate. Claude stressed the evidence is circumstantial, because the log records logins, not deletions, and recommended checking delete rights and the database's change history.
- Do you agree? Yes. Adjusting for how busy each user is removes the obvious bias toward heavy users, and ECarluccio12 stands out on both the ratio and the spread across gap days. I agree it is not proof: the next step is to confirm whether ECarluccio12 could delete log records at all.

## Part 5 — Holidays

Your baseline/expectation and what the bot found:

**Expectation:** the company is closed on 5/30, 7/4, 9/5 and 11/24/2022, so logins should be far below a normal workday and close to a weekend day. Expected-if-open baseline: the average for the same weekday, May–November, excluding the holidays (Monday 8,094.82; Thursday 8,003.69). Closed reference: the average weekend day (1,347.31). Normal-range cutoff: the lowest non-holiday workday (7,293 on 2022-09-15).

**What the bot found:** Memorial Day (164), Labor Day (169) and Thanksgiving (180) were about 98% below expected and below even a weekend day, consistent with the company being closed. July 4 is the exception: 8,533 logins, 5.41% above a normal Monday and inside the normal range. That total is misleading, though. 8,444 of those attempts were a burst from North Korea against one account, `EJeanneau51`, between 04:11 and 06:31, from 100 IP addresses, and every one failed. Without the burst, July 4 had 89 logins (−98.90% vs. expected), in line with the other holidays. So the company does appear closed on all four days; July 4 instead reveals a likely password-guessing attack.

**What I would investigate:** who owns the North Korean IP addresses and whether the attempts were scripted; why account lockout or rate limiting did not stop 8,444 attempts in about two and a half hours; why `EJeanneau51` was targeted (leaked credentials, phishing, privileged access); whether the attacker ever succeeded later (any `EJeanneau51` success from an unusual location, and whether the password was reset); and why `EJeanneau51` has had no successful login since 2022-10-17.

The agent's take:
- Agent's answer: Claude identified July 4 as the holiday that does not match: 8,533 logins, more than a normal Monday. But the day had only 73 different users (normally about 413), a 99% failure rate and 99% of attempts from outside the U.S.: 8,444 failed attempts from North Korea against `EJeanneau51` between 04:11 and 06:31. Without them, July 4 had 89 logins, like the other holidays. Claude suggested investigating the IP owners, why no lockout stopped the attempts, why this account was targeted, whether the attacker ever got in, and why the account has been inactive since October 17.
- Do you agree? Yes. The raw count made July 4 look like a working day, but the breakdown shows the company was closed and the extra volume was an attack. Removing the burst brings July 4 in line with the other holidays, so the holiday pattern itself is consistent.

## Part 6 — Travel distance

Your threshold and what the bot flagged:

Using successful U.S. logins only, I paired each user's consecutive logins and measured the haversine (great-circle) distance between their coordinates and the time between them. A pair is flagged if it is **at least 100 miles apart and implies more than 500 mph** (faster than a commercial flight). The 100-mile minimum is there because the coordinates come from IP geolocation and can jump tens of miles with no travel. Of 1,035,274 consecutive pairs, 936 were at least 100 miles apart, and **0 were flagged** (0 on the same day); the fastest long-distance pair was 219 mph. So there is no physically impossible travel in the data.

The agent's take:
- Agent's answer: Since nothing was flagged, Claude reviewed the pairs at least 100 miles apart. **`MPiddlesden66` (Illinois ↔ California, about 1,780 miles): investigate.** Each day is spent entirely in one state, the account switches 67 times in 134 days, often on consecutive days, with home internet providers and full-day activity at both ends: likely two people sharing one login, or remote access. **`FTrask86` (about 492 miles within "Kansas"): explainable.** One of its locations is the default geolocation point (38.0, −97.0) used when an IP cannot be placed, and its other coordinates are actually Champaign, Illinois. **`ETupman99` (about 128 miles within Illinois): explainable.** Chicago ↔ Champaign, one location per day, normal working hours: ordinary travel.
- Do you agree? Yes. The 500 mph rule correctly finds no impossible travel, but the near-misses show why a single jump is not the right test for account sharing: `MPiddlesden66` is only suspicious because of how often the switching repeats. The other two are explained by bad location data and normal commuting.

## Part 7 — What we found on our own

I looked at timing, locations, each user's volume compared with their own normal, and how failures lead into successes. The main finding is that **there is no sign of account lockout**. There were 1,039 runs of 5 or more failed logins in a row (excluding `Admin` and the July 4 burst), 707 of them within 10 minutes; 1,038 ended in a successful login, most from the same IP address as the failures. The July 4 attack fits the same pattern: 8,444 failures in about two and a half hours with no lockout. A normal control locks an account after 3–5 bad passwords, so this is a control design gap, and it is what allowed the attack to run at that scale.

Other findings: **`MPiddlesden66`** appears to be one account used from two homes (Champaign, IL and Santa Barbara, CA), switching 67 times in 134 days, which suggests a shared login. **Location data is unreliable in places:** 18,040 successful logins sit at the default geolocation point (38.0, −97.0, labeled Kansas), and "Denver" appears as a state in 143 rows. **IP addresses are shared pools** (up to 274 users on one IP), so an IP cannot tie an action to one person. **No one logs in before 5 a.m.** except the July 4 attack, so a simple off-hours alert would have caught it.

Yes, the missing lockout is worth escalating: it affects every account and has already been exploited. One additional check: obtain the authentication system's lockout settings from IT and test one account to see whether repeated failures ever lock it.
