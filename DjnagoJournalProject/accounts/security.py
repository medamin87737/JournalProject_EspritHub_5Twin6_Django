"""Helpers sécurité compte : e-mail de vérification + TOTP / QR."""

from __future__ import annotations

import base64
import io

import pyotp
import qrcode
from django.conf import settings
from django.core import signing
from django.template.loader import render_to_string
from django.urls import reverse

EMAIL_TOKEN_SALT = 'accounts.email-verify'
EMAIL_TOKEN_MAX_AGE = 60 * 60 * 48  # 48 h
TOTP_ISSUER = 'EspritHub Journal'


def make_email_token(user) -> str:
    return signing.dumps({'uid': str(user.pk), 'email': user.email}, salt=EMAIL_TOKEN_SALT)


def load_email_token(token: str) -> dict | None:
    try:
        return signing.loads(token, salt=EMAIL_TOKEN_SALT, max_age=EMAIL_TOKEN_MAX_AGE)
    except signing.BadSignature:
        return None


def send_verification_email(request, user) -> None:
    from django.core.mail import EmailMultiAlternatives

    token = make_email_token(user)
    path = reverse('email_verify_confirm', kwargs={'token': token})
    verify_url = request.build_absolute_uri(path)
    ctx = {'user': user, 'verify_url': verify_url}
    subject = render_to_string('accounts/emails/email_verify_subject.txt', ctx).strip()
    text_body = render_to_string('accounts/emails/email_verify_email.txt', ctx)
    html_body = render_to_string('accounts/emails/email_verify_email.html', ctx)
    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    message.attach_alternative(html_body, 'text/html')
    message.send(fail_silently=False)


def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_provisioning_uri(user, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=user.email or user.username,
        issuer_name=TOTP_ISSUER,
    )


def totp_qr_data_uri(uri: str) -> str:
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    encoded = base64.b64encode(buf.getvalue()).decode('ascii')
    return f'data:image/png;base64,{encoded}'


def verify_totp(secret: str, code: str) -> bool:
    if not secret or not code:
        return False
    cleaned = ''.join(c for c in str(code) if c.isdigit())
    if len(cleaned) != 6:
        return False
    return pyotp.TOTP(secret).verify(cleaned, valid_window=1)
