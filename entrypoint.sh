#!/bin/sh
set -e
python manage.py makemigrations --noinput ledger merchants payments web
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec "$@"
