"""Start the local site and open it once Django is ready."""
import os
import time
import webbrowser
from http.client import HTTPConnection, HTTPException
from threading import Thread

ADDRESS = "127.0.0.1:8000"


def ready():
    client = HTTPConnection(ADDRESS, timeout=0.5)
    try:
        client.request("GET", "/")
        response = client.getresponse()
        return response.status == 200 and "成长纪行".encode() in response.read(2048)
    except (OSError, HTTPException):
        return False
    finally:
        client.close()


def open_when_ready():
    for _ in range(45):
        if ready():
            webbrowser.open(f"http://{ADDRESS}/")
            return
        time.sleep(0.3)


def main():
    if ready():
        webbrowser.open(f"http://{ADDRESS}/")
        return
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "Blog.settings")
    from django.core.management import execute_from_command_line
    print(f"请保留此窗口。浏览器地址为 http://{ADDRESS}/ ，按 Ctrl+C 停止。", flush=True)
    Thread(target=open_when_ready, daemon=True).start()
    execute_from_command_line(["manage.py", "runserver", ADDRESS, "--noreload"])


if __name__ == "__main__":
    main()
