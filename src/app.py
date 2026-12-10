from fastapi import Body
from fastapi import Body
from ncclient import manager
import xmltodict
import requests
import os
import json
import secrets
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel

from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException
)

# Directory configuration
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
LOG_FILE = BASE_DIR / "logs" / "lab6.log"

DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

# Webhook security token
WEBHOOK_TOKEN = os.getenv("WEBHOOK_TOKEN", "")


# Centralized logging helper
def log(marker, **fields):
    timestamp = datetime.now(timezone.utc).isoformat()
    message = f"{timestamp} [{marker}]"

    if fields:
        message += " " + json.dumps(fields)

    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(message + "\n")

    print(message, flush=True)


# Validate webhook token
def validate_token(
    x_webhook_token: str | None = Header(default=None, alias="X-Webhook-Token")
):
    if (
        not WEBHOOK_TOKEN
        or not x_webhook_token
        or not secrets.compare_digest(
            x_webhook_token, WEBHOOK_TOKEN
        )
    ):
        log("SECURITY_VALIDATION=FAIL")

        raise HTTPException(
            status_code=401,
            detail="Invalid or missing webhook token"
        )

    log("SECURITY_VALIDATION=OK")


# Server startup logging
@asynccontextmanager
async def lifespan(app: FastAPI):
    log("SERVER_STARTED")
    yield


# Initialize FastAPI
app = FastAPI(
    title="Lab 6 - Reverse APIs and Event-Driven Automation",
    version="1.0.0",
    lifespan=lifespan
)


# Pydantic request model
class WebhookPayload(BaseModel):
    message: str = "Webhook test"


# Health check endpoint
@app.get("/")
def health_check():
    return {"status": "running"}


# Protected POST endpoint
@app.post("/test", dependencies=[Depends(validate_token)])
def test_webhook(payload: WebhookPayload):
    log("WEBHOOK_RECEIVED=/test")

    return {
        "status": "success",
        "message": payload.message
    }

# Endpoint 1 - Dad Jokes API
@app.post("/joke", dependencies=[Depends(validate_token)])
def get_dad_joke():
    log("WEBHOOK_RECEIVED=/joke")

    try:
        log("JOKE_API_CALLED")

        response = requests.get(
            "https://icanhazdadjoke.com/",
            headers={
                "Accept": "application/json",
                "User-Agent": "Lab6-Network-Automation"
            },
            timeout=15
        )

        response.raise_for_status()
        joke_data = response.json()

        # Save raw JSON
        json_path = DATA_DIR / "joke.json"

        json_path.write_text(
            json.dumps(joke_data, indent=4),
            encoding="utf-8"
        )

        log("RAW_SAVED=joke.json")

        # Save joke as plain text
        text_path = DATA_DIR / "joke.txt"

        text_path.write_text(
            joke_data["joke"] + "\n",
            encoding="utf-8"
        )

        log("TEXT_SAVED=joke.txt")

        return joke_data

    except (requests.RequestException, ValueError, KeyError) as error:
        log("JOKE_API_ERROR", error=str(error))

        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve dad joke"
        )

# Endpoint 2 - Deck of Cards API
@app.post("/card/draw", dependencies=[Depends(validate_token)])
def draw_card():
    log("WEBHOOK_RECEIVED=/card/draw")

    try:
        log("CARD_API_CALLED")

        # Create a new shuffled deck
        deck_response = requests.get(
            "https://deckofcardsapi.com/api/deck/new/shuffle/",
            params={"deck_count": 1},
            timeout=15
        )

        deck_response.raise_for_status()
        deck_data = deck_response.json()

        if not deck_data.get("success"):
            raise ValueError("Deck creation failed")

        deck_id = deck_data["deck_id"]

        # Draw one card
        card_response = requests.get(
            f"https://deckofcardsapi.com/api/deck/{deck_id}/draw/",
            params={"count": 1},
            timeout=15
        )

        card_response.raise_for_status()
        card_data = card_response.json()

        if not card_data.get("success"):
            raise ValueError("Card draw failed")

        card = card_data["cards"][0]

        # Save raw JSON
        json_path = DATA_DIR / "card.json"

        json_path.write_text(
            json.dumps(card_data, indent=4),
            encoding="utf-8"
        )

        log("RAW_SAVED=card.json")

        # Save card summary as text
        text_path = DATA_DIR / "card.txt"

        text_path.write_text(
            f"Deck ID: {deck_id}\n"
            f"Card: {card['value']} of {card['suit']}\n"
            f"Card Code: {card['code']}\n"
            f"Remaining Cards: {card_data['remaining']}\n",
            encoding="utf-8"
        )

        log("TEXT_SAVED=card.txt")

        # Return JSON summary
        return {
            "status": "success",
            "deck_id": deck_id,
            "value": card["value"],
            "suit": card["suit"],
            "code": card["code"],
            "image": card["image"],
            "remaining": card_data["remaining"]
        }

    except (requests.RequestException, ValueError,
            KeyError, IndexError) as error:

        log("CARD_API_ERROR", error=str(error))

        raise HTTPException(
            status_code=502,
            detail="Unable to draw card"
        )

