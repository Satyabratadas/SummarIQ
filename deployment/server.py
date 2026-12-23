"""The whole app in one process, for hosts that run one container.

The page is public on $PORT. The API listens inside the container only, so its
limits cannot be passed by calling it directly.

To start it: python -m deployment.server
"""
import os
import threading

API_PORT = 8000


def main():
    # Imported here, because the processes that read papers import this module too.
    import uvicorn

    from src import app, config

    api = uvicorn.Server(uvicorn.Config(app.app, host="127.0.0.1", port=API_PORT))
    threading.Thread(target=api.run, daemon=True).start()

    os.environ["SUMMARIQ_API_URL"] = f"http://127.0.0.1:{API_PORT}"
    if not (config.LLM_API_KEY or config.MODEL_URL):
        os.environ.setdefault("SUMMARIQ_SHOW_SUMMARIZER", "0")
    from deployment.gradio_app import launch

    launch()


if __name__ == "__main__":
    main()
