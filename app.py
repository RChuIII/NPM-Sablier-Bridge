from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
import httpx
import asyncio
import time
import json
import os
import threading

app = FastAPI()

SABLIER_BASE = os.environ.get("SABLIER_BASE")
if not SABLIER_BASE:
    raise RuntimeError("Environment variable SABLIER_BASE is required")
    
CONFIG_PATH = "/config/services.json"

# cooldown cache
last_trigger = {}
COOLDOWN = 15

# config cache
_config_cache = None
_config_mtime = 0
_config_lock = threading.Lock()


# -------------------------
# LOAD + HOT RELOAD
# -------------------------
def load_config():
    global _config_cache, _config_mtime

    try:
        mtime = os.path.getmtime(CONFIG_PATH)
    except FileNotFoundError:
        _config_cache = {"default": ["default", "15m"]}
        return _config_cache

    if _config_cache is None or mtime != _config_mtime:
        with open(CONFIG_PATH) as f:
            _config_cache = json.load(f)
        _config_mtime = mtime
        print("Reloaded services.json")

    return _config_cache


# -------------------------
# SAVE CONFIG (thread-safe)
# -------------------------
def save_config(config):
    global _config_mtime

    with _config_lock:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config, f, indent=4)

        _config_mtime = os.path.getmtime(CONFIG_PATH)


# -------------------------
# DOMAIN → GROUP
# -------------------------
def derive_group(domain):
    # "ittools.homelab.local" → "ittools"
    return domain.split(".")[0]


# -------------------------
# GET OR CREATE CONFIG
# -------------------------
def get_config(domain):
    config = load_config()

    if domain in config:
        return config[domain]

    # AUTO-GENERATE ENTRY
    group = derive_group(domain)
    duration = "15m"

    print(f"Auto-adding {domain} → [{group}, {duration}]")

    config[domain] = [group, duration]
    save_config(config)

    return config[domain]


# -------------------------
# COOLDOWN LOGIC
# -------------------------
def should_trigger(domain):
    now = time.time()
    last = last_trigger.get(domain, 0)
    return (now - last) > COOLDOWN


def mark_triggered(domain):
    last_trigger[domain] = time.time()


# -------------------------
# HEALTH CHECK LOOP
# -------------------------
async def wait_until_up(domain):
    url = f"http://{domain}"

    async with httpx.AsyncClient() as client:
        for _ in range(20):  # ~10 seconds max
            try:
                r = await client.get(url, timeout=1)
                if r.status_code < 500:
                    return True
            except Exception:
                pass

            await asyncio.sleep(0.5)

    return False


# -------------------------
# MAIN ENDPOINT
# -------------------------
@app.get("/wake")
async def wake(request: Request):
    domain = request.headers.get("host")

    if not domain:
        return {"error": "no host header"}

    # trigger sablier
    if should_trigger(domain):
        group, duration = get_config(domain)

        async with httpx.AsyncClient(timeout=3) as client:
            try:
                await client.get(
                    f"{SABLIER_BASE}/api/strategies/blocking",
                    params={
                        "group": group,
                        "session_duration": duration
                    }
                )
                print(f"Waking {domain} → {group}")
            except Exception as e:
                print(f"Sablier error: {e}")

        mark_triggered(domain)

    # wait until service is actually up
    await wait_until_up(domain)

    # return auto-refresh page
    return HTMLResponse(f"""
    <html>
        <head>
            <meta http-equiv="refresh" content="2">
        </head>
        <body>
            <h3>Starting {domain}… retrying</h3>
        </body>
    </html>
    """)