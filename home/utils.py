from django.core.mail import send_mail
from django.urls import reverse
from django.conf import settings

def send_verify_email(request, user):
    profile = user.profile

    verify_url = f"http://127.0.0.1:8000/verify-email/{profile.email_token}/"

    subject = "Verify your email"
    message = f"""
Hi {user.username},

Click the link below to verify your email:

{verify_url}
"""

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )
