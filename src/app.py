import subprocess
import sys
import logging
import os
import secrets
import requests
import json
import xmltodict


from netmiko import ConnectHandler
from pathlib import Path 
from ncclient import manager

from fastapi import Depends, FastAPI, Header, HTTPException 

LOG_PATH = Path("logs/lab8.log")
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename=LOG_PATH,
    level=logging.INFO,
    format="%(asctime)s %(message)s",
)

logger = logging.getLogger("lab8")

app = FastAPI(title="Lab 8 Docker Network Automation")

def log(marker: str, **fields):
    details = " " .join(
        f"{key}={value}" for key, value in fields.items()
    )
    logger.info("%s %s", marker, details)

def validate_token(x_webhook_token: str | None = Header(default=None)):
    expected_token = os.getenv("WEBHOOK_TOKEN")

    if not expected_token:
        log("SECURITY_VALIDATION=FAIL", reason="server_not_configured")
        raise HTTPException(
            status_code=503,
            detail ="Authentication unavailable"
        )

    if not x_webhook_token or not secrets.compare_digest(
        x_webhook_token, expected_token
    ):
        log("SECURITY_VALIDATION=FAIL")
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    log("SECURITY_VALIDATION=PASS")


@app.on_event("startup")
async def startup():
    log("SERVER_STARTED")

@app.post("/test", dependencies=[Depends(validate_token)])
def test_webhook():
    return {"status": "success", "message": "Authenticated webhook received"}


@app.post("/device/command", dependencies=[Depends(validate_token)])
def device_command():
    log("WEBHOOK_RECEIVED=/device/command")

    host = os.getenv("CISCO_HOST")
    username = os.getenv("CISCO_USERNAME")
    password = os.getenv("CISCO_PASSWORD")

    if not all([host, username, password]):
        log("NETMIKO_CONFIG_MISSING")
        raise HTTPException(
            status_code=503,
            detail="Cisco connection settings are missing",
        )
    device = {
        "device_type": "cisco_ios",
        "host": host,
        "username": username,
        "password": password,
        "port": 22,
        "conn_timeout": 15,
        "auth_timeout": 15,
        "ssh_strict": True,
        "system_host_keys": True,
    }

    try:
        with ConnectHandler(**device) as connection:
            log("CONNECT_OK: NETMIKO")
            output = connection.send_command(
                "show version",
                read_timeout=30,
            )

        if not output.strip():
            raise ValueError("Device returned empty output")

        output_path = Path("data/device_cmd.txt")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output, encoding="utf-8")

        log("NETWORK_DEVICE_CALLED")

        return {
            "status": "success",
            "command": "show version",
            "output_file": str(output_path),
            "output_length": len(output),
        }

    except Exception as error:
        log(
            "NETMIKO_ERROR",
            error_type=type(error).__name__,
        )
        raise HTTPException(
            status_code=502,
            detail="Network device command failed",
        ) from error

    




@app.post("/card/draw", dependencies=[Depends(validate_token)])
def draw_card():
    log("WEBHOOK_RECEIVED=/card/draw")
    log("CARD_REQUEST_RECEIVED")

    try:
        log("CARD_API_CALLED")

        # Create a new shuffled deck
        deck_response = requests.get(
            "https://deckofcardsapi.com/api/deck/new/shuffle/",
            timeout=10,
        )
        deck_response.raise_for_status()

        deck_data = deck_response.json()
        deck_id = deck_data.get("deck_id")

        if not deck_data.get("success") or not deck_id:
            raise ValueError("Failed to create a deck")

        log("DECK_CREATE_OK")

        # Draw one card from the deck
        card_response = requests.get(
            f"https://deckofcardsapi.com/api/deck/{deck_id}/draw/",
            params={"count": 1},
            timeout=10,
        )
        card_response.raise_for_status()

        card_data = card_response.json()
        cards = card_data.get("cards", [])

        if not card_data.get("success") or not cards:
            raise ValueError("No card returned by API")

        card = cards[0]
        log("DECK_DRAW_OK")

        # Preserve the original card API response
        output_path = Path("data/card.json")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        output_path.write_bytes(card_response.content)

        log("RAW_SAVED=card.json")
        log("CARD_API_SUCCESS")

        return {
            "status": "success",
            "value": card["value"],
            "suit": card["suit"],
            "remaining": card_data.get("remaining"),
            "output_file": str(output_path),
        }

    except requests.RequestException as error:
        log("CARD_API_ERROR", error_type=type(error).__name__)
        raise HTTPException(
            status_code=502,
            detail="Unable to draw card from external API",
        )

    except OSError as error:
        log("CARD_ARTIFACT_ERROR", error_type=type(error).__name__)
        raise HTTPException(
            status_code=500,
            detail="Unable to preserve card API response",
        )

    except (ValueError, KeyError) as error:
        log("CARD_API_ERROR", error_type=type(error).__name__)
        raise HTTPException(
            status_code=502,
            detail="Invalid card API response",
        )





