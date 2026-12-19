"""Optional verified-email delivery. No CRM address or browser redirect is trusted."""
from email.message import EmailMessage
import smtplib
import ssl
from starlette.concurrency import run_in_threadpool
from app.core.config import settings


def configured():
    return bool(settings.customer_portal_smtp_host and settings.customer_portal_smtp_sender)


def _send(target, purpose, proof):
    mail = EmailMessage()
    mail["From"] = settings.customer_portal_smtp_sender
    mail["To"] = target
    mail["Subject"] = "Salon customer access: " + purpose
    mail.set_content(
        "You requested " + purpose + ".\n\n"
        "Open the salon customer access page and paste this private verification text:\n\n"
        + proof + "\n\nIt expires in 15 minutes and can be used once. "
        "Do not share it with salon staff. If you did not request it, ignore this message."
    )
    with smtplib.SMTP_SSL(settings.customer_portal_smtp_host, settings.customer_portal_smtp_port,
        timeout=10, context=ssl.create_default_context()) as server:
        if settings.customer_portal_smtp_username:
            server.login(settings.customer_portal_smtp_username, settings.customer_portal_smtp_password or "")
        server.send_message(mail)


async def deliver(target, purpose, account, challenge, token):
    if not configured():
        raise RuntimeError("Customer security mail is not configured")
    proof = str(account.id) + "." + str(challenge.id) + "." + token
    await run_in_threadpool(_send, target, purpose, proof)
