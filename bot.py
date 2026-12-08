COURSE = "625"
NETID = "fmpuccio"

# Login analysis audit bot.
# Each computation is its own function below. Running `python bot.py`
# regenerates every output from start to finish.

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write image files; no display needed
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
FACTS = ROOT / "FACTS.md"
WEEKDAY_CHART = ROOT / "logins_by_weekday.png"
EMPLOYEE_LOGINS = ROOT / "employee_logins.csv"
FAILURE_RATE_CHART = ROOT / "failure_rate_top15.png"
POST_TERMINATION = ROOT / "post_termination_logins.csv"
MISSING_ENTRIES = ROOT / "missing_log_entries.csv"
GAP_NEIGHBORS = ROOT / "gap_neighbors.csv"
HOLIDAY_SUMMARY = ROOT / "holiday_summary.csv"
HOLIDAY_CHART = ROOT / "holiday_logins.png"
DISTANCE_FLAGS = ROOT / "distance_flags.csv"
DISTANCE_CHART = ROOT / "distance_flags.png"
FAILURE_RUNS = ROOT / "failure_runs.csv"
FAILURE_RUNS_CHART = ROOT / "failure_runs.png"
LOCATION_SWITCHES = ROOT / "location_switches.csv"

DEFAULT_GEO_POINT = (38.0, -97.0)  # geolocation "somewhere in the U.S." fallback
US_STATES = {
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado",
    "Connecticut", "Delaware", "District of Columbia", "Florida", "Georgia",
    "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky",
    "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota",
    "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
    "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota",
    "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island",
    "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont",
    "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming",
}

EARTH_RADIUS_MILES = 3958.8

AS_OF = pd.Timestamp("2022-12-01")  # "today" per POLICY.md
LOG_START, LOG_END = pd.Timestamp("2022-05-01"), pd.Timestamp("2022-11-30")
HOLIDAYS = pd.to_datetime(["2022-05-30", "2022-07-04", "2022-09-05", "2022-11-24"])
BURST_COUNTRY = "North Korea"  # source of the July 4 failed-login burst

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def load_data():
    """Load both files and convert date columns to real dates.

    A blank EndDate (or StartDate) stays null (NaT) -- never 0 or a placeholder.
    """
    log = pd.read_csv(DATA / "login_log.csv.gz", dtype={"UserName": str})
    log["Date"] = pd.to_datetime(log["Date"], format="%Y-%m-%d")

    employees = pd.read_csv(DATA / "employee_data.csv", dtype=str)
    for col in ["StartDate", "EndDate"]:
        employees[col] = pd.to_datetime(employees[col], format="%m/%d/%Y")
    return log, employees


def weekday_counts(log):
    """Total login attempts per day of week, Monday through Sunday."""
    return log["Date"].dt.day_name().value_counts().reindex(WEEKDAYS, fill_value=0)


def weekday_chart(counts):
    """Bar chart of login attempts by day of week, saved next to FACTS.md."""
    text, muted, grid, bar = "#191919", "#666666", "#e5e5e5", "#257de0"
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=200)
    fig.patch.set_facecolor("white")
    ax.bar([d[:3] for d in counts.index], counts.values, width=0.6, color=bar, zorder=2)
    ax.set_title(
        "Login attempts by day of week, May 1 – Nov 30, 2022",
        loc="left", fontsize=12, color=text, pad=12,
    )
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", color=grid, linewidth=0.8, zorder=0)
    ax.tick_params(colors=muted, length=0, labelsize=9)
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(muted)
    fig.tight_layout()
    fig.savefig(WEEKDAY_CHART)
    plt.close(fig)
    return WEEKDAY_CHART.name


def basic_login_facts(log, employees):
    """(a) total attempts, (b) % failed, (c) attempts by weekday with chart,
    (d) average attempts per employee per active day."""
    total = len(log)
    pct_failed = round((log["LoginSuccess"] == "Failure").mean() * 100, 2)

    by_weekday = weekday_counts(log)
    chart_file = weekday_chart(by_weekday)

    # (d) Inner join on UserName: only usernames in the employee file count.
    emp_log = log[log["UserName"].isin(employees["UserName"])]
    attempts_per_active_day = emp_log.groupby(["UserName", "Date"]).size()
    avg_per_active_day = round(
        attempts_per_active_day.sum() / len(attempts_per_active_day), 2
    )

    lines = [
        "## Basic login facts",
        "",
        f"- **(a) Total login attempts:** {total:,}",
        f"- **(b) Percentage of login attempts that failed:** {pct_failed:.2f}%",
        "- **(c) Login attempts by day of week:**",
        "",
        "| Day | Attempts |",
        "|---|---:|",
    ]
    lines += [f"| {day} | {count:,} |" for day, count in by_weekday.items()]
    lines += [
        "",
        f"![Login attempts by day of week, May–Nov 2022]({chart_file})",
        "",
        f"- **(d) Average login attempts per employee per active day:** "
        f"{avg_per_active_day:.2f}",
        "  - *Assumptions:* employees only -- usernames not in "
        "`employee_data.csv` (i.e. `Admin`) are excluded; a day counts as "
        "active if the employee made any attempt that day, including failed "
        "ones; pooled average = total employee attempts "
        f"({attempts_per_active_day.sum():,}) / total employee-active-days "
        f"({len(attempts_per_active_day):,}), rounded to 2 decimals.",
        "",
    ]
    return lines


def employee_login_counts(log, employees):
    """Successful and failed logins for every employee -> employee_logins.csv.

    Employees LEFT JOIN per-user log counts: every employee is kept, including
    those who never appear in the log; non-employee usernames (Admin) drop out.
    """
    # Aggregate first so the join is one row per user, not per attempt.
    counts = (
        log.groupby(["UserName", "LoginSuccess"]).size().unstack()
        .reindex(columns=["Success", "Failure"])
        .rename(columns={"Success": "SuccessfulLogins", "Failure": "FailedLogins"})
        .reset_index()
    )

    table = employees.merge(counts, on="UserName", how="left")
    no_activity = int(table["SuccessfulLogins"].isna().sum())

    # A username absent from the complete log has made zero attempts in the
    # period: a measured 0, not an unknown. (Rates for these people, e.g.
    # 0/0, would stay null.)
    table[["SuccessfulLogins", "FailedLogins"]] = (
        table[["SuccessfulLogins", "FailedLogins"]].fillna(0).astype(int)
    )
    table["EmployeeName"] = table["FirstName"] + " " + table["LastName"]
    table = table.sort_values(
        ["SuccessfulLogins", "UserName"], ascending=[False, True]
    )[["UserName", "EmployeeName", "SuccessfulLogins", "FailedLogins"]]
    table.to_csv(EMPLOYEE_LOGINS, index=False)

    return [
        "## Employee login counts",
        "",
        f"- **Rows in `{EMPLOYEE_LOGINS.name}`:** {len(table):,}",
        "  - *Join:* `employee_data.csv` LEFT JOIN per-user counts from the log, "
        "on `UserName` -- keeps every employee, including those with no log "
        "activity; non-employee usernames (`Admin`) are excluded. Log counts "
        "were aggregated per user before joining.",
        f"  - *Zeros vs. nulls:* {no_activity:,} employees have no rows in the "
        "log, so the join left their counts null. Their counts are set to 0 "
        "because the log covers the whole period and they made no attempts -- "
        "a measured zero. Any rate for them (e.g. failure rate = 0/0) must stay "
        "null, not 0.",
        "  - *Sort:* `SuccessfulLogins` descending, ties broken by `UserName` A–Z.",
        "",
    ]