@app.post("/joke", dependencies=[Depends(validate_token)])
def get_joke():
    log("WEBHOOK_RECEIVED=/joke")
    log("JOKE_REQUEST_RECEIVED")

    try:
        log("JOKE_API_CALLED")

        response = requests.get(
            "https://icanhazdadjoke.com/",
            headers={"Accept": "application/json"},
            timeout=10,
        )
        response.raise_for_status()

        joke_data = response.json()
        joke = joke_data.get("joke")

        if not joke:
            log("JOKE_API_ERROR", reason="missing_joke")
            raise ValueError("API response did not contain a joke")

        # Preserve the original API response
        output_path = Path("data/joke.json")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        output_path.write_bytes(response.content)

        log("RAW_SAVED=joke.json")
        log("JOKE_API_SUCCESS")

        return {
            "status": "success",
            "joke": joke,
            "output_file": str(output_path),
        }

    except requests.RequestException as error:
        log("JOKE_API_ERROR", error_type=type(error).__name__)
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve joke from external API",
        )

    except OSError as error:
        log("JOKE_ARTIFACT_ERROR", error_type=type(error).__name__)
        raise HTTPException(
            status_code=500,
            detail="Unable to preserve joke API response",
        )

    except ValueError as error:
        log("JOKE_API_ERROR", error_type=type(error).__name__)
        raise HTTPException(
            status_code=502,
            detail="Invalid joke API response",
        )




