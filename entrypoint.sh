#!/bin/sh
set -e
flask --app wsgi db upgrade
flask --app wsgi seed
# Sem access log: o caminho /bem-estar não deve aparecer em registro de acesso.
exec gunicorn -b 0.0.0.0:8000 --access-logfile /dev/null wsgi:app