def failure_rate_chart(top, overall_rate, n_highlight=2):
    """Horizontal bars of the top failure rates; the top `n_highlight`
    usernames are highlighted and labeled with why they stand out."""
    text, muted, grid = "#191919", "#666666", "#e5e5e5"
    accent, rest = "#257de0", "#b8b8b8"

    labels = []
    for i, row in enumerate(top.itertuples()):
        label = row.UserName
        if i < n_highlight:
            if not row.IsEmployee:
                label += " (not an employee)"
            else:
                label += f" ({row.Attempts:,} attempts)"
        labels.append(label)
    colors = [accent if i < n_highlight else rest for i in range(len(top))]

    fig, ax = plt.subplots(figsize=(9, 6), dpi=200)
    fig.patch.set_facecolor("white")
    y = range(len(top))
    ax.barh(y, top["FailureRate"], height=0.65, color=colors, zorder=2)
    ax.set_yticks(list(y), labels)
    # Rank 1 at the top; extra room below the last bar for the line label.
    ax.set_ylim(len(top) + 0.35, -0.6)
    for i, rate in enumerate(top["FailureRate"]):
        ax.text(rate + 1, i, f"{rate:.2f}%", va="center", fontsize=8,
                color=text if i < n_highlight else muted)

    ax.axvline(overall_rate, color=text, linestyle="--", linewidth=1, zorder=3)
    ax.text(overall_rate + 1, len(top) - 0.25,
            f"Overall failure rate {overall_rate:.2f}%",
            fontsize=8, color=text, va="top")

    ax.set_xlim(0, 110)
    ax.set_xticks(range(0, 101, 20))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_title(
        f"Top {len(top)} usernames by login failure rate, May 1 – Nov 30, 2022",
        loc="left", fontsize=12, color=text, pad=12,
    )
    ax.grid(axis="x", color=grid, linewidth=0.8, zorder=0)
    ax.tick_params(colors=muted, length=0, labelsize=9)
    for i, tick in enumerate(ax.get_yticklabels()):
        tick.set_color(text if i < n_highlight else muted)
    for side in ["top", "right", "bottom"]:
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(muted)
    fig.tight_layout()
    fig.savefig(FAILURE_RATE_CHART)
    plt.close(fig)
    return FAILURE_RATE_CHART.name


def failure_rates(log, employees, top_n=15):
    """Failure rate (failed / total attempts) for every username in the log,
    employee or not. Top `top_n` go to FACTS.md with a chart."""
    rates = (
        log.assign(Failed=log["LoginSuccess"] == "Failure")
        .groupby("UserName")
        .agg(Attempts=("Failed", "size"), Failed=("Failed", "sum"))
        .reset_index()
    )
    # Every username here has >= 1 attempt, so no division by zero.
    rates["FailureRate"] = rates["Failed"] / rates["Attempts"] * 100
    # Lookup only -- nobody is dropped for not being an employee.
    rates["IsEmployee"] = rates["UserName"].isin(employees["UserName"])
    rates = rates.sort_values(
        ["FailureRate", "Attempts", "UserName"], ascending=[False, False, True]
    ).reset_index(drop=True)

    overall = (log["LoginSuccess"] == "Failure").mean() * 100
    top = rates.head(top_n)
    chart_file = failure_rate_chart(top, overall)

    lines = [
        f"## Top {top_n} usernames by failure rate",
        "",
        f"Failure rate = failed ÷ total attempts, for all {len(rates):,} "
        "usernames that appear in the log (employees or not). Sorted by rate "
        "descending; ties broken by more attempts, then `UserName`. "
        f"For comparison, the overall failure rate is {overall:.2f}%.",
        "",
        "| Rank | UserName | In employee file? | Attempts | Failed | Failure rate |",
        "|---:|---|---|---:|---:|---:|",
    ]
    lines += [
        f"| {i} | {r.UserName} | {'Yes' if r.IsEmployee else 'No'} | "
        f"{r.Attempts:,} | {r.Failed:,} | {r.FailureRate:.2f}% |"
        for i, r in enumerate(top.itertuples(), start=1)
    ]
    lines += [
        "",
        f"![Top {top_n} usernames by login failure rate]({chart_file})",
        "",
    ]
    return lines


def post_termination_logins(log, employees):
    """Every login where the employee's EndDate is at least one day before
    the login Date.

    Returns (summary_lines, full_table_lines). The full table goes in its own
    section at the very bottom of FACTS.md; a copy is saved as a CSV.
    """
    # Inner join: only usernames that match an employee can have an EndDate.
    joined = log.merge(employees, on="UserName", how="inner")
    # Blank EndDate (still employed) stays null and never matches a comparison.
    has_end = joined["EndDate"].notna()
    after = joined[has_end & (joined["Date"] > joined["EndDate"])].copy()
    same_day = int((has_end & (joined["Date"] == joined["EndDate"])).sum())

    after["EmployeeName"] = after["FirstName"] + " " + after["LastName"]
    after = after.sort_values("LogEntry")
    table = pd.DataFrame({
        "LogEntry": after["LogEntry"],
        "EmployeeName": after["EmployeeName"],
        "EndDate": after["EndDate"].dt.strftime("%Y-%m-%d"),
        "LoginDate": after["Date"].dt.strftime("%Y-%m-%d"),
        "LoginSuccess": after["LoginSuccess"],
    })
    table.to_csv(POST_TERMINATION, index=False)

    n_success = int((table["LoginSuccess"] == "Success").sum())
    n_failure = int((table["LoginSuccess"] == "Failure").sum())

    per_employee = (
        after.groupby(["UserName", "EmployeeName"])
        .agg(
            EndDate=("EndDate", "first"),
            Logins=("LogEntry", "size"),
            Successful=("LoginSuccess", lambda s: int((s == "Success").sum())),
            Failed=("LoginSuccess", lambda s: int((s == "Failure").sum())),
            First=("Date", "min"),
            Last=("Date", "max"),
        )
        .reset_index()
        .sort_values(["Logins", "UserName"], ascending=[False, True])
    )

    anchor = "full-list-logins-after-termination"
    summary = [
        "## Logins after termination",
        "",
        "Logins where the employee's `EndDate` is at least one day before the "
        "login `Date` (login date > EndDate). *Join:* log INNER JOIN "
        "`employee_data.csv` on `UserName`; employees with a blank `EndDate` "
        "(still employed) are never compared.",
        "",
        f"- **Total logins after termination:** {len(table):,}",
        f"  - Successful: {n_success:,} · Failed: {n_failure:,}",
        f"- **Excluded:** {same_day:,} logins made on the termination date "
        "itself (not at least one day after).",
        f"- Full list: [bottom of this file](#{anchor}) and "
        f"`{POST_TERMINATION.name}`.",
        "",
        "| UserName | EmployeeName | EndDate | Logins after | Successful | "
        "Failed | First such login | Last such login |",
        "|---|---|---|---:|---:|---:|---|---|",
    ]
    summary += [
        f"| {r.UserName} | {r.EmployeeName} | {r.EndDate:%Y-%m-%d} | "
        f"{r.Logins:,} | {r.Successful:,} | {r.Failed:,} | "
        f"{r.First:%Y-%m-%d} | {r.Last:%Y-%m-%d} |"
        for r in per_employee.itertuples()
    ]
    summary.append("")

    full = [
        "## Full list: logins after termination",
        "",
        f"All {len(table):,} logins, sorted by `LogEntry` ascending. "
        f"Also saved as `{POST_TERMINATION.name}`.",
        "",
        "| LogEntry | EmployeeName | EndDate | LoginDate | LoginSuccess |",
        "|---:|---|---|---|---|",
    ]
    full += [
        f"| {r.LogEntry} | {r.EmployeeName} | {r.EndDate} | {r.LoginDate} | "
        f"{r.LoginSuccess} |"
        for r in table.itertuples()
    ]
    full.append("")
    return summary, full


