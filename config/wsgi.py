"""
WSGI config for config project.
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()

# Render dashboards sometimes override Procfile. Ensure schema exists on boot.
if os.getenv('AUTO_MIGRATE', 'True').lower() in ('1', 'true', 'yes'):
    try:
        from django.core.management import call_command

        call_command('migrate', interactive=False, run_syncdb=True, verbosity=1)
    except Exception as exc:
        print(f'AUTO_MIGRATE failed: {type(exc).__name__}: {exc}')
