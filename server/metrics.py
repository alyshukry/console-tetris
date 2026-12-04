import asyncio
import json
import logging

from sqlalchemy import create_engine, text

from server.config import settings

#########################################################
### used to log game metrics for personal cv purposes ###
#########################################################

log = logging.getLogger(__name__)

PROJECT = "console-tetris"

engine = (
    create_engine(
        settings.metrics_database_url,
        pool_size=1,
        max_overflow=2,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )
    if settings.metrics_database_url
    else None
)

tasks: set[asyncio.Task] = set()

INSERT = text(
    "insert into metrics (project, name, value, data) "
    "values (:project, :name, :value, cast(:data as jsonb))"
)


def write(name: str, value: float | None, data: dict | None) -> None:
    assert engine is not None
    with engine.begin() as conn:
        conn.execute(
            INSERT,
            {
                "project": PROJECT,
                "name": name,
                "value": value,
                "data": json.dumps(data) if data is not None else None,
            },
        )


async def record(name: str, value: float | None, data: dict | None) -> None:
    try:
        await asyncio.wait_for(asyncio.to_thread(write, name, value, data), timeout=5)
    except Exception:
        log.warning("metrics write failed", exc_info=True)


def track(name: str, value: float | None = None, data: dict | None = None) -> None:
    if engine is None:
        return
    task = asyncio.create_task(record(name, value, data))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
