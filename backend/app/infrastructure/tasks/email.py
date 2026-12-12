from app.infrastructure.email.service import send_email
from app.infrastructure.tasks.broker import broker


@broker.task(task_name="email.send", retry_on_error=True)
def send_email_task(email_to: str, subject: str, html_content: str) -> None:
    send_email(
        email_to=email_to,
        subject=subject,
        html_content=html_content,
    )


async def enqueue_email(*, email_to: str, subject: str, html_content: str) -> None:
    await send_email_task.kiq(email_to, subject, html_content)
