import re
from datetime import datetime, date, timedelta
from typing import Tuple, Optional


def parse_date_from_query(query: str) -> Optional[Tuple[str, str]]:
    """
    Parse date range from user query.
    Returns (start_date, end_date) in YYYY-MM-DD format or None if no date found.
    """
    query_lower = query.lower()
    current_year = datetime.now().year

    # Month mapping
    months = {'january': 1, 'jan': 1, 'february': 2, 'feb': 2, 'march': 3, 'mar': 3, 'april': 4, 'apr': 4, 'may': 5, 'june': 6, 'jun': 6, 'july': 7, 'jul': 7, 'august': 8, 'aug': 8, 'september': 9, 'sep': 9, 'october': 10, 'oct': 10, 'november': 11, 'nov': 11, 'december': 12, 'dec': 12}

    # Pattern: "september 2025", "sep 2025", etc.
    month_year_pattern = r'(\w+)\s+(\d{4})'
    match = re.search(month_year_pattern, query_lower)

    if match:
        month_str, year_str = match.groups()
        month_num = months.get(month_str)
        if month_num:
            year = int(year_str)
            return _get_month_range(year, month_num)

    # Check for "last X months" (e.g., "last 3 months")
    last_x_months_pattern = r'last\s+(\d+)\s+months?'
    match = re.search(last_x_months_pattern, query_lower)
    if match:
        num_months = int(match.group(1))
        now = datetime.now()
        # End date is end of previous month (or today? usually last X months implies up to now or up to last complete month)
        # Let's assume inclusive of current month usually, BUT for billing "last 3 months" often means [today - 3 months, today] OR [3 months ago 1st, last month end].
        # For Cost Explorer, usually full months are better. Let's do: Start = 1st day of (Month - N), End = Last day of (Month - 1).

        # Example: In Dec, "Last 3 months" -> Sept, Oct, Nov.
        first_day_curr = date(now.year, now.month, 1)
        last_day_prev = first_day_curr - timedelta(days=1)  # End of Nov

        # Go back N months from current month start
        # To do this safely:
        # Subtract N months. simple way:
        # approximate days: N * 30
        # Better: use logic.

        start_date_candidate = first_day_curr
        for _ in range(num_months):
            start_date_candidate = (start_date_candidate - timedelta(days=1)).replace(day=1)

        return start_date_candidate.strftime("%Y-%m-%d"), last_day_prev.strftime("%Y-%m-%d")

    # Check for "last month" or "previous month"
    if any(phrase in query_lower for phrase in ['last month', 'previous month']):
        now = datetime.now()
        first_day_curr = date(now.year, now.month, 1)
        last_day_prev = first_day_curr - timedelta(days=1)
        prev_month_first = date(last_day_prev.year, last_day_prev.month, 1)

        return prev_month_first.strftime("%Y-%m-%d"), last_day_prev.strftime("%Y-%m-%d")

    # Check for Month ONLY (e.g., "june", "july") - Default to current year
    # Sort months by length desc to match "january" before "jan"
    sorted_months = sorted(months.keys(), key=len, reverse=True)
    month_pattern = r'\b(' + '|'.join(sorted_months) + r')\b'
    match = re.search(month_pattern, query_lower)

    if match:
        month_str = match.group(1)
        month_num = months.get(month_str)
        if month_num:
            # Default to current year
            return _get_month_range(current_year, month_num)

    # Check for "current month" or similar
    if any(phrase in query_lower for phrase in ['current month', 'this month']):
        now = datetime.now()
        return _get_month_range(now.year, now.month)

    return None


def _get_month_range(year: int, month: int) -> Tuple[str, str]:
    """Helper to get start and end date strings for a given year and month."""
    from datetime import date, timedelta

    if month == 12:
        next_month, next_year = 1, year + 1
    else:
        next_month, next_year = month + 1, year

    last_day = (date(next_year, next_month, 1) - date(year, month, 1)).days
    start_date = f"{year}-{month:02d}-01"
    end_date = f"{year}-{month:02d}-{last_day:02d}"
    return start_date, end_date
