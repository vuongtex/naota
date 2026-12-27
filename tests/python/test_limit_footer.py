"""A limit notice followed by the tool's own remark is a notice; followed by an answer it is an answer."""
import _paths  # noqa: F401
import limit_reader

NOTICE = "You've hit your 5-hour limit \u00b7 resets 8pm (America/Chicago)"
REMARKS = (
    "Try again tomorrow or use another plan.",
    "Log out and log back in to refresh your plan.",
    "Set up auto-reload for your credits.",
    "Enter /stats to see your usage history",
    "Learn more about usage limits at https://support.claude.com/en/articles/11647753.",
    "Please wait for the window to reset.",
)
ANSWERS = (
    "Check your plan for tomorrow.",
    "The agent stopped.",
    "Ask sales to send the email.",
    "https://chatgpt.com/share/67ab-12",
    "https://support.claude.com/en/articles/55-plan-a-trip",
    "Dạ shop còn hàng ạ.",
    "Please wait for the window to reset. " * 8,
)
reader = limit_reader.PlanReader()
bad = [r for r in REMARKS if not reader.is_only_notice(f"{NOTICE}\n{r}")]
bad += [a for a in ANSWERS if reader.is_only_notice(f"{NOTICE}\n{a}")]
bad += [r for r in REMARKS if reader.is_only_notice(r)]  # a remark alone is nobody's notice
print(f"{len(bad)} wrong", *bad, sep="\n")
raise SystemExit(1 if bad else 0)