def inactive_accounts(log, employees, min_days=30):
    """Not-terminated employees with at least one successful login whose last
    successful login was `min_days` or more days before AS_OF."""
    active = employees[employees["EndDate"].isna()]  # blank EndDate = employed

    last_login = (
        log[log["LoginSuccess"] == "Success"]
        .groupby("UserName")["Date"].max()
        .rename("LastLoginDate")
        .reset_index()
    )
    # Inner join: only active employees with at least one successful login.
    joined = active.merge(last_login, on="UserName", how="inner")
    never_logged_in = len(active) - len(joined)

    joined["TimeToLogin"] = (AS_OF - joined["LastLoginDate"]).dt.days
    inactive = joined[joined["TimeToLogin"] >= min_days].sort_values(
        ["TimeToLogin", "UserName"], ascending=[False, True]
    )

    lines = [
        f"## Inactive accounts ({min_days}+ days, not terminated)",
        "",
        f"Employees with a blank `EndDate` and at least one successful login "
        f"whose last successful login was {min_days} or more days before "
        f"{AS_OF:%B %-d, %Y}. `TimeToLogin` = days from `LastLoginDate` to "
        f"{AS_OF:%Y-%m-%d}. *Join:* not-terminated employees INNER JOIN each "
        "username's last successful login, on `UserName`. Only successful "
        "logins count as logging in; failed attempts are ignored.",
        "",
        f"- **Accounts found:** {len(inactive):,}",
        f"- **Not listed:** {never_logged_in:,} not-terminated employees with "
        "no successful login in the log at all (no last-login date exists).",
        "",
        "| UserName | LastLoginDate | TimeToLogin |",
        "|---|---|---:|",
    ]
    lines += [
        f"| {r.UserName} | {r.LastLoginDate:%Y-%m-%d} | {r.TimeToLogin} |"
        for r in inactive.itertuples()
    ]
    lines.append("")
    return lines


def non_employee_logins(log, employees):
    """Login attempts whose username matches no employee: success vs. failure,
    and failures broken down by country."""
    # Left join + keep unmatched rows (anti-join): inner would drop exactly these.
    joined = log.merge(
        employees[["UserName"]], on="UserName", how="left", indicator=True
    )
    outside = joined[joined["_merge"] == "left_only"]

    n_success = int((outside["LoginSuccess"] == "Success").sum())
    n_failure = int((outside["LoginSuccess"] == "Failure").sum())
    usernames = sorted(outside["UserName"].unique())

    failures = outside[outside["LoginSuccess"] == "Failure"]
    by_country = (
        failures["Country"].fillna("(blank)").replace("", "(blank)")
        .value_counts().rename_axis("Country").reset_index(name="Failed")
        .sort_values(["Failed", "Country"], ascending=[False, True])
    )

    lines = [
        "## Non-employee login attempts",
        "",
        "Attempts whose `UserName` matches no username in `employee_data.csv`. "
        "*Join:* log LEFT JOIN employees on `UserName`, keeping only rows with "
        "no employee match.",
        "",
        f"- **Total attempts:** {len(outside):,}",
        f"  - Successful: {n_success:,} · Failed: {n_failure:,}",
        f"- **Usernames used:** {', '.join(f'`{u}`' for u in usernames) or 'none'}",
        f"- **Countries the failures came from:** {len(by_country):,}",
        "",
        "**Failed attempts by country**",
        "",
        "| Country | Failed attempts | % of these failures |",
        "|---|---:|---:|",
    ]
    lines += [
        f"| {r.Country} | {r.Failed:,} | {r.Failed / n_failure * 100:.2f}% |"
        for r in by_country.itertuples()
    ]
    lines.append("")
    return lines


def missing_log_entries(log):
    """Every LogEntry number missing between the lowest and highest present.

    LogEntry should increase by exactly 1 with no gaps. Saves the full list,
    sorted ascending, to missing_log_entries.csv.
    """
    present = log["LogEntry"]
    low, high = int(present.min()), int(present.max())
    expected = high - low + 1
    duplicates = int(present.duplicated().sum())

    full_range = pd.RangeIndex(low, high + 1)
    missing = full_range.difference(present.unique()).sort_values()
    pd.DataFrame({"LogEntry": missing}).to_csv(MISSING_ENTRIES, index=False)

    return [
        "## Missing LogEntry numbers",
        "",
        "`LogEntry` should increase by exactly 1 for every attempt, with no gaps.",
        "",
        f"- **Total missing LogEntry numbers:** {len(missing):,}",
        f"- **Range checked:** {low:,} to {high:,} (lowest to highest "
        "`LogEntry` in the log). Deletions before the first or after the last "
        "entry cannot be detected from the file.",
        f"- **Rows expected in that range:** {expected:,} · **rows present:** "
        f"{len(present):,} · duplicate `LogEntry` values: {duplicates:,}",
        f"- Full list, sorted ascending: `{MISSING_ENTRIES.name}`",
        "",
    ]


def gap_neighbor_analysis(log, min_neighbor_rows=5, top_n=5):
    """Who appears next to the gaps in LogEntry more than their activity predicts.

    Main method: for each gap (run of consecutive missing LogEntry numbers),
    take the row just before and just after it. Each user's share of these
    neighbor rows is divided by their share of all attempts (ratio 1.0 = as
    expected). Only users with >= `min_neighbor_rows` neighbor rows are
    ranked. Cross-check: when the gaps happen, and the top users' activity
    on those days. Every username is treated the same -- no account is
    excluded or weighted.
    """
    by_entry = log.set_index("LogEntry")
    present = by_entry.index
    low, high = int(present.min()), int(present.max())
    missing = pd.Series(pd.RangeIndex(low, high + 1).difference(present))

    # Gaps = runs of consecutive missing numbers.
    run_id = (missing.diff() != 1).cumsum()
    gaps = missing.groupby(run_id).agg(["min", "max"]).reset_index(drop=True)
    gaps["Before"] = gaps["min"] - 1
    gaps["After"] = gaps["max"] + 1
    gaps["Date"] = by_entry.loc[gaps["Before"], "Date"].to_numpy()
    gaps["AfterDate"] = by_entry.loc[gaps["After"], "Date"].to_numpy()
    spans_two_dates = int((gaps["Date"] != gaps["AfterDate"]).sum())

    # Unique neighbor rows: a row between two gaps is one login, counted once.
    neighbor_ids = pd.Index(pd.concat([gaps["Before"], gaps["After"]]).unique())
    neighbors = by_entry.loc[neighbor_ids]
    n_neighbors = len(neighbors)

    all_share = log["UserName"].value_counts(normalize=True)
    counts = neighbors["UserName"].value_counts()
    table = pd.DataFrame({"UserName": counts.index, "NeighborRows": counts.values})
    table["PctOfAllAttempts"] = table["UserName"].map(all_share) * 100
    table["PctOfNeighborRows"] = table["NeighborRows"] / n_neighbors * 100
    table["ExpectedNeighborRows"] = table["PctOfAllAttempts"] / 100 * n_neighbors
    table["Ratio"] = table["PctOfNeighborRows"] / table["PctOfAllAttempts"]
    table["Ranked"] = table["NeighborRows"] >= min_neighbor_rows

    ranked = table[table["Ranked"]].sort_values(
        ["Ratio", "NeighborRows", "UserName"], ascending=[False, False, True]
    ).reset_index(drop=True)
    ranked["Rank"] = ranked.index + 1
    unranked = table[~table["Ranked"]].sort_values(
        ["NeighborRows", "UserName"], ascending=[False, True]
    )
    csv = pd.concat([ranked, unranked], ignore_index=True)
    csv["Rank"] = csv["Rank"].astype("Int64")  # blank for unranked users
    csv["Ranked"] = csv["Ranked"].map({True: "Yes", False: "No"})
    csv[[
        "Rank", "UserName", "NeighborRows", "ExpectedNeighborRows",
        "PctOfNeighborRows", "PctOfAllAttempts", "Ratio", "Ranked",
    ]].round(4).to_csv(GAP_NEIGHBORS, index=False)

    # Cross-check: when the gaps happen.
    gap_dates = gaps.groupby("Date").size()
    neighbor_days = set(neighbors["Date"])
    first_gap, last_gap = gap_dates.index.min(), gap_dates.index.max()

    lines = [
        "## Who was active around the missing records",
        "",
        "*Method:* a **gap** is a run of consecutive missing `LogEntry` numbers. "
        "Its **neighbor rows** are the log rows just before and just after it "
        "(a row between two gaps is counted once). **Ratio** = a user's share "
        "of neighbor rows ÷ their share of all attempts; 1.00 means they sit "
        "next to gaps exactly as often as their activity predicts. "
        "**Expected neighbor rows** = share of all attempts × total neighbor rows. "
        f"Only users with at least **{min_neighbor_rows} neighbor rows** are "
        "ranked: most users have 1–2 (the typical user would be expected to have "
        "about 1.3), and below 5 a single row moves the ratio by 20–100%, so "
        "small samples would top the list by chance. All usernames are treated "
        "the same. This is circumstantial evidence: the log records logins, "
        "not deletions.",
        "",
        f"- **Gaps:** {len(gaps):,} (from {len(missing):,} missing numbers)",
        f"- **Unique neighbor rows:** {n_neighbors:,}, from "
        f"{len(table):,} users",
        f"- **Users ranked (≥ {min_neighbor_rows} neighbor rows):** {len(ranked):,}; "
        f"the rest are in `{GAP_NEIGHBORS.name}` marked unranked.",
        f"- **Gap date range:** {first_gap:%Y-%m-%d} to {last_gap:%Y-%m-%d}, "
        f"on {len(gap_dates):,} distinct dates (a gap is dated by the row "
        f"just before it; gaps spanning two dates: {spans_two_dates:,}).",
        "",
        "**Gaps per date**",
        "",
        "| Date | Weekday | Gaps |",
        "|---|---|---:|",
    ]
    lines += [
        f"| {d:%Y-%m-%d} | {d:%A} | {n:,} |" for d, n in gap_dates.items()
    ]
    lines += [
        "",
        f"**Ranking: users with ≥ {min_neighbor_rows} neighbor rows, by ratio**",
        "",
        "| Rank | UserName | Neighbor rows | Expected neighbor rows | "
        "% of neighbor rows | % of all attempts | Ratio |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    lines += [
        f"| {r.Rank} | {r.UserName} | {r.NeighborRows:,} | "
        f"{r.ExpectedNeighborRows:.2f} | {r.PctOfNeighborRows:.2f}% | "
        f"{r.PctOfAllAttempts:.2f}% | {r.Ratio:.2f} |"
        for r in ranked.itertuples()
    ]

    # Cross-check the top users against the gap days.
    lines += [
        "",
        f"**Cross-check: top {top_n} by ratio vs. the {len(neighbor_days)} days "
        "with gap neighbors**",
        "",
        "| Rank | UserName | Gap days with any login | Gap days as a neighbor | "
        "First login | Last login | Active across whole gap period? |",
        "|---:|---|---:|---:|---|---|---|",
    ]
    for r in ranked.head(top_n).itertuples():
        user_log = log[log["UserName"] == r.UserName]
        active_days = set(user_log["Date"])
        as_neighbor = set(neighbors.loc[neighbors["UserName"] == r.UserName, "Date"])
        first, last = user_log["Date"].min(), user_log["Date"].max()
        whole = "Yes" if first <= first_gap and last >= last_gap else "No"
        lines.append(
            f"| {r.Rank} | {r.UserName} | "
            f"{len(active_days & neighbor_days)} of {len(neighbor_days)} | "
            f"{len(as_neighbor)} of {len(neighbor_days)} | "
            f"{first:%Y-%m-%d} | {last:%Y-%m-%d} | {whole} |"
        )
    lines.append("")
    return lines


