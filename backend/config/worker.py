from uvicorn_worker import UvicornWorker


class ASGIWorker(UvicornWorker):
    CONFIG_KWARGS = {
        "loop": "auto",
        "http": "auto",
        "lifespan": "off",
        "ws_max_size": 16384,
        "ws_ping_interval": 20,
        "ws_ping_timeout": 20,
    }
