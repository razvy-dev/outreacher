from taskiq import TaskiqScheduler
from taskiq.middlewares import SmartRetryMiddleware
from taskiq.schedule_sources import LabelScheduleSource
from taskiq_fastapi import init
from taskiq_redis import ListQueueBroker

from app.core.config import settings

broker = ListQueueBroker(
    settings.REDIS_URL,
    # BRPOP intentionally waits indefinitely while the queue is empty.
    socket_timeout=None,
    socket_connect_timeout=5,
).with_middlewares(
    SmartRetryMiddleware(
        default_retry_count=3,
        default_delay=5,
        use_jitter=True,
        use_delay_exponent=True,
        max_delay_exponent=300,
    )
)

init(broker, "app.main:app")

scheduler = TaskiqScheduler(
    broker=broker,
    sources=[LabelScheduleSource(broker)],
)