# Endpoint 3 - Netmiko Network Device

class DeviceCommandPayload(BaseModel):
    command: str = "show version"


@app.post(
    "/device/command",
    dependencies=[Depends(validate_token)]
)
def device_command(payload: DeviceCommandPayload):

    log("WEBHOOK_RECEIVED=/device/command")

    # Allow approved read-only commands
    allowed_commands = [
        "show version",
        "show ip interface brief",
        "show inventory",
        "show interfaces"
    ]

    if payload.command not in allowed_commands:
        raise HTTPException(
            status_code=400,
            detail="Command not allowed"
        )

    device = {
    "device_type": "cisco_ios",
    "host": os.getenv("DEVICE_HOST"),
    "username": os.getenv("DEVICE_USERNAME"),
    "password": os.getenv("DEVICE_PASSWORD"),
    "port": int(os.getenv("DEVICE_PORT", "22")),
    "conn_timeout": 30,
    "auth_timeout": 30,
    "banner_timeout": 30,
    "use_keys": False,
    "allow_agent": False
    }

    if not all([
        device["host"],
        device["username"],
        device["password"]
    ]):
        raise HTTPException(
            status_code=500,
            detail="Missing device credentials"
        )

    try:
        log(
            "NETWORK_DEVICE_CALLED",
            host=device["host"],
            command=payload.command
        )

        # Connect to Cisco device
        with ConnectHandler(**device) as connection:

            log("CONNECT_OK: NETMIKO")

            output = connection.send_command(
                payload.command,
                read_timeout=30
            )

        # Save command output
        output_path = DATA_DIR / "device_cmd.txt"

        output_path.write_text(
            output + "\n",
            encoding="utf-8"
        )

        log("RAW_SAVED=device_cmd.txt")

        return {
            "status": "success",
            "device": device["host"],
            "command": payload.command,
            "file": "data/device_cmd.txt",
            "output_preview": output[:300]
        }

    except (
        NetmikoAuthenticationException,
        NetmikoTimeoutException
    ) as error:

        log(
            "NETWORK_DEVICE_ERROR",
            error_type=type(error).__name__,
            error=str(error)
        )

        raise HTTPException(
            status_code=502,
            detail="Unable to connect to network device"
        )

    except Exception as error:

        log(
            "NETWORK_DEVICE_ERROR",
            error_type=type(error).__name__,
            error=str(error)
        )

        raise HTTPException(
            status_code=502,
            detail="Network device command failed"
        )

# Endpoint 4 - RESTCONF System Information

@app.post(
    "/restconf/system",
    dependencies=[Depends(validate_token)]
)
def restconf_system():

    log("WEBHOOK_RECEIVED=/restconf/system")

    host = os.getenv("DEVICE_HOST")
    username = os.getenv("DEVICE_USERNAME")
    password = os.getenv("DEVICE_PASSWORD")
    port = os.getenv("RESTCONF_PORT", "443")

    if not all([host, username, password]):
        raise HTTPException(
            status_code=500,
            detail="Missing device credentials"
        )

    url = (
        f"https://{host}:{port}"
        "/restconf/data/Cisco-IOS-XE-native:native/hostname"
    )

    headers = {
        "Accept": "application/yang-data+json"
    }

    try:
        log("RESTCONF_CALLED", host=host, url=url)

        response = requests.get(
            url,
            headers=headers,
            auth=(username, password),
            verify=os.getenv("RESTCONF_VERIFY", "true").lower() != "false",
            timeout=30
        )

        response.raise_for_status()

        system_data = response.json()

        # Save raw JSON response
        output_path = DATA_DIR / "restconf_system.json"

        output_path.write_text(
            response.text,
            encoding="utf-8"
        )

        log("RAW_SAVED=restconf_system.json")

        return {
            "status": "success",
            "device": host,
            "protocol": "RESTCONF",
            "http_status": response.status_code,
            "file": "data/restconf_system.json",
            "system": system_data
        }

    except (requests.RequestException, ValueError) as error:

        log(
            "RESTCONF_ERROR",
            error_type=type(error).__name__,
            error=str(error)
        )

        raise HTTPException(
            status_code=502,
            detail="Could not read sandbox RESTCONF data"
        )

# Endpoint 5 - NETCONF System Information

