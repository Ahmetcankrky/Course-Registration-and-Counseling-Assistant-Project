import os

import django


# Focused pytest tests import models but do not connect to a database.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("SECRET_KEY", "unit-tests-only")
os.environ.setdefault("DB_NAME", "swe307_unit_unused")
os.environ.setdefault("DB_USER", "unit-unused")
os.environ.setdefault("DB_PASSWORD", "")
django.setup()
