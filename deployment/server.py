"""The whole app in one process: the page and the API, on $PORT.

To start it: python -m deployment.server
"""
import os


def main():
    # Imported here, because the processes that read papers import this module too.
    import uvicorn
    from prometheus_client import start_http_server

    from deployment import web

    # Numbers for Prometheus have their own port, because they are not public.
    if port := os.getenv("SUMMARIQ_METRICS_PORT"):
        start_http_server(int(port))
    uvicorn.run(
        web.create(), host="0.0.0.0", port=int(os.getenv("PORT", "7860")),
        proxy_headers=False,  # deployment.web reads the visitor's address
        access_log=False,  # it would store the addresses of visitors
        server_header=False,
    )


if __name__ == "__main__":
    main()
