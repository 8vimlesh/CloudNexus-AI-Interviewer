from datetime import UTC, datetime
from html import escape
from uuid import UUID
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session
from app.models import Interview, EmailLog
from app.repositories.resumes import worker_engine
from app.integrations import email_provider
from app.core.security import verify_interview_token
from app.core.config import settings
from app.workers.celery_app import celery_app


@celery_app.task(bind=True, name="cloudnexus.send_interview_email", max_retries=4)
def send_interview_email_task(self, interview_id, email_type):
    with Session(worker_engine, expire_on_commit=False) as db:
        item = db.get(Interview, UUID(interview_id))
        if not item:
            return
        cancel = email_type == "cancelled"
        if item.interview_status != ("cancelled" if cancel else "scheduled"):
            return
        local_start = item.scheduled_at.astimezone(ZoneInfo(item.timezone))
        schedule = (
            f"Scheduled: {local_start.strftime('%A, %d %B %Y at %I:%M %p')} "
            f"({item.timezone}, UTC{local_start.strftime('%z')}), "
            f"duration {item.duration_minutes} minutes."
        )
        body = schedule
        html_body = f"<html><body><p>{escape(schedule)}</p>"
        if not cancel:
            token = (
                email_provider.envelope().decrypt(self.request.headers["ticket"].encode()).decode()
            )
            if not verify_interview_token(
                token, item.token_hash
            ) or item.token_expiry <= datetime.now(UTC):
                return
            url = f"{settings.frontend_base_url.rstrip('/')}/interview/{token}"
            role = item.application.job_role.title
            body = (f"Cloud Nexus interview for {role}\n{schedule}\n"
                    "This link is unique to you and can only be used once. Find a quiet place with a working microphone and speaker.\n"
                    f"Start Interview: {url}\nNeed to reschedule? Please reply to this email or contact HR.")
            html_body = (f'<html><body style="font-family:Arial,sans-serif;color:#17332c;max-width:600px;margin:auto;padding:24px">'
                         f'<h1>Interview for {escape(role)}</h1><p>{escape(schedule)}</p>'
                         '<p>This link is unique to you and can only be used once. Please find a quiet place and check your microphone and speaker before starting.</p>'
                         f'<p><a href="{escape(url, quote=True)}" style="display:inline-block;padding:13px 20px;background:#145b48;color:white;border-radius:8px;text-decoration:none">Start Interview →</a></p>'
                         '<p>Need to reschedule? Please reply to this email or contact HR.</p>'
                         f'<p>Start: {escape(url)}</p></body></html>')
        else:
            body += "\nThis interview has been cancelled."
            html_body += "<p>This interview has been cancelled.</p>"
        if cancel:
            html_body += "</body></html>"
        log = EmailLog(
            interview_id=item.id,
            recipient=item.application.candidate.email,
            subject="Cloud Nexus interview " + email_type,
            email_type=email_type,
            attempt=self.request.retries + 1,
        )
        if email_provider.delivery_provider() == "console":
            log.body_text = body
            log.body_html = html_body
        db.add(log)
        db.commit()
        try:
            log.provider_message_id = email_provider.send(
                log.recipient, log.subject, body, html_body
            )
        except Exception as exc:
            log.status = "failed"
            log.error_message = type(exc).__name__
            db.commit()
            raise self.retry(
                exc=RuntimeError("Delivery failed"), countdown=10 * 2**self.request.retries
            )
        log.status = "sent"
        log.sent_at = datetime.now(UTC)
        db.commit()
