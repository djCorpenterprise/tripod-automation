"""
Tripod's Scheduler
Runs updater.py jobs on a fixed ET schedule:
  - 8:00 AM ET  → morning stocks update
  - 12:00 PM ET → noon sports picks update
  - 5:00 PM ET  → EOD stocks update
"""

import logging
import subprocess
import sys
import os
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from zoneinfo import ZoneInfo

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

ET = ZoneInfo("America/New_York")
SCRIPT = os.path.join(os.path.dirname(__file__), "updater.py")

def run_job(job_name):
    log.info(f"▶ Starting job: {job_name}")
    try:
        result = subprocess.run(
            [sys.executable, SCRIPT, job_name],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if result.stdout:
            log.info(result.stdout.strip())
        if result.returncode != 0:
            log.error(f"Job failed: {result.stderr.strip()}")
        else:
            log.info(f"✓ Job complete: {job_name}")
    except subprocess.TimeoutExpired:
        log.error(f"✗ Job timed out: {job_name}")
    except Exception as e:
        log.error(f"✗ Job error: {job_name} — {e}")

def morning_stocks():
    run_job("morning_stocks")

def noon_picks():
    run_job("noon_picks")

def eod_stocks():
    run_job("eod_stocks")

if __name__ == "__main__":
    scheduler = BlockingScheduler(timezone=ET)

    # 8:00 AM ET — morning stocks
    scheduler.add_job(
        morning_stocks,
        CronTrigger(hour=8, minute=0, timezone=ET),
        id="morning_stocks",
        name="8am ET — Morning stocks update",
    )

    # 12:00 PM ET — noon picks
    scheduler.add_job(
        noon_picks,
        CronTrigger(hour=12, minute=0, timezone=ET),
        id="noon_picks",
        name="12pm ET — Noon sports picks",
    )

    # 5:00 PM ET — EOD stocks
    scheduler.add_job(
        eod_stocks,
        CronTrigger(hour=17, minute=0, timezone=ET),
        id="eod_stocks",
        name="5pm ET — EOD stocks update",
    )

    log.info("Scheduler started. Jobs:")
    for job in scheduler.get_jobs():
        log.info(f"  • {job.name}")

    try:
        scheduler.start()
    except KeyboardInterrupt:
        log.info("Scheduler stopped.")
