"""Xiaozhi config-portal driver (http://192.168.4.1) - stdlib only.

Speaks the esp-wifi-connect portal: /scan, /submit, /saved/list,
/saved/set_default, /saved/delete, /exit_config.
CRITICAL: /submit only SAVES the network if the device CONNECTS at that
moment - a not-visible network answers {"success":false} and stores nothing.
The portal does NOT auto-exit on connect: submit every network in one
session, verify each with 'saved', end with the home SSID.

Usage: uv run python wifi_portal.py <cmd> [args]
  wait_ap [prefix]      poll netsh scan for the config AP (default Xiaozhi-)
  connect               connect laptop to the config AP (open XML profile)
                        and poll until the portal answers
  saved                 list saved SSIDs (GET /saved/list)
  scan                  list APs the DEVICE sees (GET /scan)
  submit <ssid> [pass]  add/update a network (blocks through connect attempt)
  default <index>       set default entry (GET /saved/set_default?index=N)
  delete <index>        delete entry by index (GET /saved/delete?index=N)
  exit                  POST /exit_config (leave config mode)
"""
import json
import os
import re
import tempfile
import subprocess
import sys
import time
import urllib.request

PORTAL = "http://192.168.4.1"
AP_PREFIX = "Xiaozhi-"
PROFILE = os.path.join(tempfile.gettempdir(), "ap_profile.xml")


def http(method, path, body=None, timeout=8):
    req = urllib.request.Request(PORTAL + path, method=method)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, data=data, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "replace")


def find_ap(prefix):
    out = subprocess.run(["netsh", "wlan", "show", "networks"],
                         capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    for line in out.splitlines():
        m = re.search(r"SSID \d+ : (.+)", line)
        if m and m.group(1).strip().startswith(prefix):
            return m.group(1).strip()
    return None


def wait_ap(prefix):
    start = time.time()
    while time.time() - start < 90:
        ssid = find_ap(prefix)
        if ssid:
            print("FOUND AP:", ssid)
            return 0
        time.sleep(5)
    print("no config AP visible in 90s (device not in config mode?)")
    return 1


def connect(prefix):
    ssid = find_ap(prefix)
    if not ssid:
        print("no config AP to connect")
        return 1
    xml = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
  <name>{ssid}</name>
  <SSIDConfig><SSID><name>{ssid}</name></SSID></SSIDConfig>
  <connectionType>ESS</connectionType>
  <connectionMode>manual</connectionMode>
  <MSM><security><authEncryption>
    <authentication>open</authentication><encryption>none</encryption><useOneX>false</useOneX>
  </authEncryption></security></MSM>
</WLANProfile>"""
    with open(PROFILE, "w", encoding="utf-8") as f:
        f.write(xml)
    subprocess.run(["netsh", "wlan", "add", "profile", "filename=" + PROFILE,
                    "user=all"], capture_output=True)
    r = subprocess.run(["netsh", "wlan", "connect", "name=" + ssid],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print("connect:", (r.stdout or r.stderr).strip())
    for i in range(30):
        try:
            st, body = http("GET", "/saved/list", timeout=3)
            print(f"portal ready after {i * 2}s; saved = {body}")
            return 0
        except Exception:
            time.sleep(2)
    print("portal not reachable (portal is http://192.168.4.1)")
    return 1


def saved():
    print(http("GET", "/saved/list")[1])


def scan():
    d = json.loads(http("GET", "/scan")[1])
    for ap in d.get("aps", []):
        print(f"{ap.get('rssi', 0):>4}  {ap.get('ssid', '')}")
    print("support_5g:", d.get("support_5g"))


def submit(ssid, pwd=""):
    print(http("POST", "/submit", {"ssid": ssid, "password": pwd},
               timeout=25)[1])


def default(idx):
    print(http("GET", f"/saved/set_default?index={idx}")[1])


def delete(idx):
    print(http("GET", f"/saved/delete?index={idx}")[1])


def exit_config():
    print(http("POST", "/exit_config", body={}, timeout=8)[1])


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def current_ssid():
    out = sh(["netsh", "wlan", "show", "interfaces"]).stdout or ""
    m = re.search(r"\bSSID\s+: (.+)", out)
    return m.group(1).strip() if m else None


def set_all_manual():
    # Windows NLM roams off the device AP ("no internet") to any known WLAN
    # profile mid-procedure - EVERY user profile must go manual first.
    out = sh(["netsh", "wlan", "show", "profiles"]).stdout or ""
    for name in [m.strip() for m in re.findall(r": (.+)", out)]:
        if name and not name.startswith("<") and AP_PREFIX not in name:
            sh(["netsh", "wlan", "set", "profileparameter",
                "name=" + name, "connectionmode=manual"])


def wait_lease(seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        if "192.168.4." in (sh(["ipconfig"]).stdout or ""):
            return True
        time.sleep(2)
    return False


def ensure_portal(attempts=6):
    for _ in range(attempts):
        cur = current_ssid()
        if not cur or not cur.startswith(AP_PREFIX):
            connect(AP_PREFIX)
        if wait_lease(10):
            try:
                return http("GET", "/saved/list", timeout=8)[1]
            except Exception:
                pass
        time.sleep(2)
    return None


def work(nets_json):
    """Full anti-roam session: all WLAN profiles manual -> connect device AP ->
    submit every [ssid, pass] pair (retrying through roams) -> set default to
    the first SSID -> exit_config.
    Usage: work '[["HomeSSID","pass"],["OtherSSID","pass"]]'"""
    nets = json.loads(nets_json)
    set_all_manual()
    if not connect(AP_PREFIX):
        print("FATAL: cannot connect to config AP")
        return 1
    before = ensure_portal()
    if before is None:
        print("FATAL: portal unreachable")
        return 1
    print("saved before:", before)
    for ssid, pwd in nets:
        for attempt in range(3):
            cur = current_ssid()
            if not cur or not cur.startswith(AP_PREFIX):
                print("  [roam] reconnecting...")
                connect(AP_PREFIX)
                wait_lease(15)
            try:
                body = http("POST", "/submit", {"ssid": ssid, "password": pwd},
                            timeout=60)[1]
                print(ssid, "->", body)
                if '"success":true' in body or "Failed to connect" in body:
                    break
            except Exception as e:
                print("  retry:", e)
                time.sleep(3)
    after = ensure_portal()
    print("saved after:", after)
    try:
        default(json.loads(after).index(nets[0][0]))
    except Exception:
        pass
    exit_config()
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "wait_ap":
        sys.exit(wait_ap(sys.argv[2] if len(sys.argv) > 2 else AP_PREFIX))
    elif cmd == "connect":
        sys.exit(connect(sys.argv[2] if len(sys.argv) > 2 else AP_PREFIX))
    elif cmd == "saved":
        saved()
    elif cmd == "scan":
        scan()
    elif cmd == "submit":
        submit(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
    elif cmd == "default":
        default(sys.argv[2])
    elif cmd == "delete":
        delete(sys.argv[2])
    elif cmd == "exit":
        exit_config()
    elif cmd == "work":
        sys.exit(work(sys.argv[2]))
    else:
        print(__doc__)
        sys.exit(2)
