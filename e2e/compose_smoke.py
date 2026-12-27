"""Linux smoke test for an already built production image. Requires Compose 2.24.4+."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4


def check(directory, image):
    name = f"msf-test-{uuid4().hex[:12]}"
    compose = Path(__file__).resolve().parents[1] / "docker-compose.prod.yml"
    shutil.copyfile(compose, directory / "compose.yml")
    (directory / "override.yml").write_text(f"""
services:
  app:
    container_name: {name}
    ports: !override ["127.0.0.1::8000"]
    healthcheck:
      interval: 3s
""", encoding="utf-8")
    # Only the test container can reach this bind mount below the private temporary directory.
    data = directory / "data"
    data.mkdir()
    data.chmod(0o777)
    for folder in ("uploads", "exports"):
        (data / folder).mkdir()
        (data / folder).chmod(0o777)
    env = dict(os.environ, MUSHEETFLOW_IMAGE=image, MUSHEETFLOW_USER="10001:10001")
    http = build_opener(ProxyHandler({}))

    def compose_run(*args):
        return subprocess.check_output(
            ["docker", "compose", "-p", name, "-f", "compose.yml", "-f", "override.yml", *args],
            cwd=directory, env=env, text=True, timeout=180,
        ).strip()

    def start():
        compose_run("up", "--pull", "never", "--wait", "--wait-timeout", "90", "-d")
        info = json.loads(subprocess.check_output(["docker", "inspect", name]))[0]
        assert info["State"]["Health"]["Status"] == "healthy"
        assert compose_run("exec", "-T", "app", "id", "-u") == "10001"
        address = compose_run("port", "app", "8000")
        assert address.startswith("127.0.0.1:")
        return f"http://{address}/api/part-options"

    try:
        url = start()
        languages = compose_run("exec", "-T", "app", "tesseract", "--list-langs")
        assert {"deu", "eng", "ita", "fra"} <= set(languages.splitlines()), languages
        options = {"keys": ["F", "Bb"], "clefs": []}
        request = Request(url, method="PUT", headers={"Content-Type": "application/json"},
                          data=json.dumps(options).encode())
        with http.open(request, timeout=10) as response:
            assert response.status == 200
        compose_run("stop")
        assert json.loads(subprocess.check_output(["docker", "inspect", name]))[0]["State"]["ExitCode"] == 0
        # Simulate the restore of one setting while stopped, keeping the backup separate.
        source = data / "part_options.json"
        backup = directory / "backup.json"
        shutil.copyfile(source, backup)
        assert json.loads(backup.read_bytes()) == options
        source.rename(directory / "saved.json")
        shutil.copyfile(backup, source)
        source.chmod(0o644)
        with http.open(start(), timeout=10) as response:
            assert json.load(response) == options
        print("Healthy, UID 10001, four OCR languages, clean stop and restored settings verified.")
    except Exception:
        print(compose_run("logs", "--tail=30"))
        raise
    finally:
        compose_run("down")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="compose-smoke-") as temp:
        check(Path(temp), os.environ["MUSHEETFLOW_IMAGE"])