def daily_login_counts(log):
    """Login attempts on every calendar day of the log period (a day with no
    logins is a real 0)."""
    days = pd.date_range(LOG_START, LOG_END, freq="D")
    return log["Date"].value_counts().reindex(days, fill_value=0).sort_index()


def holiday_chart(summary, baseline_c):
    """Actual vs. baseline A for each holiday, with baseline C as a line."""
    text, muted, grid = "#191919", "#666666", "#e5e5e5"
    actual_color, expected_color = "#257de0", "#b8b8b8"

    fig, ax = plt.subplots(figsize=(9, 5), dpi=200)
    fig.patch.set_facecolor("white")
    x = range(len(summary))
    width = 0.36
    labels = [f"{d:%b %-d}\n{w}" for d, w in zip(summary["Date"], summary["Weekday"])]

    actual = ax.bar([i - width / 2 for i in x], summary["ActualLogins"], width,
                    color=actual_color, label="Actual logins", zorder=2)
    expected = ax.bar([i + width / 2 for i in x], summary["ExpectedA"], width,
                      color=expected_color,
                      label="Expected: same-weekday average (baseline A)", zorder=2)
    for bars in (actual, expected):
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 120,
                    f"{bar.get_height():,.0f}", ha="center", va="bottom",
                    fontsize=8, color=text)

    ax.axhline(baseline_c, color=text, linestyle="--", linewidth=1, zorder=3,
               label=f"Average weekend day, closed reference (baseline C): "
                     f"{baseline_c:,.0f}")

    ax.set_xticks(list(x), labels)
    ax.set_ylim(0, max(summary["ActualLogins"].max(), summary["ExpectedA"].max()) * 1.15)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title("Logins on 2022 company holidays: actual vs. expected",
                 loc="left", fontsize=12, color=text, pad=12)
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.14), ncol=1,
              frameon=False, fontsize=8, labelcolor=text)
    ax.grid(axis="y", color=grid, linewidth=0.8, zorder=0)
    ax.tick_params(colors=muted, length=0, labelsize=9)
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(muted)
    fig.tight_layout()
    fig.savefig(HOLIDAY_CHART)
    plt.close(fig)
    return HOLIDAY_CHART.name


