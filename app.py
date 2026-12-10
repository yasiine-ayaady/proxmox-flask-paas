from __future__ import annotations

import ipaddress
import json
import os
import re
import shutil
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
WORKSPACES_DIR = DATA_DIR / "workspaces"
DEPLOYMENTS_FILE = DATA_DIR / "deployments.json"
TERRAFORM_DIR = BASE_DIR / "terraform"
SCRIPTS_DIR = BASE_DIR / "scripts"

STATE_LOCK = threading.RLock()
WORKER = threading.Thread
app = Flask(__name__)

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
BRANCH_PATTERN = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
ENTRYPOINT_PATTERN = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*\.)*[A-Za-z_][A-Za-z0-9_]*:[A-Za-z_][A-Za-z0-9_]*$"
)
RESERVED_STATUSES = {"queued", "provisioning", "online", "failed", "deleting"}


def project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return (path if path.is_absolute() else BASE_DIR / path).resolve()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_deployments() -> list[dict]:
    if not DEPLOYMENTS_FILE.exists():
        return []
    try:
        return json.loads(DEPLOYMENTS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def write_deployments(items: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = DEPLOYMENTS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(items, indent=2), encoding="utf-8")
    temporary.replace(DEPLOYMENTS_FILE)


def update_deployment(deployment_id: str, **changes) -> dict | None:
    with STATE_LOCK:
        items = read_deployments()
        for item in items:
            if item["id"] == deployment_id:
                item.update(changes)
                item["updated_at"] = now()
                write_deployments(items)
                return item
    return None


def get_deployment(deployment_id: str) -> dict | None:
    with STATE_LOCK:
        return next(
            (item for item in read_deployments() if item["id"] == deployment_id),
            None,
        )


def pool_configuration() -> tuple[ipaddress.IPv4Network, ipaddress.IPv4Address,
                                   ipaddress.IPv4Address, ipaddress.IPv4Address,
                                   set[ipaddress.IPv4Address]]:
    network = ipaddress.ip_network(
        os.getenv("PAAS_NETWORK_CIDR", "192.0.2.0/24"), strict=False
    )
    if not isinstance(network, ipaddress.IPv4Network):
        raise ValueError("Le pool doit utiliser IPv4.")

    start_value = os.getenv("PAAS_IP_POOL_START", "").strip()
    end_value = os.getenv("PAAS_IP_POOL_END", "").strip()
    if not start_value or not end_value:
        raise ValueError("La plage IP de déploiement doit être renseignée dans .env.")
    start = ipaddress.ip_address(start_value)
    end = ipaddress.ip_address(end_value)
    gateway = ipaddress.ip_address(os.getenv("PAAS_GATEWAY", "192.0.2.1"))
    if not all(isinstance(value, ipaddress.IPv4Address) for value in (start, end, gateway)):
        raise ValueError("Le pool et la passerelle doivent utiliser IPv4.")
    if start not in network or end not in network or gateway not in network:
        raise ValueError("Les adresses doivent appartenir au reseau configure.")
    if int(start) > int(end):
        raise ValueError("Le debut du pool doit preceder sa fin.")
    reserved = {
        ipaddress.ip_address(value.strip())
        for value in os.getenv(
            "PAAS_RESERVED_IPS",
            "192.0.2.10,192.0.2.20",
        ).split(",")
        if value.strip()
    }
    reserved.add(gateway)
    return network, start, end, gateway, reserved


def configuration_errors() -> list[str]:
    errors = []
    if not os.getenv("TF_VAR_api_token") and not os.getenv("PROXMOX_API_TOKEN"):
        errors.append("Le jeton Proxmox doit etre fourni dans TF_VAR_api_token.")

    for label, variable in (
        ("cle publique SSH", "SSH_PUBLIC_KEY_PATH"),
        ("cle privee SSH", "SSH_PRIVATE_KEY_PATH"),
    ):
        value = os.getenv(variable, "").strip()
        if not value:
            errors.append(f"Le chemin de la {label} manque dans .env.")
        elif not project_path(value).is_file():
            errors.append(f"Le fichier indique pour la {label} est introuvable.")

    try:
        pool_configuration()
    except ValueError as error:
        errors.append(str(error))
    return errors


def allocate_ip(items: list[dict]) -> str:
    network, start, end, _gateway, reserved = pool_configuration()
    in_use = {
        ipaddress.ip_address(item["ip"])
        for item in items
        if item.get("status") in RESERVED_STATUSES and item.get("ip")
    }
    for number in range(int(start), int(end) + 1):
        candidate = ipaddress.ip_address(number)
        if candidate in network and candidate not in reserved and candidate not in in_use:
            return str(candidate)
    raise ValueError("Aucune adresse IP libre dans le pool configure.")


def validate_repository(value: str) -> bool:
    parsed = urlsplit(value)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        return False
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        return False
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) != 2:
        return False
    repository = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    return bool(
        re.fullmatch(r"[A-Za-z0-9_.-]+", parts[0])
        and re.fullmatch(r"[A-Za-z0-9_.-]+", repository)
    )


