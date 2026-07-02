"""RQ worker entrypoint.

Run with: `python -m app.workers.worker` – or via supervisor (see
`supervisord_worker.conf`).
"""
from __future__ import annotations

from rq import Worker

from ..config.logging import configure_logging, get_logger
from .queue import QUEUE_NAME, get_sync_redis


def main() -> None:
    configure_logging()
    logger = get_logger("worker")
    conn = get_sync_redis()
    worker = Worker([QUEUE_NAME], connection=conn)
    logger.info("worker_starting", queue=QUEUE_NAME)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
