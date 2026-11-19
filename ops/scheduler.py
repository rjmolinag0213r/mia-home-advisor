"""Cadence scheduler and alert dispatcher (plan v2 §7.7, §12).

    python -m ops.scheduler --status          # check last fetch age and due status for every MVP source
    python -m ops.scheduler --alerts          # scan audit reports and list active alerts
    python -m ops.scheduler --schtasks        # print Windows Task Scheduler commands for plan v2 §12
"""
import json
import smtplib
import sys
from datetime import date, datetime, timezone
from email.message import EmailMessage
from pathlib import Path

import config
from audit import gates
from manifest.validate import load_sources


def last_fetched_date(source_id: str, root: Path) -> date | None:
    log = root / "archive" / source_id / "fetch_log.jsonl"
    if not log.exists():
        return None
    lines = [ln for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return None
    rec = json.loads(lines[-1])
    raw = str(rec.get("fetched_at") or "")[:10]
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def schedule_status(sources: list[dict] | None = None, root: Path | None = None,
                    today: date | None = None) -> list[dict]:
    """Return schedule & due status for each source based on cadence and fetch_log.jsonl."""
    root = Path(root or config.DATA_DIR)
    sources = sources if sources is not None else [s for s in load_sources() if s.get("mvp")]
    today = today or datetime.now(timezone.utc).date()
    rows = []
    for s in sources:
        cadence = s.get("cadence", "static")
        limit = gates.CADENCE_DAYS.get(cadence)
        last = last_fetched_date(s["id"], root)
        age = (today - last).days if last else None
        due = (last is None) if cadence == "static" else (last is None or (limit is not None and age >= limit))
        rows.append({
            "source_id": s["id"],
            "name": s.get("name", s["id"]),
            "cadence": cadence,
            "last_fetched": last.isoformat() if last else "never",
            "age_days": age,
            "due": bool(due),
        })
    return rows


def extract_alerts(summary: dict) -> list[dict]:
    """Check one batch summary for Tier 1 changes, stat conflicts, flag storms, or Gate 7 eval blocks."""
    alerts = []
    bid = summary.get("batch_id", "")
    sid = summary.get("source_id", "")
    if summary.get("flag_storm"):
        alerts.append({"severity": "HIGH", "kind": "flag_storm", "batch_id": bid, "source_id": sid,
                       "message": f"Flag storm in {sid}: flag rate {summary.get('flag_rate', 0):.1%} (>20%)."})
    for issue in summary.get("issues", []):
        rules = " ".join(issue.get("rules", []))
        if "tier1_changed" in rules:
            alerts.append({"severity": "HIGH", "kind": "tier1_change", "batch_id": bid, "source_id": sid,
                           "chunk_id": issue.get("chunk_id"),
                           "message": f"Tier 1 law/gov text changed in {issue.get('chunk_id')}."})
        if "conflict" in rules or "jump" in rules:
            alerts.append({"severity": "MEDIUM", "kind": "stat_conflict", "batch_id": bid, "source_id": sid,
                           "chunk_id": issue.get("chunk_id"),
                           "message": f"Market stat anomaly ({rules}) in {issue.get('chunk_id')}."})
    ev = (summary.get("eval") or {}).get("result") or {}
    if ev.get("outcome") == "FLAG":
        alerts.append({"severity": "CRITICAL", "kind": "eval_block", "batch_id": bid, "source_id": sid,
                       "message": f"Gate 7 blocked batch {bid}: {ev.get('evidence', '')}"})
    return alerts


def record_alerts(alerts: list[dict], root: Path | None = None, send_email: bool = False) -> list[dict]:
    """Append alerts to data/alerts.jsonl and optionally email them via SMTP if configured."""
    if not alerts:
        return []
    root = Path(root or config.DATA_DIR)
    root.mkdir(parents=True, exist_ok=True)
    log_path = root / "alerts.jsonl"
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with log_path.open("a", encoding="utf-8") as fh:
        for a in alerts:
            fh.write(json.dumps(a | {"created_at": stamp}, ensure_ascii=False) + "\n")
    if send_email and config.ALERT_EMAIL_TO and config.SMTP_HOST:
        msg = EmailMessage()
        msg["Subject"] = f"[Miami Advisor Audit Alert] {len(alerts)} issue(s) detected"
        msg["From"] = f"miami-advisor@{config.SMTP_HOST}"
        msg["To"] = config.ALERT_EMAIL_TO
        msg.set_content("\n".join(f"[{a['severity']}] {a['kind']}: {a['message']}" for a in alerts))
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as smtp:
            smtp.send_message(msg)
    return alerts


def scan_report_alerts(root: Path | None = None) -> list[dict]:
    root = Path(root or config.DATA_DIR)
    reports_dir = root / "reports"
    if not reports_dir.exists():
        return []
    out = []
    for p in sorted(reports_dir.glob("audit_*.json"), reverse=True)[:25]:
        try:
            out.extend(extract_alerts(json.loads(p.read_text(encoding="utf-8"))))
        except Exception:
            continue
    return out


def task_scheduler_commands(python_exe: str = "python") -> list[dict]:
    """Generate Windows Task Scheduler (schtasks) commands matching Plan v2 §12."""
    cwd = str(config.ROOT)
    return [
        {
            "job": "RSS Fetch + Audit (Daily 03:00 ET)",
            "cadence": "daily",
            "command": f'schtasks /Create /SC DAILY /TN "MiamiAdvisor_DailyRSS" /TR "cmd /c cd /d \\"{cwd}\\" && {python_exe} run_pipeline.py --cadence daily" /ST 03:00 /F',
        },
        {
            "job": "Freddie Mac PMMS + Weekly Feeds (Thu 14:00 ET)",
            "cadence": "weekly",
            "command": f'schtasks /Create /SC WEEKLY /D THU /TN "MiamiAdvisor_WeeklyPMMS" /TR "cmd /c cd /d \\"{cwd}\\" && {python_exe} run_pipeline.py --cadence weekly" /ST 14:00 /F',
        },
        {
            "job": "MIAMI Realtors Monthly Report (1st of Month 04:00 ET)",
            "cadence": "monthly",
            "command": f'schtasks /Create /SC MONTHLY /D 1 /TN "MiamiAdvisor_MonthlyMarket" /TR "cmd /c cd /d \\"{cwd}\\" && {python_exe} run_pipeline.py --cadence monthly" /ST 04:00 /F',
        },
        {
            "job": "Statutes, FAC & Gov Verification (Quarterly)",
            "cadence": "quarterly",
            "command": f'schtasks /Create /SC MONTHLY /MO 3 /D 15 /TN "MiamiAdvisor_QuarterlyLaw" /TR "cmd /c cd /d \\"{cwd}\\" && {python_exe} run_pipeline.py --cadence quarterly" /ST 02:00 /F',
        },
        {
            "job": "Full Golden-Set Eval (Weekly Sunday 05:00 ET)",
            "cadence": "weekly_eval",
            "command": f'schtasks /Create /SC WEEKLY /D SUN /TN "MiamiAdvisor_WeeklyEval" /TR "cmd /c cd /d \\"{cwd}\\" && {python_exe} run_pipeline.py --eval" /ST 05:00 /F',
        },
    ]


def main(argv: list[str]) -> int:
    if "--schtasks" in argv:
        for item in task_scheduler_commands():
            print(f"# {item['job']}\n{item['command']}\n")
        return 0
    if "--alerts" in argv:
        alerts = scan_report_alerts()
        if not alerts:
            print("No active alerts in recent audit reports.")
        for a in alerts:
            print(f"[{a['severity']}] {a['kind']} ({a['batch_id']}): {a['message']}")
        return 0
    for row in schedule_status():
        flag = "DUE" if row["due"] else "OK "
        print(f"{flag}  {row['source_id']:<30} cadence={row['cadence']:<10} last={row['last_fetched']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