def public_deployment(item: dict) -> dict:
    return {
        key: item.get(key)
        for key in (
            "id", "name", "framework", "repository_url", "branch", "ip",
            "url", "status", "created_at", "updated_at", "vm_id", "error",
        )
    }


def append_log(deployment_id: str, text: str) -> None:
    log_path = WORKSPACES_DIR / deployment_id / "deployment.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as stream:
        stream.write(text.rstrip() + "\n")


def run_terraform(command: list[str], directory: Path, log_path: Path,
                  environment: dict[str, str]) -> None:
    with log_path.open("a", encoding="utf-8") as log:
        log.write("$ " + " ".join(command) + "\n")
        process = subprocess.Popen(
            command,
            cwd=directory,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        for line in process.stdout:
            log.write(line)
            log.flush()
        return_code = process.wait()
    if return_code != 0:
        raise RuntimeError(f"Terraform a termine avec le code {return_code}.")


def prepare_workspace(item: dict) -> tuple[Path, Path]:
    workspace = WORKSPACES_DIR / item["id"]
    terraform_workspace = workspace / "terraform"
    workspace.mkdir(parents=True, exist_ok=True)
    shutil.copytree(TERRAFORM_DIR, terraform_workspace, dirs_exist_ok=True)
    (workspace / "scripts").mkdir(exist_ok=True)
    shutil.copy2(SCRIPTS_DIR / "deploy_flask.sh", workspace / "scripts" / "deploy_flask.sh")

    public_key_path = project_path(os.environ["SSH_PUBLIC_KEY_PATH"])
    private_key_path = project_path(os.environ["SSH_PRIVATE_KEY_PATH"])
    public_key = public_key_path.read_text(encoding="utf-8").strip()
    network, _start, _end, gateway, _reserved = pool_configuration()
    variables = {
        "proxmox_endpoint": os.getenv(
            "PROXMOX_ENDPOINT", "https://192.0.2.10:8006/"
        ),
        "node_name": os.getenv("PROXMOX_NODE", "pve"),
        "template_vm_id": int(os.getenv("PROXMOX_TEMPLATE_ID", "106")),
        "datastore_id": os.getenv("PROXMOX_DATASTORE", "zfs-tp"),
        "bridge": os.getenv("PROXMOX_BRIDGE", "vmbr0"),
        "vm_name": "paas-" + item["name"],
        "vm_ip": item["ip"],
        "vm_ip_cidr": f'{item["ip"]}/{network.prefixlen}',
        "gateway": str(gateway),
        "ssh_public_key": public_key,
        "ssh_private_key_path": str(private_key_path),
        "app_name": item["name"],
        "repository_url": item["repository_url"],
        "branch": item["branch"],
        "entrypoint": item["entrypoint"],
    }
    (terraform_workspace / "terraform.tfvars.json").write_text(
        json.dumps(variables, indent=2), encoding="utf-8"
    )
    return workspace, terraform_workspace


def terraform_environment() -> dict[str, str]:
    environment = dict(os.environ)
    api_token = os.getenv("TF_VAR_api_token") or os.getenv("PROXMOX_API_TOKEN")
    for key in tuple(environment):
        if key.upper() == "TF_VAR_API_TOKEN":
            del environment[key]
    if api_token:
        environment["TF_VAR_api_token"] = api_token
    environment["TF_INPUT"] = "0"
    environment["TF_IN_AUTOMATION"] = "1"
    return environment


def provision(deployment_id: str) -> None:
    item = get_deployment(deployment_id)
    if item is None:
        return
    update_deployment(deployment_id, status="provisioning", error=None)
    try:
        workspace, terraform_workspace = prepare_workspace(item)
        log_path = workspace / "deployment.log"
        environment = terraform_environment()
        run_terraform(["terraform", "init", "-input=false"], terraform_workspace,
                      log_path, environment)
        run_terraform(
            ["terraform", "apply", "-auto-approve", "-input=false",
             "-var-file=terraform.tfvars.json"],
            terraform_workspace,
            log_path,
            environment,
        )
        vm_id = subprocess.run(
            ["terraform", "output", "-raw", "vm_id"],
            cwd=terraform_workspace,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        update_deployment(
            deployment_id,
            status="online",
            vm_id=vm_id.stdout.strip() if vm_id.returncode == 0 else None,
            url=f'http://{item["ip"]}',
        )
        append_log(deployment_id, f'Application accessible a http://{item["ip"]}')
    except Exception as error:
        append_log(deployment_id, f"Erreur: {error}")
        update_deployment(deployment_id, status="failed", error=str(error))


def destroy(deployment_id: str) -> None:
    item = get_deployment(deployment_id)
    if item is None:
        return
    workspace = WORKSPACES_DIR / deployment_id
    terraform_workspace = workspace / "terraform"
    log_path = workspace / "deployment.log"
    state_file = terraform_workspace / "terraform.tfstate"
    if not state_file.exists():
        update_deployment(deployment_id, status="deleted", error=None)
        append_log(deployment_id, "Aucun etat Terraform a detruire.")
        return
    try:
        run_terraform(
            ["terraform", "destroy", "-auto-approve", "-input=false",
             "-var-file=terraform.tfvars.json"],
            terraform_workspace,
            log_path,
            terraform_environment(),
        )
        update_deployment(deployment_id, status="deleted", error=None)
        append_log(deployment_id, "Infrastructure supprimee.")
    except Exception as error:
        append_log(deployment_id, f"Erreur de suppression: {error}")
        update_deployment(deployment_id, status="failed", error=str(error))


@app.get("/")
def index():
    return render_template(
        "index.html",
        configuration_errors=configuration_errors(),
        target_endpoint=urlsplit(os.getenv("PROXMOX_ENDPOINT", "https://192.0.2.10:8006/")).netloc,
        target_node=os.getenv("PROXMOX_NODE", "pve"),
        template_id=os.getenv("PROXMOX_TEMPLATE_ID", "106"),
        datastore=os.getenv("PROXMOX_DATASTORE", "zfs-tp"),
    )


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.get("/api/deployments")
def list_deployments():
    with STATE_LOCK:
        items = sorted(read_deployments(), key=lambda item: item["created_at"], reverse=True)
    return jsonify([public_deployment(item) for item in items])


@app.post("/api/deploy")
def create_deployment():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip().lower()
    repository_url = str(payload.get("repository_url", "")).strip()
    branch = str(payload.get("branch", "main")).strip()
    entrypoint = str(payload.get("entrypoint", "app:app")).strip()
    framework = str(payload.get("framework", "flask")).strip().lower()

    errors = configuration_errors()
    if errors:
        return jsonify({"error": "Configuration incomplete.", "details": errors}), 503
    if not NAME_PATTERN.fullmatch(name):
        return jsonify({"error": "Nom invalide : utiliser 2 a 31 caracteres minuscules, chiffres ou tirets."}), 400
    if framework != "flask":
        return jsonify({"error": "Cette premiere tranche accepte Flask."}), 400
    if not validate_repository(repository_url):
        return jsonify({"error": "Fournir une URL HTTPS vers un depot GitHub public."}), 400
    if not BRANCH_PATTERN.fullmatch(branch) or ".." in branch:
        return jsonify({"error": "Nom de branche invalide."}), 400
    if not ENTRYPOINT_PATTERN.fullmatch(entrypoint):
        return jsonify({"error": "Point d'entree attendu, par exemple app:app."}), 400

    deployment_id = uuid.uuid4().hex
    with STATE_LOCK:
        items = read_deployments()
        try:
            address = allocate_ip(items)
        except ValueError as error:
            return jsonify({"error": str(error)}), 409
        item = {
            "id": deployment_id,
            "name": name,
            "framework": framework,
            "repository_url": repository_url,
            "branch": branch,
            "entrypoint": entrypoint,
            "ip": address,
            "url": None,
            "vm_id": None,
            "status": "queued",
            "error": None,
            "created_at": now(),
            "updated_at": now(),
        }
        items.append(item)
        write_deployments(items)

    thread = threading.Thread(target=provision, args=(deployment_id,), daemon=True)
    thread.start()
    return jsonify(public_deployment(item)), 202


@app.get("/api/deployments/<deployment_id>")
def deployment_details(deployment_id: str):
    item = get_deployment(deployment_id)
    if item is None:
        return jsonify({"error": "Deploiement introuvable."}), 404
    return jsonify(public_deployment(item))


@app.get("/api/deployments/<deployment_id>/logs")
def deployment_logs(deployment_id: str):
    if get_deployment(deployment_id) is None:
        return jsonify({"error": "Deploiement introuvable."}), 404
    log_path = WORKSPACES_DIR / deployment_id / "deployment.log"
    if not log_path.exists():
        return jsonify({"logs": ""})
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    return jsonify({"logs": "\n".join(lines[-200:])})


@app.delete("/api/deployments/<deployment_id>")
def delete_deployment(deployment_id: str):
    item = get_deployment(deployment_id)
    if item is None:
        return jsonify({"error": "Deploiement introuvable."}), 404
    if item["status"] in {"queued", "provisioning", "deleting"}:
        return jsonify({"error": "Attendre la fin de l'operation en cours."}), 409
    update_deployment(deployment_id, status="deleting", error=None)
    threading.Thread(target=destroy, args=(deployment_id,), daemon=True).start()
    return jsonify({"status": "deleting"}), 202


if __name__ == "__main__":
    host = os.getenv("PAAS_HOST", "127.0.0.1")
    port = int(os.getenv("PAAS_PORT", "5000"))
    app.run(host=host, port=port, debug=False)
