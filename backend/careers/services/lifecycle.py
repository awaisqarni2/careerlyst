"""Conservative job lifecycle: retain records for saved jobs and resume history."""
import re
from datetime import datetime, date, time, timedelta, timezone

MAX_POSTING_AGE_DAYS = 15

MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_MONTH_PAT = "|".join(sorted(MONTHS.keys(), key=len, reverse=True))
_DATE_TOKEN_PAT = (
    r"(?:"
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:" + _MONTH_PAT + r")\.?,?\s+\d{4}"
    r"|(?:" + _MONTH_PAT + r")\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}"
    r")"
)

_DEADLINE_LABEL_PAT = (
    r"(?:"
    r"last\s+date(?:\s+(?:to|for)\s+(?:apply(?:ing)?|applications?|submi(?:t|ssion)))?"
    r"|application\s+deadline"
    r"|submission\s+deadline"
    r"|closing\s+date"
    r"|expir(?:y|ation)\s+date"
    r"|valid\s+(?:through|until|till)"
    r"|open\s+(?:until|till)"
    r"|accepting\s+applications?\s+(?:until|through|till)"
    r"|apply\s+(?:by|before|until|till)"
    r"|closes?(?:\s+on)?"
    r"|expires?(?:\s+on)?"
    r"|deadline(?:\s+(?:to\s+apply|for\s+applications?))?"
    r")"
)

_DEADLINE_RE = re.compile(
    _DEADLINE_LABEL_PAT + r"\s*(?:[:–—-]|\bis\b|\bon\b)?\s*(?:on\s+)?(" + _DATE_TOKEN_PAT + r")\b",
    re.I,
)

_CLOSED_STATUSES = {
    "closed", "expired", "filled", "inactive", "archived",
    "removed", "cancelled", "canceled", "unavailable",
}

_CLOSED_TEXT_RE = re.compile(
    r"(?:"
    r"\bthis\s+(?:job|position|role|vacancy|opening|posting|listing)\s+(?:is|has\s+been)\s+(?:now\s+)?(?:closed|filled|expired|no\s+longer\s+available)\b"
    r"|\b(?:job|position|role|vacancy|opening)\s+(?:is\s+)?(?:now\s+)?(?:closed|filled)\b"
    r"|\bno\s+longer\s+accepting\s+applications?\b"
    r"|\bapplications?\s+(?:are|is|have)\s+(?:now\s+)?(?:closed|no\s+longer\s+(?:being\s+)?accepted)\b"
    r"|\bapplication\s+(?:window|period)\s+(?:has\s+|is\s+)?closed\b"
    r"|\b(?:posting|listing|job)\s+has\s+expired\b"
    r"|[\[(]\s*(?:closed|expired|filled)\s*[\])]"
    r")",
    re.I,
)


def _end_of_day(year, month, day):
    return datetime.combine(date(year, month, day), time.max, tzinfo=timezone.utc)


def deadline(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return _end_of_day(value.year, value.month, value.day)
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            n = int(value)
            return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, tz=timezone.utc)
        s = str(value).strip()
        if not s:
            return None
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return datetime.combine(date.fromisoformat(s), time.max, tzinfo=timezone.utc)
        m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
        if m:
            return _end_of_day(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-zA-Z]+)\.?,?\s+(\d{4})", s)
        if m and m.group(2).lower() in MONTHS:
            return _end_of_day(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        m = re.fullmatch(r"([a-zA-Z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", s)
        if m and m.group(1).lower() in MONTHS:
            return _end_of_day(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
        if m:
            a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if a > 12:
                return _end_of_day(y, b, a)
            if b > 12:
                return _end_of_day(y, a, b)
            return _end_of_day(y, b, a)
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def extract_deadline(text):
    """Extract an explicit application deadline / expiry / last date from listing text."""
    if not text:
        return None
    for match in _DEADLINE_RE.finditer(str(text)):
        parsed = deadline(match.group(1))
        if parsed and 2020 <= parsed.year <= 2100:
            return parsed
    return None


def is_job_closed(title="", description="", raw=None):
    """Return True if provider metadata or listing text explicitly indicates the job is closed."""
    if isinstance(raw, dict):
        for key in ("closed", "is_closed", "isClosed", "expired", "is_expired", "isExpired", "job_is_expired"):
            if raw.get(key) is True:
                return True
        for key in ("active", "is_active", "isActive", "open", "is_open"):
            if raw.get(key) is False:
                return True
        for key in ("status", "state", "job_status", "jobStatus", "availability"):
            val = str(raw.get(key) or "").strip().lower()
            if val in _CLOSED_STATUSES:
                return True
    combined = f"{title or ''}\n{description or ''}"
    return bool(_CLOSED_TEXT_RE.search(combined))


def active_filter(now):
    """Show active jobs until their expiry date; without expiry, show at most 15 days from posting."""
    from django.db.models import Q
    cutoff = now - timedelta(days=MAX_POSTING_AGE_DAYS)
    has_valid_expiry = Q(expires_at__isnull=False, expires_at__gt=now)
    within_max_age = Q(expires_at__isnull=True) & (
        Q(posted__isnull=False, posted__gte=cutoff)
        | Q(posted__isnull=True, last_seen__gte=cutoff)
    )
    return Q(is_active=True) & (has_valid_expiry | within_max_age)


def sync_job_lifecycle(now=None):
    """Backfill description deadlines and deactivate expired or closed jobs in the database."""
    from django.utils import timezone as dj_tz
    from careers.models import Job

    now = now or dj_tz.now()
    updated = 0
    deactivated = 0
    for j in Job.objects.filter(is_active=True).iterator(chunk_size=300):
        changed = False
        if not j.expires_at:
            found = deadline(j.metadata.get("expires")) or extract_deadline(j.description)
            if found:
                j.expires_at = found
                if not j.metadata.get("expires"):
                    j.metadata = {**j.metadata, "expires": found.date().isoformat()}
                changed = True
        if (j.expires_at and j.expires_at <= now) or is_job_closed(j.title, j.description):
            j.is_active = False
            deactivated += 1
            changed = True
        if changed:
            j.save(update_fields=["expires_at", "is_active", "metadata"])
            updated += 1
    return {"updated": updated, "deactivated": deactivated}
