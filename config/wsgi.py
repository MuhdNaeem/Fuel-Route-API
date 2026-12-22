"""
WSGI config for config project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
app = application

if os.environ.get("VERCEL") and not os.path.exists("/tmp/db.sqlite3"):
    try:
        from django.core.management import call_command

        call_command("migrate", "--noinput", verbosity=0)
    except Exception:
        pass