def holiday_analysis(log):
    """Were there fewer logins than expected on the four company holidays?

    Baseline A (expected): average logins on the same weekday, May-Nov,
    excluding the holidays. Baseline C (closed reference): average weekend day.
    Normal-range cutoff: the lowest non-holiday workday.
    """
    daily = daily_login_counts(log)
    regular = daily.drop(HOLIDAYS)
    weekday_avg = regular.groupby(regular.index.dayofweek).mean()  # baseline A
    weekend = daily[daily.index.dayofweek >= 5]
    baseline_c = weekend.mean()

    workdays = regular[regular.index.dayofweek < 5]
    cutoff, cutoff_day = int(workdays.min()), workdays.idxmin()
    high, high_day = int(workdays.max()), workdays.idxmax()

    summary = pd.DataFrame({"Date": HOLIDAYS})
    summary["Weekday"] = summary["Date"].dt.day_name()
    summary["ActualLogins"] = [int(daily[d]) for d in HOLIDAYS]
    summary["ExpectedA"] = [weekday_avg[d.dayofweek] for d in HOLIDAYS]
    summary["DifferenceVsA"] = summary["ActualLogins"] - summary["ExpectedA"]
    summary["PctDifferenceVsA"] = summary["DifferenceVsA"] / summary["ExpectedA"] * 100
    summary["BaselineC"] = baseline_c
    summary["WithinNormalRange"] = (summary["ActualLogins"] >= cutoff).map(
        {True: "Yes", False: "No"}
    )

    # Same comparison with attempts from BURST_COUNTRY removed (a measured
    # count for every holiday: 0 where there were none).
    burst_rows = log[log["Country"] == BURST_COUNTRY]
    burst_daily = burst_rows["Date"].value_counts()
    summary["BurstCountryAttempts"] = [int(burst_daily.get(d, 0)) for d in HOLIDAYS]
    summary["ActualExclBurstCountry"] = (
        summary["ActualLogins"] - summary["BurstCountryAttempts"]
    )
    summary["PctDifferenceVsAExclBurstCountry"] = (
        (summary["ActualExclBurstCountry"] - summary["ExpectedA"])
        / summary["ExpectedA"] * 100
    )
    summary["WithinNormalRangeExclBurstCountry"] = (
        summary["ActualExclBurstCountry"] >= cutoff
    ).map({True: "Yes", False: "No"})

    chart_file = holiday_chart(summary, baseline_c)
    csv = summary.copy()
    csv["Date"] = csv["Date"].dt.strftime("%Y-%m-%d")
    csv.round(2).to_csv(HOLIDAY_SUMMARY, index=False)

    n_same = regular.index.dayofweek.value_counts()
    lines = [
        "## Holidays",
        "",
        "**Expectation:** the company is closed on 5/30, 7/4, 9/5 and 11/24/2022, "
        "so logins on these days should be far below a normal workday "
        "(baseline A) and close to a weekend day (baseline C).",
        "",
        "- **Baseline A — expected if open:** average daily logins on the same "
        "weekday, May 1 – Nov 30, 2022, excluding the holidays themselves "
        f"(Monday: {weekday_avg[0]:,.2f} over {n_same[0]} Mondays; "
        f"Thursday: {weekday_avg[3]:,.2f} over {n_same[3]} Thursdays).",
        f"- **Baseline C — what closed looks like:** average weekend day, "
        f"{baseline_c:,.2f} logins ({len(weekend)} Saturdays and Sundays).",
        f"- **Normal-range cutoff:** {cutoff:,} logins — the lowest of the "
        f"{len(workdays)} non-holiday workdays (Mon–Fri), on "
        f"{cutoff_day:%Y-%m-%d}. A holiday at or above this is within the "
        f"normal range of an open workday. (Highest non-holiday workday: "
        f"{high:,} on {high_day:%Y-%m-%d}.)",
        "",
        "| Date | Weekday | Actual logins | Expected (A) | Difference vs. A | "
        "% vs. A | Weekend avg (C) | Within normal range? |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    lines += [
        f"| {r.Date:%Y-%m-%d} | {r.Weekday} | {r.ActualLogins:,} | "
        f"{r.ExpectedA:,.2f} | {r.DifferenceVsA:+,.2f} | "
        f"{r.PctDifferenceVsA:+.2f}% | {r.BaselineC:,.2f} | {r.WithinNormalRange} |"
        for r in summary.itertuples()
    ]
    lines += [
        "",
        f"![Logins on 2022 company holidays: actual vs. expected]({chart_file})",
        "",
        f"**Excluding attempts from {BURST_COUNTRY}**",
        "",
        "| Date | Attempts from " + BURST_COUNTRY + " | Actual excl. these | "
        "% vs. A | Within normal range? |",
        "|---|---:|---:|---:|---|",
    ]
    lines += [
        f"| {r.Date:%Y-%m-%d} | {r.BurstCountryAttempts:,} | "
        f"{r.ActualExclBurstCountry:,} | {r.PctDifferenceVsAExclBurstCountry:+.2f}% | "
        f"{r.WithinNormalRangeExclBurstCountry} |"
        for r in summary.itertuples()
    ]
    for r in summary[summary["BurstCountryAttempts"] > 0].itertuples():
        burst = burst_rows[burst_rows["Date"] == r.Date]
        rest = log[(log["Date"] == r.Date) & (log["Country"] != BURST_COUNTRY)]
        users = ", ".join(f"`{u}`" for u in sorted(burst["UserName"].unique()))
        n_fail = int((burst["LoginSuccess"] == "Failure").sum())
        lines += [
            "",
            f"- **{r.Date:%Y-%m-%d} burst:** {len(burst):,} attempts from "
            f"{BURST_COUNTRY} against {users}, {n_fail:,} failed, between "
            f"{burst['LoginTime'].min()} and {burst['LoginTime'].max()}, from "
            f"{burst['IPAddress'].nunique():,} IP addresses. Without them the day "
            f"had {len(rest):,} logins from {rest['UserName'].nunique():,} users "
            f"(baseline C, average weekend day: {baseline_c:,.2f}).",
        ]
    lines += [
        "",
        f"Also saved as `{HOLIDAY_SUMMARY.name}`.",
        "",
    ]
    return lines


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in miles between coordinate pairs (vectorized)."""
    lat1, lon1, lat2, lon2 = (np.radians(v) for v in (lat1, lon1, lat2, lon2))
    a = (np.sin((lat2 - lat1) / 2) ** 2
         + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(a))


def travel_chart(far, flagged, closest, min_miles, max_mph):
    """Scatter of hours since previous login (log x) vs. miles for every pair
    at least `min_miles` apart, with the flag rule drawn as a shaded zone.
    Flagged pairs in orange, the closest-to-limit pairs in blue, rest gray."""
    text, muted, grid = "#191919", "#666666", "#e5e5e5"
    ordinary_color, closest_color, flag_color = "#b8b8b8", "#257de0", "#f47230"

    x_min, x_max = 0.1, 200
    y_max = max(2000, far["Miles"].max() * 1.1) if len(far) else 2000

    fig, ax = plt.subplots(figsize=(9, 5.5), dpi=200)
    fig.patch.set_facecolor("white")
    ax.set_xscale("log")

    # Flag rule: above the max_mph line (and at least min_miles) is flagged.
    xs = np.logspace(np.log10(x_min), np.log10(x_max), 400)
    line = max_mph * xs
    ax.fill_between(xs, np.maximum(line, min_miles), y_max,
                    where=line < y_max, color=flag_color, alpha=0.08,
                    linewidth=0, zorder=0)
    ax.plot(xs, line, color=flag_color, linestyle="--", linewidth=1.2, zorder=1,
            label=f"{max_mph} mph (faster than a commercial flight)")
    ax.axhline(min_miles, color=muted, linestyle=":", linewidth=1, zorder=1,
               label=f"{min_miles}-mile minimum")
    ax.text(0.13, y_max * 0.93, f"Flagged zone: over {max_mph} mph",
            fontsize=9, color=text, va="top")

    ordinary = far.drop(index=closest.index.union(flagged.index))
    ax.scatter(ordinary["Hours"], ordinary["Miles"], s=12, color=ordinary_color,
               alpha=0.6, linewidths=0, zorder=2,
               label=f"Other pairs ≥{min_miles} miles ({len(ordinary):,})")
    near = closest.drop(index=closest.index.intersection(flagged.index))
    ax.scatter(near["Hours"], near["Miles"], s=30, color=closest_color,
               linewidths=0, zorder=3,
               label=f"{len(near)} fastest pairs (closest to the limit)")
    ax.scatter(flagged["Hours"], flagged["Miles"], s=60, color=flag_color,
               edgecolors=text, linewidths=0.8, zorder=4,
               label=f"Flagged pairs ({len(flagged):,})")

    if len(closest):
        top = closest.iloc[0]
        users = closest["UserName"].unique()
        who = users[0] if len(users) == 1 else f"{len(users)} usernames"
        ax.annotate(
            f"{who} ({top['PrevState']} ↔ {top['State']}), "
            f"fastest {top['MPH']:,.0f} mph",
            xy=(top["Hours"], top["Miles"]), xytext=(150, y_max * 0.72),
            ha="right", fontsize=8, color=text,
            arrowprops=dict(arrowstyle="-", color=muted, linewidth=0.8),
        )

    ax.set_xlim(x_min, x_max)
    ax.set_ylim(0, y_max)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_xlabel("Hours since previous login (log scale)", color=muted, fontsize=9)
    ax.set_ylabel("Distance from previous login (miles)", color=muted, fontsize=9)
    ax.set_title(
        f"Consecutive U.S. logins ≥{min_miles} miles apart: "
        f"{len(flagged):,} exceed {max_mph} mph",
        loc="left", fontsize=12, color=text, pad=12,
    )
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.13), ncol=2,
              frameon=False, fontsize=8, labelcolor=text)
    ax.grid(color=grid, linewidth=0.8, zorder=0)
    ax.tick_params(colors=muted, length=0, labelsize=9)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(muted)
    fig.tight_layout()
    fig.savefig(DISTANCE_CHART)
    plt.close(fig)
    return DISTANCE_CHART.name


def travel_check(log, min_miles=100, max_mph=500, closest_n=10):
    """Flag consecutive successful U.S. logins by the same username that are at
    least `min_miles` apart and imply a speed over `max_mph` (faster than a
    commercial flight). Flagged pairs -> distance_flags.csv."""
    us = log[(log["Country"] == "United States") & (log["LoginSuccess"] == "Success")].copy()
    us["Timestamp"] = us["Date"] + pd.to_timedelta(us["LoginTime"])
    us = us.sort_values(["UserName", "Timestamp", "LogEntry"])

    prev = us.groupby("UserName")[
        ["LogEntry", "Timestamp", "State", "Latitude", "Longitude"]
    ].shift()
    pairs = us.join(prev.add_prefix("Prev")).dropna(subset=["PrevTimestamp"]).copy()
    pairs["PrevLogEntry"] = pairs["PrevLogEntry"].astype(int)
    pairs["Miles"] = haversine_miles(
        pairs["PrevLatitude"], pairs["PrevLongitude"],
        pairs["Latitude"], pairs["Longitude"],
    )
    pairs["Hours"] = (
        pairs["Timestamp"] - pairs["PrevTimestamp"]
    ).dt.total_seconds() / 3600
    # Zero elapsed time: infinite speed if the places differ; such a pair is
    # flagged only if it is also at least min_miles apart. 0 miles in 0 hours
    # is never flagged.
    with np.errstate(divide="ignore", invalid="ignore"):
        pairs["MPH"] = np.where(pairs["Hours"] > 0,
                                pairs["Miles"] / pairs["Hours"], np.inf)

    far = pairs[pairs["Miles"] >= min_miles]
    flagged = far[far["MPH"] > max_mph].sort_values(["UserName", "Timestamp"])

    same_day = int(
        (flagged["PrevTimestamp"].dt.normalize() == flagged["Timestamp"].dt.normalize()).sum()
    )
    out = pd.DataFrame({
        "UserName": flagged["UserName"],
        "PrevLogEntry": flagged["PrevLogEntry"],
        "LogEntry": flagged["LogEntry"],
        "PrevDate": flagged["PrevTimestamp"].dt.strftime("%Y-%m-%d"),
        "PrevTime": flagged["PrevTimestamp"].dt.strftime("%H:%M:%S"),
        "Date": flagged["Timestamp"].dt.strftime("%Y-%m-%d"),
        "Time": flagged["Timestamp"].dt.strftime("%H:%M:%S"),
        "PrevState": flagged["PrevState"],
        "PrevLatitude": flagged["PrevLatitude"],
        "PrevLongitude": flagged["PrevLongitude"],
        "State": flagged["State"],
        "Latitude": flagged["Latitude"],
        "Longitude": flagged["Longitude"],
        "Miles": flagged["Miles"].round(2),
        "ElapsedHours": flagged["Hours"].round(2),
        "MPH": flagged["MPH"].round(2),
    })
    out.to_csv(DISTANCE_FLAGS, index=False)

    closest = far.sort_values(
        ["MPH", "UserName", "LogEntry"], ascending=[False, True, True]
    ).head(closest_n)

    lines = [
        "## Travel distance between consecutive logins",
        "",
        f"*Rule:* successful U.S. logins only. For each username, each login is "
        "paired with its next one (consecutive among these logins). Distance is "
        "the haversine (great-circle) distance between the two coordinates, in "
        f"miles (Earth radius {EARTH_RADIUS_MILES:,} mi); time is the gap between "
        "the two `Date` + `LoginTime` timestamps. A pair is **flagged** if it is "
        f"at least **{min_miles} miles** apart (coordinates come from IP "
        "geolocation and jitter by tens of miles) **and** implies more than "
        f"**{max_mph} mph** (faster than a commercial flight).",
        "",
        f"- **Successful U.S. logins:** {len(us):,}",
        f"- **Consecutive pairs:** {len(pairs):,}",
        f"- **Pairs at least {min_miles} miles apart:** {len(far):,} "
        f"(from {far['UserName'].nunique():,} usernames)",
        f"- **Pairs flagged:** {len(flagged):,} "
        f"(from {flagged['UserName'].nunique():,} usernames). "
        f"Full list: `{DISTANCE_FLAGS.name}`.",
        f"  - **Flagged pairs on the same day** (both logins share a `Date`): "
        f"{same_day:,}",
        "",
        f"**Closest to the limit: the {len(closest)} fastest pairs at least "
        f"{min_miles} miles apart**",
        "",
        "| UserName | From | To | Previous login | Login | Miles | Hours | MPH |",
        "|---|---|---|---|---|---:|---:|---:|",
    ]
    lines += [
        f"| {r.UserName} | {r.PrevState} | {r.State} | "
        f"{r.PrevTimestamp:%Y-%m-%d %H:%M:%S} | {r.Timestamp:%Y-%m-%d %H:%M:%S} | "
        f"{r.Miles:,.2f} | {r.Hours:,.2f} | {r.MPH:,.2f} |"
        for r in closest.itertuples()
    ]
    chart_file = travel_chart(far, flagged, closest, min_miles, max_mph)
    lines += [
        "",
        f"![Hours since previous login vs. distance, pairs ≥{min_miles} miles "
        f"apart]({chart_file})",
        "",
    ]
    return lines


def with_timestamp(log):
    """Copy of the log with a combined Date + LoginTime timestamp column."""
    out = log.copy()
    out["Timestamp"] = out["Date"] + pd.to_timedelta(out["LoginTime"])
    return out


def failure_runs_chart(fail_runs, min_run, max_plot=20):
    """Bar chart (log y) of how often each length of consecutive-failure run
    occurs; runs of `min_run`+ highlighted, the lockout threshold marked.
    Runs longer than `max_plot` are named in a note instead of drawn."""
    text, muted, grid = "#191919", "#666666", "#e5e5e5"
    accent, rest = "#257de0", "#b8b8b8"

    shown = fail_runs[fail_runs["Attempts"] <= max_plot]
    outliers = fail_runs[fail_runs["Attempts"] > max_plot].sort_values(
        "Attempts", ascending=False
    )
    long_shown = shown[shown["Attempts"] >= min_run]
    n_long, n_long_success = len(long_shown), int(long_shown["EndedInSuccess"].sum())
    top_len = int(shown["Attempts"].max())
    counts = shown["Attempts"].value_counts().reindex(range(1, top_len + 1), fill_value=0)

    fig, ax = plt.subplots(figsize=(9, 5), dpi=200)
    fig.patch.set_facecolor("white")
    colors = [accent if k >= min_run else rest for k in counts.index]
    bars = ax.bar(counts.index, counts.values, width=0.7, color=colors, zorder=2)
    ax.set_yscale("log")
    for bar, n in zip(bars, counts.values):
        if n:
            ax.text(bar.get_x() + bar.get_width() / 2, n * 1.15, f"{n:,}",
                    ha="center", va="bottom", fontsize=7, color=text)

    ax.axvline(min_run - 0.5, color=text, linestyle="--", linewidth=1, zorder=3)
    ax.text(min_run - 0.35, counts.max() * 2.2,
            f"Typical lockout threshold: {min_run} failed attempts",
            fontsize=8, color=text, va="top")
    ax.text(min_run + 2.5, counts.max() / 25,
            f"{n_long:,} runs reached {min_run} or more failures;\n"
            f"{n_long_success:,} were followed by a successful login",
            fontsize=9, color=text, va="top")

    if len(outliers):
        note = "Not drawn (off the scale): " + "; ".join(
            f"{r.UserName} {r.Attempts:,} in a row" for r in outliers.itertuples()
        )
        fig.text(0.01, 0.01, note, fontsize=8, color=muted, ha="left", va="bottom")

    ax.set_xticks(list(counts.index))
    ax.set_ylim(0.7, counts.max() * 4)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.yaxis.set_minor_locator(plt.NullLocator())
    ax.set_xlabel("Failed attempts in a row (same username, no success in between)",
                  color=muted, fontsize=9)
    ax.set_ylabel("Number of runs (log scale)", color=muted, fontsize=9)
    ax.set_title(
        f"Failed logins in a row: {n_long:,} runs reached {min_run}+ with no lockout",
        loc="left", fontsize=12, color=text, pad=12,
    )
    ax.grid(axis="y", color=grid, linewidth=0.8, zorder=0)
    ax.tick_params(colors=muted, length=0, labelsize=9)
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(muted)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FAILURE_RUNS_CHART)
    plt.close(fig)
    return FAILURE_RUNS_CHART.name


def failure_runs(log, min_run=5, fast_minutes=10, top_n=10):
    """Runs of `min_run`+ consecutive failed attempts by the same username.

    Evidence on account lockout: if failures keep coming and are followed by
    a success, the account was not locked. Every username is included.
    """
    df = with_timestamp(log).sort_values(["UserName", "Timestamp", "LogEntry"])
    df["Failed"] = df["LoginSuccess"] == "Failure"
    new_run = (df["Failed"] != df.groupby("UserName")["Failed"].shift()) | (
        df["UserName"] != df["UserName"].shift()
    )
    df["Run"] = new_run.cumsum()

    runs = (
        df.groupby("Run")
        .agg(UserName=("UserName", "first"), Failed=("Failed", "first"),
             Attempts=("Failed", "size"), FirstLogEntry=("LogEntry", "first"),
             LastLogEntry=("LogEntry", "last"), Start=("Timestamp", "first"),
             End=("Timestamp", "last"), FirstIP=("IPAddress", "first"),
             LastIP=("IPAddress", "last"), IPs=("IPAddress", "nunique"),
             FirstCountry=("Country", "first"))
        .reset_index()
    )
    # Runs alternate failure/success per user, so the next run of the same
    # user (if any) is a success run starting with the next successful login.
    nxt = runs.shift(-1)
    runs["EndedInSuccess"] = (nxt["UserName"] == runs["UserName"]) & (nxt["Failed"] == False)  # noqa: E712
    runs["NextSuccessTime"] = nxt["Start"].where(runs["EndedInSuccess"])
    runs["NextSuccessIP"] = nxt["FirstIP"].where(runs["EndedInSuccess"])

    long = runs[runs["Failed"] & (runs["Attempts"] >= min_run)].copy()
    long["Minutes"] = (long["End"] - long["Start"]).dt.total_seconds() / 60
    long["SuccessSameIP"] = long["EndedInSuccess"] & (long["NextSuccessIP"] == long["LastIP"])
    long = long.sort_values(["Attempts", "UserName", "Start"], ascending=[False, True, True])

    out = pd.DataFrame({
        "UserName": long["UserName"],
        "FailedAttempts": long["Attempts"],
        "FirstLogEntry": long["FirstLogEntry"],
        "LastLogEntry": long["LastLogEntry"],
        "Start": long["Start"].dt.strftime("%Y-%m-%d %H:%M:%S"),
        "End": long["End"].dt.strftime("%Y-%m-%d %H:%M:%S"),
        "Minutes": long["Minutes"].round(2),
        "IPsUsed": long["IPs"],
        "EndedInSuccess": long["EndedInSuccess"].map({True: "Yes", False: "No"}),
        "NextSuccessTime": long["NextSuccessTime"].dt.strftime("%Y-%m-%d %H:%M:%S"),
        "SuccessFromSameIP": long["SuccessSameIP"].map({True: "Yes", False: "No"}),
    })
    out.to_csv(FAILURE_RUNS, index=False)

    def summary(part):
        return (len(part), int((part["Minutes"] <= fast_minutes).sum()),
                int(part["EndedInSuccess"].sum()), int(part["SuccessSameIP"].sum()))

    burst = (long["UserName"] == "Admin") | (long["FirstCountry"] == BURST_COUNTRY)
    n_all, fast_all, succ_all, same_all = summary(long)
    n_ex, fast_ex, succ_ex, same_ex = summary(long[~burst])

    lines = [
        "## Repeated failed logins (account lockout)",
        "",
        f"A **run** is {min_run} or more failed attempts in a row by the same "
        "username (ordered by time), with no success in between. If runs keep "
        "going and end in a success, the account was not locked. All usernames "
        "are included; the second column leaves out `Admin` and runs that "
        f"start with an attempt from {BURST_COUNTRY} (the July 4 burst).",
        "",
        "| | All runs | Excluding Admin and the burst |",
        "|---|---:|---:|",
        f"| Runs of {min_run}+ failures | {n_all:,} | {n_ex:,} |",
        f"| … lasting {fast_minutes} minutes or less | {fast_all:,} | {fast_ex:,} |",
        f"| … followed by a successful login | {succ_all:,} | {succ_ex:,} |",
        f"| … success from the same IP as the last failure | {same_all:,} | {same_ex:,} |",
        "",
        "**All failure runs by length** (every streak of 1 or more failures)",
        "",
        "| Failed in a row | Runs | Followed by a successful login |",
        "|---|---:|---:|",
    ]
    fail_runs = runs[runs["Failed"]]
    buckets = [(1, 1), (2, 2), (3, 3), (4, 4), (min_run, 9), (10, None)]
    for lo, hi in buckets:
        part = fail_runs[(fail_runs["Attempts"] >= lo)
                         & ((fail_runs["Attempts"] <= hi) if hi else True)]
        label = str(lo) if lo == hi else (f"{lo}–{hi}" if hi else f"{lo}+")
        lines.append(f"| {label} | {len(part):,} | {int(part['EndedInSuccess'].sum()):,} |")
    lines.append(f"| **Total** | {len(fail_runs):,} | "
                 f"{int(fail_runs['EndedInSuccess'].sum()):,} |")

    chart_file = failure_runs_chart(fail_runs, min_run)
    lines += [
        "",
        f"![Failed logins in a row, by run length]({chart_file})",
        "",
        f"**Longest runs** (full list: `{FAILURE_RUNS.name}`)",
        "",
        "| UserName | Failed in a row | Start | End | Minutes | IPs | Ended in success? |",
        "|---|---:|---|---|---:|---:|---|",
    ]
    lines += [
        f"| {r.UserName} | {r.FailedAttempts:,} | {r.Start} | {r.End} | "
        f"{r.Minutes:,.2f} | {r.IPsUsed} | {r.EndedInSuccess} |"
        for r in out.head(top_n).itertuples()
    ]
    lines.append("")
    return lines


def location_switching(log, min_miles=500, min_switches=10):
    """Users whose daily location jumps `min_miles`+ between consecutive active
    days at least `min_switches` times: one account used from two distant
    'home' locations. Successful U.S. logins, default geolocation point removed."""
    lat0, lon0 = DEFAULT_GEO_POINT
    us = log[
        (log["Country"] == "United States") & (log["LoginSuccess"] == "Success")
        & ~((log["Latitude"] == lat0) & (log["Longitude"] == lon0))
    ]
    daily = (
        us.groupby(["UserName", "Date"])
        .agg(Latitude=("Latitude", "median"), Longitude=("Longitude", "median"),
             State=("State", lambda s: s.mode().iloc[0]), Logins=("LogEntry", "size"))
        .reset_index()
        .sort_values(["UserName", "Date"])
    )
    prev = daily.groupby("UserName")[["Date", "Latitude", "Longitude", "State"]].shift()
    daily = daily.join(prev.add_prefix("Prev")).dropna(subset=["PrevDate"])
    daily["Miles"] = haversine_miles(daily["PrevLatitude"], daily["PrevLongitude"],
                                     daily["Latitude"], daily["Longitude"])
    switches = daily[daily["Miles"] >= min_miles]
    per_user = switches.groupby("UserName").size()
    flagged_users = per_user[per_user >= min_switches].sort_values(ascending=False)
    flagged = switches[switches["UserName"].isin(flagged_users.index)]

    pd.DataFrame({
        "UserName": flagged["UserName"],
        "PrevDate": flagged["PrevDate"].dt.strftime("%Y-%m-%d"),
        "PrevState": flagged["PrevState"],
        "Date": flagged["Date"].dt.strftime("%Y-%m-%d"),
        "State": flagged["State"],
        "Miles": flagged["Miles"].round(2),
    }).to_csv(LOCATION_SWITCHES, index=False)

    active_days = us.groupby("UserName")["Date"].nunique()
    lines = [
        "## One account, two distant locations",
        "",
        "Successful U.S. logins, excluding the default geolocation point "
        f"{DEFAULT_GEO_POINT}. Each user's location for a day is the median of "
        "that day's coordinates. A **switch** is two consecutive active days "
        f"at least **{min_miles} miles** apart; users with **{min_switches} or "
        "more switches** are listed. Each switch may be physically possible "
        "(see the travel check), but repeated switching suggests a shared "
        "account or remote access.",
        "",
        f"- **Users with any {min_miles}+ mile day-to-day switch:** {len(per_user):,}",
        f"- **Users flagged ({min_switches}+ switches):** {len(flagged_users):,}. "
        f"All switches: `{LOCATION_SWITCHES.name}`.",
        "",
        "| UserName | Switches | Active days | States |",
        "|---|---:|---:|---|",
    ]
    for user, n in flagged_users.items():
        states = ", ".join(sorted(us.loc[us["UserName"] == user, "State"].unique()))
        lines.append(f"| {user} | {n:,} | {active_days[user]:,} | {states} |")
    lines.append("")
    return lines


def location_data_quality(log):
    """Logins placed at the default geolocation point, and State values that
    are not U.S. states."""
    lat0, lon0 = DEFAULT_GEO_POINT
    us = log[log["Country"] == "United States"]
    default = us[(us["Latitude"] == lat0) & (us["Longitude"] == lon0)]
    labels = default["State"].value_counts()
    odd = us[~us["State"].isin(US_STATES)]

    lines = [
        "## Location data quality",
        "",
        f"- **Logins at the default geolocation point {DEFAULT_GEO_POINT}** "
        "(used when an IP cannot be placed): "
        f"{len(default):,} attempts ({int((default['LoginSuccess'] == 'Success').sum()):,} "
        f"successful) from {default['UserName'].nunique():,} users and "
        f"{default['IPAddress'].nunique():,} IP addresses. Labeled state: "
        + ", ".join(f"{s} ({n:,})" for s, n in labels.items()) + ".",
        "- The `State` label does not always match the coordinates (e.g. "
        "`FTrask86`'s Champaign, Illinois coordinates are labeled Kansas); this "
        "is not tested systematically here.",
        f"- **U.S. rows whose `State` is not a U.S. state:** {len(odd):,}",
    ]
    if len(odd):
        lines += ["", "| State value | Rows | Users | Failed |", "|---|---:|---:|---:|"]
        for state, grp in odd.groupby("State"):
            lines.append(
                f"| {state} | {len(grp):,} | "
                + ", ".join(f"`{u}`" for u in sorted(grp["UserName"].unique()))
                + f" | {int((grp['LoginSuccess'] == 'Failure').sum()):,} |"
            )
    lines.append("")
    return lines


def ip_sharing(log, top_n=5):
    """How IP addresses are shared across usernames."""
    users_per_ip = log.groupby("IPAddress")["UserName"].nunique()
    ips_per_user = log.groupby("UserName")["IPAddress"].nunique()
    top = users_per_ip.sort_values(ascending=False).head(top_n)
    dist = ips_per_user.value_counts().sort_index()
    lines = [
        "## IP address sharing",
        "",
        f"- **IP addresses in the log:** {len(users_per_ip):,}; used by more "
        f"than one username: {int((users_per_ip > 1).sum()):,}",
        f"- **Most usernames on one IP:** {int(users_per_ip.max()):,}",
        "- **IP addresses per username:** "
        + ", ".join(f"{k} IPs: {v:,} user{'s' if v != 1 else ''}"
                    for k, v in dist.items()),
        "- IPs come from shared pools, so an IP address alone cannot tie an "
        "action to one person.",
        "",
        "| IPAddress | Usernames |",
        "|---|---:|",
    ]
    lines += [f"| {ip} | {n:,} |" for ip, n in top.items()]
    lines.append("")
    return lines


def off_hours_logins(log, before="05:00:00"):
    """All attempts before `before` (local log time)."""
    early = log[log["LoginTime"] < before]
    lines = [
        f"## Off-hours attempts (before {before[:5]})",
        "",
        f"- **Attempts before {before[:5]}:** {len(early):,} "
        f"(successful: {int((early['LoginSuccess'] == 'Success').sum()):,}, "
        f"failed: {int((early['LoginSuccess'] == 'Failure').sum()):,})",
    ]
    if len(early):
        grouped = (
            early.groupby(["Date", "UserName", "Country"])
            .agg(Attempts=("LogEntry", "size"),
                 Failed=("LoginSuccess", lambda s: int((s == "Failure").sum())),
                 First=("LoginTime", "min"), Last=("LoginTime", "max"))
            .reset_index().sort_values(["Date", "UserName"])
        )
        lines += [
            "",
            "| Date | UserName | Country | Attempts | Failed | First | Last |",
            "|---|---|---|---:|---:|---|---|",
        ]
        lines += [
            f"| {r.Date:%Y-%m-%d} | {r.UserName} | {r.Country} | {r.Attempts:,} | "
            f"{r.Failed:,} | {r.First} | {r.Last} |"
            for r in grouped.itertuples()
        ]
    lines.append("")
    return lines


def same_second_logins(log):
    """The same username with two or more attempts in the same second."""
    df = with_timestamp(log)
    dup = df[df.duplicated(["UserName", "Timestamp"], keep=False)]
    groups = dup.groupby(["UserName", "Timestamp"])
    mix = groups["LoginSuccess"].agg(lambda s: " + ".join(sorted(s))).value_counts()
    same_ip = int((groups["IPAddress"].nunique() == 1).sum())
    lines = [
        "## Same-second attempts",
        "",
        f"- **Times a username made 2+ attempts in the same second:** "
        f"{groups.ngroups:,} ({len(dup):,} rows, "
        f"{dup['UserName'].nunique():,} usernames); same IP each time: {same_ip:,}",
        "",
        "| Outcomes in the same second | Times |",
        "|---|---:|",
    ]
    lines += [f"| {k} | {v:,} |" for k, v in mix.items()]
    lines.append("")
    return lines


def volume_spikes(log, ratio=5, top_n=10):
    """User-days with `ratio`x or more the user's own median daily attempts."""
    daily = log.groupby(["UserName", "Date"]).agg(
        Attempts=("LogEntry", "size"),
        Failed=("LoginSuccess", lambda s: int((s == "Failure").sum())),
        IPs=("IPAddress", "nunique"),
    ).reset_index()
    daily["Median"] = daily.groupby("UserName")["Attempts"].transform("median")
    daily["Ratio"] = daily["Attempts"] / daily["Median"]
    spikes = daily[daily["Ratio"] >= ratio].sort_values(
        ["Ratio", "UserName"], ascending=[False, True]
    )
    per_date = spikes.groupby("Date").size()
    lines = [
        f"## Volume spikes ({ratio}x a user's own normal)",
        "",
        f"A **spike** is a day on which a username made at least {ratio} times "
        "its own median number of daily attempts (median over the days it was "
        "active).",
        "",
        f"- **Spike days:** {len(spikes):,} from {spikes['UserName'].nunique():,} "
        f"usernames, spread over {spikes['Date'].nunique():,} dates",
        f"- **Most usernames spiking on one date:** "
        f"{int(per_date.max()) if len(per_date) else 0:,}",
        "",
        "| UserName | Date | Attempts | Own median | Ratio | Failed | IPs |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    lines += [
        f"| {r.UserName} | {r.Date:%Y-%m-%d} | {r.Attempts:,} | {r.Median:,.1f} | "
        f"{r.Ratio:,.2f} | {r.Failed:,} | {r.IPs} |"
        for r in spikes.head(top_n).itertuples()
    ]
    lines.append("")
    return lines


