import schedule
import time
import logging
from agent import run_agent

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
log = logging.getLogger(__name__)


def job():
    log.info("Scheduled trigger fired — starting agent run.")
    try:
        run_agent()
        log.info("Agent run completed successfully.")
    except Exception as e:
        log.error(f"Agent run failed: {e}")


schedule.every().day.at("06:00").do(job)

log.info("Scheduler started — agent will run daily at 06:00 AM.")
log.info("Running once immediately on startup to verify connection…")
job()

while True:
    schedule.run_pending()
    time.sleep(30)
