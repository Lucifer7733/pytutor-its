"""Production entry point: gunicorn --workers 1 --bind 0.0.0.0:8000 app.wsgi:app
One worker, because learner sessions are held in process memory (see report 4.4)."""
from app.app import create_app
app = create_app()
