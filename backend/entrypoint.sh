#!/bin/sh
set -e

# Wait for redis if needed here

# Check what the main command is
if [ "$1" = 'daphne' ]; then
    echo "Running Django migrations..."
    python manage.py makemigrations
    python manage.py migrate
    echo "Starting Server..."
fi

exec "$@"
