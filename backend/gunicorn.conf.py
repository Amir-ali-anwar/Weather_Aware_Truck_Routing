"""Gunicorn settings (BIA-19, BIA §12): 1 worker process × 8 threads, in-process throttles.

Start: gunicorn config.wsgi  (Render start command). Linux/macOS only; use runserver on Windows.
"""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("GUNICORN_WORKERS", "1"))  # throttles are per process (BIA-19)
threads = int(os.environ.get("GUNICORN_THREADS", "8"))
worker_class = "gthread"
timeout = 35  # > PLAN_TIME_BUDGET_S (25) + margin
graceful_timeout = 35
accesslog = None  # the app's request-id access log is used instead (no query strings logged)
errorlog = "-"
preload_app = False  # nothing is created at import time anyway (wiring is lazy)


def worker_exit(server, worker):  # close HTTP clients + weather executor (BIA-4)
    try:
        from trips.wiring import shutdown

        shutdown()
    except Exception:  # pragma: no cover - best effort
        pass
