import os

bind = "0.0.0.0:8000"
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
timeout = 30
graceful_timeout = 30
max_requests = 1000
max_requests_jitter = 100
accesslog = None  # Avoid logging query strings and resource identifiers by default.
errorlog = "-"
forwarded_allow_ips = ""  # Django proxy trust must be enabled explicitly.

worker_class = "config.worker.ASGIWorker"
