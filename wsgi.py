import os

from app import app

__all__ = ["app"]


if __name__ == "__main__":
    from waitress import serve

    port = int(os.environ.get("PORT", "10000"))
    serve(app, host="0.0.0.0", port=port)
