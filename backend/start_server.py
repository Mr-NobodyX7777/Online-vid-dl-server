"""One-click launcher: prepares settings, shows the phone address and API key, then starts the server."""
import shutil
import socket
import subprocess
import sys

import uvicorn

from app import engine
from app.config import ENV_FILE, ensure_config, settings


def set_env_value(key: str, value: str) -> None:
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    out, found = [], False
    for line in lines:
        if line.strip().startswith(f"{key}="):
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    ENV_FILE.write_text("\n".join(out) + "\n", encoding="utf-8")


def lan_address() -> str:
    """Finds the address this PC uses on the local network. The UDP connect sends no data."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def copy_to_clipboard(text: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        subprocess.run(["clip"], input=text.encode("utf-8"), check=True)
        return True
    except (OSError, subprocess.CalledProcessError):
        return False


def main() -> None:
    ensure_config()
    set_env_value("API_HOST", "0.0.0.0")  # the phone needs to reach the server over Wi-Fi
    port = settings.api_port
    address = f"{lan_address()}:{port}"
    copied = copy_to_clipboard(settings.api_key)

    line = "=" * 64
    print(line)
    print("  YouTube DL server is starting")
    print(line)
    print(f"  Server address:  {address}")
    print(f"  API key:         {settings.api_key}")
    print(f"  Key copied:      {'yes, paste it with Ctrl+V' if copied else 'no (copy it from above)'}")
    print()
    print(f"  FFmpeg:  {'OK' if engine.HAS_FFMPEG else 'NOT FOUND (audio and HD merging will fail)'}")
    print(f"  Deno:    {'OK' if shutil.which('deno') else 'NOT FOUND (some YouTube formats will fail)'}")
    print(f"  Files:   {settings.download_dir}")
    print(line)
    print("  Keep this window open while you use the app. Press Ctrl+C to stop.")
    print(line)
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
