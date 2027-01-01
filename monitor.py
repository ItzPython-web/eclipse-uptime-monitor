import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


STATE_FILE = Path(__file__).with_name("state.json")


def request_ok(url, check_json=False):
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 EclipseMonitor"})
            with urllib.request.urlopen(request, timeout=8) as response:
                if response.status != 200:
                    raise ValueError("Unexpected status")
                if not check_json or json.load(response).get("ok") is True:
                    return True
        except (OSError, ValueError):
            if attempt < 2:
                time.sleep(2)
    return False


def notify(service):
    channel = os.environ["DISCORD_CHANNEL_ID"]
    owner = os.environ["DISCORD_OWNER_ID"]
    token = os.environ["DISCORD_TOKEN"]
    payload = json.dumps({
        "content": f"<@{owner}> Eclipse {service} is down. The external monitor cannot reach it.",
        "allowed_mentions": {"parse": [], "users": [owner]},
    }).encode()
    request = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel}/messages",
        data=payload,
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json",
                 "User-Agent": "Eclipse-Uptime/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        if response.status not in (200, 201):
            raise ValueError("Discord alert failed")


def main():
    try:
        state = json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        state = {}
    # Older runs could save a false chat result without probing it.
    if state.get("chat_state_version") != 1 and state.get("vps") is False and state.get("chat") is False:
        state.pop("chat")

    vps = request_ok("https://eclipse.style/api/verify")
    latest = {"vps": vps}
    chat_status = "skipped (site check failed)"
    if vps:
        chat = request_ok("https://eclipse.style/api/health/chat", True)
        latest["chat"] = chat
        chat_status = "up" if chat else "down"

    for service, up in latest.items():
        if not up and state.get(service) is not False:
            notify(service)

    state.update(latest)
    state["chat_state_version"] = 1
    state["last_day"] = datetime.now(timezone.utc).date().isoformat()
    STATE_FILE.write_text(json.dumps(state, sort_keys=True) + "\n")
    print("VPS:", "up" if vps else "down", "Chat:", chat_status)


if __name__ == "__main__":
    main()
