import os
import logging
import secrets
import json
import requests
import subprocess

from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel
from netmiko import ConnectHandler
from ncclient import manager
import xmltodict

app = FastAPI(title="Lab 8 Docker Network Automation")

DATA_DIR = Path("data")
LOG_DIR = Path("logs")

DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    filename="logs/lab8.log",
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger("lab8")

def log(marker, **fields):
    details = " ".join(
        f"{key}={value}" for key, value in fields.items()
    )
    logger.info(f"{marker} {details}".strip())

@app.on_event("startup")
def startup_event():
    log("SERVER_STARTED")


WEBHOOK_TOKEN = os.getenv("WEBHOOK_TOKEN")


def validate_token(
        x_webhook_token: str = Header(default="")
):
    if not WEBHOOK_TOKEN or not secrets.compare_digest(
        x_webhook_token, WEBHOOK_TOKEN
    ):
        log("SECURITY_VALIDATION=FAIL")
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing webhook token"
        )

    log("SECURITY_VALIDATION=OK")

# Request validation model
class WebhookRequest(BaseModel):
    message: str = "Test webhook"



# Test webhook endpoint
@app.post("/test")
def test_webhook(
    request: WebhookRequest,
    token=Depends(validate_token)
):
    log("WEBHOOK_RECEIVED=/test")

    return{
        "status": "success",
        "message": request.message
    }

# Dad Jokes webhook endpoint
@app.post("/joke")
def get_joke(token=Depends(validate_token)):
    log("WEBHOOK_RECEIVED=/joke")

    try:
        response = requests.get(
            "https://icanhazdadjoke.com/",
            headers={"Accept": "application/json"},
            timeout=10
        )

        response.raise_for_status()
        log("JOKE_API_CALLED")

        joke_data = response.json()

        with open(DATA_DIR / "joke.json", "w") as file:
            json.dump(joke_data, file, indent=4)

        log("RAW_SAVED=joke.json")


        with open(DATA_DIR / "joke.txt", "w") as file:
            file.write(joke_data["joke"])

        return {
            "status": "success",
            "joke": joke_data["joke"]
        }

    except requests.RequestException as error:
        log("JOKE_API_FAIL", error=str(error))
        raise HTTPException(
            status_code=502,
            detail="Dad Jokes API request failed"
        )

# Deck of Cards webhook endpoint
@app.post("/card/draw")
def draw_card(token=Depends(validate_token)):
    log("WEBHOOK_RECEIVED=/card/draw")

    try:
        deck_response = requests.get(
            "https://deckofcardsapi.com/api/deck/new/shuffle/",
            params={"deck_count": 1},
            timeout=10
        )

        deck_response.raise_for_status()
        deck_id = deck_response.json()["deck_id"]

        card_response = requests.get(
            f"https://deckofcardsapi.com/api/deck/{deck_id}/draw/",
            params={"count": 1},
            timeout=10
        )


        card_response.raise_for_status()
        log("CARD_API_CALLED")

        card_data = card_response.json()
        card = card_data["cards"][0]

        with open(DATA_DIR / "card.json", "w") as file:
            json.dump(card_data, file, indent=4)

        log("RAW_SAVED=card.json")

        card_summary = f'{card["value"]} of {card["suit"]}'

        with open(DATA_DIR / "card.txt", "w") as file:
            file.write(card_summary + "\n")

        return {
            "status": "success",
            "card": card_summary,
            "remaining": card_data["remaining"]
        }

    except requests.RequestException as error:
        log("CARD_API_FAIL", error=str(error))
        raise HTTPException(
            status_code=502,
            detail="Deck of Cards API request failed"
        )

#  Network device request model
class DeviceCommandRequest(BaseModel):
    command: str = "show version"


# Network device webhook endpoint
@app.post("/device/command")
def device_command(request: DeviceCommandRequest,
                    token=Depends(validate_token)):
    log("WEBHOOK_RECEIVED=/device/command")

    if request.command != "show version":
        raise HTTPException(
            status_code=400,
            detail="Only show version is allowed"
        )
    device = {
        "device_type": "cisco_ios",
        "host": os.getenv("DEVICE_HOST"),
        "username": os.getenv("DEVICE_USERNAME"),
        "password": os.getenv("DEVICE_PASSWORD"),
        "port": 22,
        "conn_timeout": 10
    }

    try:
        log("NETWORK_DEVICE_CALLED")

        with ConnectHandler(**device) as connection:
            log("CONNECT_OK: NETMIKO")
            output = connection.send_command(request.command)

        with open(DATA_DIR / "device_cmd.txt", "w") as file:
            file.write(output)

        log("RAW_SAVED=device_cmd.txt")

        return {
            "status": "success",
            "command": request.command,
            "file": "data/device_cmd.txt"
        }

    except Exception as error:
        log("CONNECT_FAIL: NETMIKO",
            error_type=type(error).__name__)


        raise HTTPException(
            status_code=502,
            detail="Network device request failed"
        )