@app.post(
    "/netconf/system",
    dependencies=[Depends(validate_token)]
)
def netconf_system():

    log("WEBHOOK_RECEIVED=/netconf/system")

    host = os.getenv("DEVICE_HOST")
    username = os.getenv("DEVICE_USERNAME")
    password = os.getenv("DEVICE_PASSWORD")
    port = int(os.getenv("NETCONF_PORT", "830"))

    if not all([host, username, password]):
        raise HTTPException(
            status_code=500,
            detail="Missing device credentials"
        )

    # NETCONF subtree filter
    netconf_filter = """
    <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
        <hostname/>
    </native>
    """

    try:
        log("NETCONF_CALLED", host=host, port=port)

        with manager.connect(
            host=host,
            port=port,
            username=username,
            password=password,
            hostkey_verify=True,
            device_params={"name": "iosxe"},
            allow_agent=False,
            look_for_keys=False,
            timeout=30
        ) as connection:

            log("CONNECT_OK: NETCONF")

            response = connection.get(
                filter=("subtree", netconf_filter)
            )

            raw_xml = response.xml

        # Save raw XML response
        output_path = DATA_DIR / "netconf_system.xml"

        output_path.write_text(
            raw_xml,
            encoding="utf-8"
        )

        log("RAW_SAVED=netconf_system.xml")

        # Convert XML to JSON-compatible dictionary
        parsed_data = xmltodict.parse(raw_xml)

        return {
            "status": "success",
            "device": host,
            "protocol": "NETCONF",
            "port": port,
            "file": "data/netconf_system.xml",
            "system": parsed_data
        }

    except Exception as error:

        log(
            "NETCONF_ERROR",
            error_type=type(error).__name__,
            error=str(error)
        )

        raise HTTPException(
            status_code=502,
            detail="Could not read sandbox NETCONF data"
        )

# EEM Interface Down Webhook

@app.post(
    "/interface/down",
    dependencies=[Depends(validate_token)]
)
def interface_down():

    log("WEBHOOK_RECEIVED=/interface/down")
    log("INTERFACE_DOWN_EVENT")

    return {
        "status": "success",
        "event": "interface_down",
        "message": "EEM notification received"
    }

import os
import secrets
import subprocess
from pathlib import Path
from fastapi import Header, HTTPException

LAB8_ROOT = Path(__file__).resolve().parent.parent
BACKUP_DIR = LAB8_ROOT / "data" / "backups"
LAB8_LOG = LAB8_ROOT / "logs" / "lab8.log"

BACKUP_DIR.mkdir(parents=True, exist_ok=True)
LAB8_LOG.parent.mkdir(parents=True, exist_ok=True)


def lab8_log(message):
    with LAB8_LOG.open("a") as log:
        log.write(f"[{message}]\n")




@app.post("/backup/ansible")
def backup_ansible(
    payload: dict = Body(default_factory=dict),
    x_webhook_token: str = Header(default="")
):
    token = os.getenv("WEBHOOK_TOKEN")

    if not token:
        raise HTTPException(
            status_code=503,
            detail="Webhook token not configured"
        )

    if not secrets.compare_digest(x_webhook_token, token):
        raise HTTPException(
            status_code=401,
            detail="Invalid webhook token"
        )

    targets = payload.get("targets", ["cat8k", "cat9k"])

    if (
        not isinstance(targets, list)
        or not targets
        or any(t not in ["cat8k", "cat9k"] for t in targets)
    ):
        raise HTTPException(
            status_code=400,
            detail="Targets must contain cat8k or cat9k"
        )

    targets = list(dict.fromkeys(targets))

    lab8_log("BACKUP_CALLED")

    try:
        subprocess.run(
            [
                "ansible-playbook",
                "-i", "inventories/inventory.yml",
                "playbooks/backup.yml",
                "--limit", ",".join(targets)
            ],
            cwd=LAB8_ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=300
        )

    except subprocess.CalledProcessError:
        lab8_log("BACKUP_ERROR")
        raise HTTPException(
            status_code=502,
            detail="Ansible playbook failed"
        )

    except subprocess.TimeoutExpired:
        lab8_log("BACKUP_TIMEOUT")
        raise HTTPException(
            status_code=504,
            detail="Ansible backup timed out"
        )

    backups = []

    for hostname in targets:
        file = BACKUP_DIR / f"{hostname}.cfg"

        if not file.is_file() or file.stat().st_size == 0:
            raise HTTPException(
                status_code=502,
                detail=f"Missing backup for {hostname}"
            )

        backups.append({
            "hostname": hostname,
            "file_path": f"data/backups/{hostname}.cfg"
        })

    lab8_log("BACKUP_FILES_SAVED")

    return {
        "status": "success",
        "targets": targets,
        "backups": backups
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}