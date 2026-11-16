"""Envoi d'e-mails (invitations). SMTP si configuré, sinon affichage dans les journaux."""
import logging
import smtplib
from email.message import EmailMessage

from .config import Settings

logger = logging.getLogger("demandia.email")


class ConsoleEmailSender:
    """Mode développement : l'e-mail est écrit dans les journaux (le lien d'invitation y figure)."""
    def send(self, to: str, subject: str, body: str) -> bool:
        logger.warning("E-mail (non envoyé, SMTP non configuré) à %s | %s\n%s", to, subject, body)
        return False


class MemoryEmailSender:
    """Pour les tests."""
    def __init__(self):
        self.outbox: list[dict] = []

    def send(self, to: str, subject: str, body: str) -> bool:
        self.outbox.append({"to": to, "subject": subject, "body": body})
        return True


class SmtpEmailSender:
    def __init__(self, settings: Settings):
        self.s = settings

    def send(self, to: str, subject: str, body: str) -> bool:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.s.smtp_from, to, subject
        msg.set_content(body)
        try:
            if self.s.smtp_port == 465:
                server = smtplib.SMTP_SSL(self.s.smtp_host, self.s.smtp_port, timeout=15)
            else:
                server = smtplib.SMTP(self.s.smtp_host, self.s.smtp_port, timeout=15)
                if self.s.smtp_port != 25:
                    server.starttls()
            with server:
                if self.s.smtp_user:
                    server.login(self.s.smtp_user, self.s.smtp_password or "")
                server.send_message(msg)
            return True
        except Exception:
            logger.exception("Échec d'envoi de l'e-mail à %s", to)
            return False


def get_email_sender(settings: Settings):
    return SmtpEmailSender(settings) if settings.smtp_host else ConsoleEmailSender()


def invitation_email(org_name: str, inviter_name: str, role_label: str, url: str) -> tuple[str, str]:
    subject = f"{inviter_name} vous invite à rejoindre « {org_name} » sur DemandIA"
    body = (f"Bonjour,\n\n{inviter_name} vous invite à rejoindre l'organisation « {org_name} » sur DemandIA "
            f"avec le rôle : {role_label}.\n\nPour accepter l'invitation et créer votre accès :\n{url}\n\n"
            "Ce lien est valable 7 jours. Si vous n'attendiez pas cette invitation, ignorez ce message.\n\n"
            "— DemandIA")
    return subject, body