# RESTCONF webhook endpoint
@app.post("/restconf/system")
def restconf_system(token=Depends(validate_token)):
    log("WEBHOOK_RECEIVED=/restconf/system")


    host = os.getenv("DEVICE_HOST")
    username = os.getenv("DEVICE_USERNAME")
    password = os.getenv("DEVICE_PASSWORD")

    url = f"https://{host}/restconf/data/Cisco-IOS-XE-native:native/hostname"

    headers = {
        "Accept": "application/yang-data+json"
    }

    try:
        log("RESTCONF_CALLED")

        response = requests.get(
            url,
            auth=(username, password),
            headers=headers,
            timeout=10,
            verify=False
        )

        response.raise_for_status()
        system_data = response.json()

        with open(DATA_DIR / "restconf_system.json", "w") as file:
            json.dump(system_data, file, indent=4)

        log("RAW_SAVED=restconf_system.json")

        return {
            "status": "success",
            "system": system_data,
            "file": "data/restconf_system.json"
        }

    except requests.RequestException as error:
        log("RESTCONF_FAIL", error_type=type(error).__name__)

        raise HTTPException(
            status_code=502,
            detail="RESTCONF request failed"
        )



# NETCONF webhook endpoint
@app.post("/netconf/system")
def netconf_system(token=Depends(validate_token)):
    log("WEBHOOK_RECEIVED=/netconf/system")

    try:
        log("NETCONF_CALLED")

        with manager.connect(
            host=os.getenv("DEVICE_HOST"),
            port=830,
            username=os.getenv("DEVICE_USERNAME"),
            password=os.getenv("DEVICE_PASSWORD"),
            hostkey_verify=False,
            timeout=10
        ) as connection:

            system_filter = """
            <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
                <hostname/>
            </native>
            """

            response = connection.get(
                filter=("subtree", system_filter)
            )

            xml_data = response.xml

        with open(DATA_DIR / "netconf_system.xml", "w") as file:
            file.write(xml_data)

        log("RAW_SAVED=netconf_system.xml")

        system_data = xmltodict.parse(xml_data)

        return {
            "status": "success",
            "system": system_data,
            "file": "data/netconf_system.xml"
        }

    except Exception as error:
        log("NETCONF_FAIL", error_type=type(error).__name__)

        raise HTTPException(
            status_code=502,
            detail="NETCONF request failed"
        )

# Health check endpoint
@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Ansible backup request model
class BackupRequest(BaseModel):
    targets: list[str] = ["cat8k", "cat9k"]


# Ansible backup webhook endpoint
@app.post("/backup/ansible")
def ansible_backup(
    request: BackupRequest,
    token=Depends(validate_token)
):
    allowed_targets = {"cat8k", "cat9k"}

    if not request.targets or not set(request.targets).issubset(
        allowed_targets
    ):
        raise HTTPException(
            status_code=400,
            detail="Only cat8k and cat9k are allowed"
        )

    log("BACKUP_CALLED")

    backup_dir = DATA_DIR / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)

    try:
        result = subprocess.run(
            [
                "ansible-playbook",
                "-i", "inventories/inventory.yml",
                "playbooks/backup.yml",
                "--limit", ",".join(request.targets)
            ],
            capture_output=True,
            text=True,
            timeout=300
        )

        if result.returncode != 0:
            log("BACKUP_FAIL", returncode=result.returncode)

            raise HTTPException(
                status_code=502,
                detail="Ansible backup failed"
            )

        backups = []

        for host in request.targets:
            backup_file = backup_dir / f"{host}_running_config.txt"

            if not backup_file.is_file() or backup_file.stat().st_size == 0:
                log("BACKUP_FAIL", host=host)

                raise HTTPException(
                    status_code=502,
                    detail=f"Backup file missing or empty for {host}"
                )

            backups.append({
                "hostname": host,
                "file": str(backup_file)
            })

        log("BACKUP_FILES_SAVED")

        return {
            "status": "success",
            "backups": backups
        }

    except subprocess.TimeoutExpired:
        log("BACKUP_TIMEOUT")

        raise HTTPException(
            status_code=504,
            detail="Ansible backup timed out"
        )

    except OSError:
        log("BACKUP_FAIL")

        raise HTTPException(
            status_code=500,
            detail="Unable to execute Ansible"
        )
