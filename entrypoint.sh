#!/bin/sh
set -e
python manage.py makemigrations --noinput ledger merchants payments
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec "$@"