@app.post("/restconf/system", dependencies=[Depends(validate_token)])
def restconf_system():
    import ssl
    import hashlib
    import json 
    import urllib3

    log("WEBHOOK_RECEIVED=/restconf/system")

    host = os.getenv("CISCO_HOST")
    username = os.getenv("CISCO_USERNAME")
    password = os.getenv("CISCO_PASSWORD")

    if not all([host, username, password]):
        log("RESTCONF_CONFIG_MISSING")
        raise HTTPException(
            status_code=503,
            detail="Cisco RESTCONF settings are missing",
        )

    cert_path = Path.home() / ".certs/cisco-sandbox.pem"

    if not cert_path.is_file():
        log("RESTCONF_CERT_MISSING")
        raise HTTPException(
            status_code=503,
            detail="Trusted Cisco certificate is missing",
        )

    url = (
        f"https://{host}/restconf/data/"
        "Cisco-IOS-XE-native:native/hostname"
    )

    http = None

    try:
        trusted_der = ssl.PEM_cert_to_DER_cert(
            cert_path.read_text()
        )

        fingerprint = hashlib.sha256(
            trusted_der
        ).hexdigest()

        http = urllib3.PoolManager(
            cert_reqs=ssl.CERT_REQUIRED,
            ca_certs=str(cert_path),
            assert_hostname=False,
            assert_fingerprint=fingerprint,
        )

        headers = urllib3.make_headers(
            basic_auth=f"{username}:{password}"
        )

        headers["Accept"] = "application/yang-data+json"

        response = http.request(
            "GET",
            url,
            headers=headers,
            timeout=urllib3.Timeout(connect=10, read=15),
            retries=False,
            redirect=False,
        )


        if response.status != 200:
            log(
                "RESTCONF_HTTP_ERROR",
                status=response.status,
            )
            raise HTTPException(
                status_code=502,
                detail="Cisco RESTCONF returned an error",
            )

        log("RESTCONF_CALLED")
        log("RESTCONF_TLS_PIN_VERIFIED")

        system_data = json.loads(response.data)

        log(
            "RESTCONF_JSON_KEYS",
            keys=list(system_data.keys()),
        )

        hostname = system_data["Cisco-IOS-XE-native:hostname"]

        output_path = Path("data/restconf_system.json")
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path.write_bytes(response.data)

        log("RAW_SAVED=restconf_system.json")
        log("RESTCONF_SUCCESS")

        return {
            "status": "success",
            "protocol": "RESTCONF",
            "hostname": hostname,
            "output_file": str(output_path),
        }

    except (
        urllib3.exceptions.HTTPError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:
        log(
            "RESTCONF_ERROR",
            error_type=type(error).__name__,
        )

        logger.exception("RESTCONF_EXCEPTION_TRACE")

        raise HTTPException(
            status_code=502,
            detail="RESTCONF request failed",
        ) from error

    finally:
        if http is not None:
            http.clear()


@app.post("/netconf/system", dependencies=[Depends(validate_token)])

def netconf_system():
    log("WEBHOOK_RECEIVED=/netconf/system")

    host = os.getenv("CISCO_HOST")
    username = os.getenv("CISCO_USERNAME")
    password = os.getenv("CISCO_PASSWORD")

    if not all([host, username, password]):
        log("NETCONF_CONFIG_MISSING")
        raise HTTPException(
            status_code=503,
            detail="Cisco NETCONF settings are missing",
        )

    helper_path = Path(__file__).resolve().with_name(
        "netconf_helper.py"
    )

    try:
        result = subprocess.run(
            [sys.executable, str(helper_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=True,
        )

        payload = json.loads(result.stdout)

        if payload.get("status") != "success":
            raise ValueError("NETCONF helper unsuccessful")

        if payload.get("rsa_sha2_verified") is not True:
            raise ValueError("RSA-SHA2 verification failed")

        xml_data = payload["raw_xml"]
        parsed_data = xmltodict.parse(xml_data)

        hostname = parsed_data[
            "rpc-reply"
        ]["data"]["native"]["hostname"]

        if not hostname or hostname != payload["hostname"]:
            raise ValueError("Hostname validation failed")

        log("CONNECT_OK: NETCONF")
        log("NETCONF_RSA_SHA2_VERIFIED")
        log("NETCONF_CALLED")

        output_path = Path("data/netconf_system.xml")
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path.write_bytes(
            xml_data.encode("utf-8")
        )

        log("RAW_SAVED=netconf_system.xml")
        log("NETCONF_SUCCESS")

        return {
            "status": "success",
            "protocol": "NETCONF",
            "hostname": hostname,
            "session_id": payload["session_id"],
            "output_file": str(output_path),
        }

    except (
        subprocess.SubprocessError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:
        log(
            "NETCONF_ERROR",
            error_type=type(error).__name__,
        )

        raise HTTPException(
            status_code=502,
            detail="NETCONF request failed",
        ) from error


# EEM interface-down event receiver
@app.post(
    "/eem/interface-down",
    dependencies=[Depends(validate_token)]
)
def eem_interface_down(payload: dict):

    log("WEBHOOK_RECEIVED=/eem/interface-down")

    required_fields = ("source", "interface", "event", "message")

    if not all(
        isinstance(payload.get(field), str)
        and payload[field].strip()
        for field in required_fields
    ):
        log("EEM_PAYLOAD_INVALID")
        raise HTTPException(
            status_code=422,
            detail="Missing or invalid event fields"
        )

    if payload["event"] != "interface_down":
        log("EEM_EVENT_INVALID")
        raise HTTPException(
            status_code=422,
            detail="Unsupported event type"
        )

    log("EEM_EVENT_RECEIVED")

    try:
        output_path = Path("data/eem_event.json")
        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        output_path.write_text(
            json.dumps(payload, indent=4),
            encoding="utf-8"
        )

        log("RAW_SAVED=eem_event.json")
        log("EEM_EVENT_PROCESSED")

        return {
            "status": "success",
            "source": payload["source"],
            "interface": payload["interface"],
            "event": payload["event"],
            "output_file": str(output_path)
        }

    except OSError as error:
        log(
            "EEM_ERROR",
            error_type=type(error).__name__
        )

        raise HTTPException(
            status_code=500,
            detail="Event preservation failed"
        ) from error


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "application": "Lab 8 Docker Network Automation"
    }


@app.post(
    "/backup/ansible",
    dependencies=[Depends(validate_token)]
)
def ansible_backup(payload: dict):
    log("BACKUP_CALLED")

    targets = payload.get("targets", ["cat8k", "cat9k"])
    allowed = {"cat8k", "cat9k"}

    if (
        not isinstance(targets, list)
        or not targets
        or not all(
            isinstance(t, str) and t in allowed
            for t in targets
        )
    ):
        raise HTTPException(
            status_code=422,
            detail="Invalid backup targets"
        )

    targets = list(dict.fromkeys(targets))

    required = ["ANSIBLE_USER", "ANSIBLE_PASSWORD"]
    required += [f"{t.upper()}_HOST" for t in targets]

    if not all(os.getenv(v) for v in required):
        log("BACKUP_CONFIG_MISSING")
        raise HTTPException(
            status_code=503,
            detail="Device settings are missing"
        )

    backup_dir = Path("/app/data/backups")
    backup_dir.mkdir(parents=True, exist_ok=True)

    files = [
        backup_dir / f"{target}_running_config.txt"
        for target in targets
    ]

    previous = {
        p: p.stat().st_mtime_ns if p.exists() else None
        for p in files
    }

    command = [
        "ansible-playbook",
        "-i", "/app/inventories/inventory.yml",
        "/app/playbooks/backup.yml",
        "--limit", ",".join(targets)
    ]

    try:
        subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300,
            check=True,
            cwd="/app"
        )

        if not all(
            p.is_file()
            and p.stat().st_size > 0
            and p.stat().st_mtime_ns != previous[p]
            for p in files
        ):
            raise ValueError("Backup files missing or unchanged")

        log("BACKUP_OK")
        log("BACKUP_FILES_SAVED", count=len(files))

        return {
            "status": "success",
            "targets": targets,
            "files": [
                {
                    "hostname": target,
                    "path": str(path),
                    "bytes": path.stat().st_size
                }
                for target, path in zip(targets, files)
            ]
        }

    except (
        subprocess.SubprocessError,
        OSError,
        ValueError
    ) as error:
        log(
            "BACKUP_ERROR",
            error_type=type(error).__name__
        )
        raise HTTPException(
            status_code=502,
            detail="Ansible backup failed"
        ) from error