def write_facts(sections, bottom_sections=()):
    """Rewrite FACTS.md from scratch so it always matches the latest run.

    `bottom_sections` (long full listings) always go after every regular
    section, so they never bury the other results.
    """
    header = [
        "# FACTS",
        "",
        f"**Course:** {COURSE} · **NetID:** {NETID}",
        "",
        "_Generated by `bot.py` -- do not edit by hand; rerun the bot instead._",
        "",
    ]
    body = [line for section in [*sections, *bottom_sections] for line in section]
    FACTS.write_text("\n".join(header + body), encoding="utf-8")


def main():
    log, employees = load_data()
    sections = [
        basic_login_facts(log, employees),
        employee_login_counts(log, employees),
        failure_rates(log, employees),
    ]
    bottom_sections = []

    post_term_summary, post_term_full = post_termination_logins(log, employees)
    sections.append(post_term_summary)
    bottom_sections.append(post_term_full)

    sections.append(inactive_accounts(log, employees))
    sections.append(non_employee_logins(log, employees))
    sections.append(missing_log_entries(log))
    sections.append(gap_neighbor_analysis(log))
    sections.append(holiday_analysis(log))
    sections.append(travel_check(log))
    sections.append(failure_runs(log))
    sections.append(location_switching(log))
    sections.append(location_data_quality(log))
    sections.append(ip_sharing(log))
    sections.append(off_hours_logins(log))
    sections.append(same_second_logins(log))
    sections.append(volume_spikes(log))

    write_facts(sections, bottom_sections)


if __name__ == "__main__":
    main()
