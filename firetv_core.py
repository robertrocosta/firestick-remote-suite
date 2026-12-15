#!/usr/bin/env python3
"""Núcleo compartilhado de controle do Amazon Fire TV Stick via ADB pela rede."""

from __future__ import annotations

import concurrent.futures
import ipaddress
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import threading
import unicodedata
from pathlib import Path
from typing import Any

DEFAULT_PORT = 5555
CONFIG_DIR = Path.home() / ".config" / "firestick-remote"
CONFIG_PATH = CONFIG_DIR / "config.json"

KEYCODES: dict[str, int] = {
    "up": 19,
    "down": 20,
    "left": 21,
    "right": 22,
    "ok": 23,
    "select": 23,
    "back": 4,
    "home": 3,
    "menu": 82,
    "play_pause": 85,
    "rewind": 89,
    "fast_forward": 90,
    "prev": 88,
    "next": 87,
    "stop": 86,
    "vol_up": 24,
    "vol_down": 25,
    "mute": 164,
    "power": 26,
    "sleep": 223,
    "wake": 224,
    "search": 84,
    "del": 67,
    "enter": 66,
}

DEFAULT_APPS: list[dict[str, Any]] = [
    {
        "id": "prime",
        "label": "Prime Video",
        "short": "Prime",
        "bg": "#00A8E1",
        "fg": "#FFFFFF",
        "packages": [
            "com.amazon.avod",
            "com.amazon.firebat",
            "com.amazon.avod.thirdpartyclient",
        ],
        "keywords": ["avod", "firebat", "primevideo"],
    },
    {
        "id": "youtube",
        "label": "YouTube",
        "short": "YouTube",
        "bg": "#FF0033",
        "fg": "#FFFFFF",
        "packages": [
            "com.amazon.firetv.youtube",
            "com.google.android.youtube.tv",
            "com.teamsmart.videomanager.tv",
        ],
        "keywords": ["youtube", "smarttube"],
    },
    {
        "id": "disney",
        "label": "Disney+",
        "short": "Disney+",
        "bg": "#113CCF",
        "fg": "#FFFFFF",
        "packages": ["com.disney.disneyplus"],
        "keywords": ["disney"],
    },
    {
        "id": "globoplay",
        "label": "Globoplay",
        "short": "Globoplay",
        "bg": "#FB0234",
        "fg": "#FFFFFF",
        "packages": ["com.globo.globotv", "com.globo.globoplay"],
        "keywords": ["globo"],
    },
    {
        "id": "skyplus",
        "label": "Sky+",
        "short": "Sky+",
        "bg": "#D9002B",
        "fg": "#FFFFFF",
        "packages": [
            "br.com.skymais",
            "com.sky.skyplus",
            "com.directv.dgo",
            "com.dtv.dgo",
        ],
        "keywords": ["skymais", "skyplus", "sky", "dgo"],
    },
]

_DEFAULT_CONFIG: dict[str, Any] = {
    "ip": "",
    "port": DEFAULT_PORT,
    "web_port": 8765,
    "resolved_apps": {},
    "history": [],
}


def find_adb() -> str:
    """Retorna o caminho do binário adb."""
    adb_path = shutil.which("adb") or "/usr/bin/adb"
    if not os.path.exists(adb_path):
        raise FileNotFoundError("Binário 'adb' não encontrado no sistema.")
    return adb_path


def validate_host(host: str) -> str:
    """Valida e normaliza endereço IP ou hostname seguro."""
    cleaned = (host or "").strip()
    if not cleaned:
        raise ValueError("Informe o IP do Fire TV Stick.")
    try:
        return str(ipaddress.ip_address(cleaned))
    except ValueError:
        if re.fullmatch(r"[A-Za-z0-9.-]{1,128}", cleaned):
            return cleaned
        raise ValueError("IP ou hostname inválido.")


def validate_port(port: int | str) -> int:
    """Valida porta TCP entre 1 e 65535."""
    try:
        value = int(port)
    except (TypeError, ValueError) as exc:
        raise ValueError("Porta inválida.") from exc
    if not (1 <= value <= 65535):
        raise ValueError("Porta fora do intervalo 1-65535.")
    return value


def load_config() -> dict[str, Any]:
    """Carrega configuração persistida com fallback seguro."""
    cfg = dict(_DEFAULT_CONFIG)
    cfg["resolved_apps"] = {}
    cfg["history"] = []
    if CONFIG_PATH.exists():
        try:
            loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, json.JSONDecodeError):
            pass
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    """Salva configuração de forma atômica em ~/.config/firestick-remote."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = CONFIG_PATH.with_suffix(".tmp")
    tmp_path.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_path, CONFIG_PATH)


def detect_local_ip() -> str:
    """Detecta o IP local da interface Wi-Fi do tablet sem enviar pacotes."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.168.1.1", 80))
        local_ip = sock.getsockname()[0]
        if local_ip and not local_ip.startswith("127."):
            return local_ip
    except OSError:
        pass
    finally:
        sock.close()
    return "192.168.1.100"


def _probe_tcp(ip: str, port: int, timeout: float = 0.35) -> bool:
    """Testa rapidamente se uma porta TCP está aberta."""
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def _parse_adb_devices(output: str) -> dict[str, dict[str, str]]:
    """Interpreta a saída de 'adb devices -l' indexada por serial (ip:porta)."""
    parsed: dict[str, dict[str, str]] = {}
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = ""
        device_name = ""
        for token in parts[2:]:
            if token.startswith("model:"):
                model = token.split(":", 1)[1]
            elif token.startswith("device:"):
                device_name = token.split(":", 1)[1]
        parsed[serial] = {
            "serial": serial,
            "state": state,
            "model": model,
            "device": device_name,
        }
    return parsed


def discover_devices(port: int = DEFAULT_PORT) -> list[dict[str, str]]:
    """Varre a sub-rede Wi-Fi local em busca de dispositivos com ADB TCP aberto."""
    port = validate_port(port)
    local_ip = detect_local_ip()
    try:
        network = ipaddress.ip_network(f"{local_ip}/24", strict=False)
    except ValueError:
        network = ipaddress.ip_network("192.168.1.0/24")

    candidates = [str(host) for host in network.hosts() if str(host) != local_ip]
    open_ips: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        futures = {pool.submit(_probe_tcp, ip, port): ip for ip in candidates}
        for fut in concurrent.futures.as_completed(futures):
            ip = futures[fut]
            try:
                if fut.result():
                    open_ips.append(ip)
            except Exception:
                pass

    open_ips.sort(key=lambda item: tuple(int(p) for p in item.split(".")))
    adb_bin = find_adb()

    # Garante visibilidade no daemon ADB apenas para os hosts que responderam na porta 5555
    for ip in open_ips:
        target = f"{ip}:{port}"
        try:
            subprocess.run(
                [adb_bin, "connect", target],
                capture_output=True,
                text=True,
                timeout=2.5,
            )
        except Exception:
            pass

    dev_map: dict[str, dict[str, str]] = {}
    try:
        res = subprocess.run(
            [adb_bin, "devices", "-l"],
            capture_output=True,
            text=True,
            timeout=3.0,
        )
        dev_map = _parse_adb_devices(res.stdout)
    except Exception:
        pass

    results: list[dict[str, str]] = []
    for ip in open_ips:
        target = f"{ip}:{port}"
        info = dev_map.get(target, {})
        state = info.get("state", "detected")
        model = info.get("model") or info.get("device") or ""
        if state == "device" and not model:
            try:
                m = subprocess.run(
                    [adb_bin, "-s", target, "shell", "getprop", "ro.product.model"],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                model = m.stdout.strip()
            except Exception:
                pass
        results.append(
            {
                "ip": ip,
                "port": str(port),
                "target": target,
                "state": state,
                "model": model or "Fire TV / Android TV",
            }
        )
    return results


class FireTVController:
    """Controlador thread-safe com sessão shell persistente para um Fire TV Stick."""

    def __init__(self) -> None:
        self.adb_bin = find_adb()
        self.config = load_config()
        self.ip: str = str(self.config.get("ip", "")).strip()
        self.port: int = int(self.config.get("port", DEFAULT_PORT) or DEFAULT_PORT)
        self._lock = threading.Lock()
        self._shell_proc: subprocess.Popen[str] | None = None
        self._shell_target: str = ""
        self._packages_cache: list[str] = []

    @property
    def target(self) -> str:
        if not self.ip:
            return ""
        return f"{self.ip}:{self.port}"

    def _close_shell_unlocked(self) -> None:
        proc = self._shell_proc
        self._shell_proc = None
        self._shell_target = ""
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def close(self) -> None:
        """Encerra a sessão shell persistente com segurança."""
        with self._lock:
            self._close_shell_unlocked()

    def set_target(self, ip: str, port: int = DEFAULT_PORT) -> str:
        """Define e salva o IP/porta do Fire TV Stick."""
        clean_ip = validate_host(ip)
        clean_port = validate_port(port)
        with self._lock:
            new_target = f"{clean_ip}:{clean_port}"
            if new_target != self.target:
                self._close_shell_unlocked()
                self._packages_cache = []
            self.ip = clean_ip
            self.port = clean_port
            self.config["ip"] = clean_ip
            self.config["port"] = clean_port
            history = [h for h in self.config.get("history", []) if h != clean_ip]
            history.insert(0, clean_ip)
            self.config["history"] = history[:6]
            save_config(self.config)
            return new_target

    def _run_adb(self, args: list[str], timeout: float = 4.0) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [self.adb_bin, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def get_status(self) -> dict[str, Any]:
        """Retorna o estado atual da conexão ADB apenas para o Fire TV configurado."""
        target = self.target
        if not target:
            return {
                "connected": False,
                "state": "unconfigured",
                "target": "",
                "ip": "",
                "port": self.port,
                "model": "",
                "message": "Informe o IP do Fire Stick ou clique em Buscar na Rede.",
                "config": self.config,
            }

        try:
            res = self._run_adb(["devices", "-l"], timeout=3.0)
            dev_map = _parse_adb_devices(res.stdout)
        except Exception as exc:
            return {
                "connected": False,
                "state": "error",
                "target": target,
                "ip": self.ip,
                "port": self.port,
                "model": "",
                "message": f"Erro ao consultar ADB: {exc}",
                "config": self.config,
            }

        info = dev_map.get(target)
        if not info:
            return {
                "connected": False,
                "state": "disconnected",
                "target": target,
                "ip": self.ip,
                "port": self.port,
                "model": "",
                "message": f"Desconectado de {target}.",
                "config": self.config,
            }

        state = info["state"]
        model = info.get("model") or info.get("device") or ""
        if state == "device":
            msg = f"Conectado a {target}" + (f" ({model})" if model else "")
        elif state == "unauthorized":
            msg = "Aguardando autorização na TV: marque 'Sempre permitir' e toque OK."
        elif state == "offline":
            msg = "Fire Stick offline ou em modo de espera."
        else:
            msg = f"Estado ADB: {state}"

        return {
            "connected": state == "device",
            "state": state,
            "target": target,
            "ip": self.ip,
            "port": self.port,
            "model": model,
            "message": msg,
            "config": self.config,
        }

    def connect(self, ip: str | None = None, port: int | None = None) -> dict[str, Any]:
        """Conecta ao Fire TV Stick na porta ADB TCP."""
        if ip is not None:
            self.set_target(ip, port if port is not None else self.port)
        elif not self.ip:
            raise ValueError("Informe o IP do Fire TV Stick antes de conectar.")

        target = self.target
        with self._lock:
            self._close_shell_unlocked()
            res = self._run_adb(["connect", target], timeout=5.0)
            combined = (res.stdout + "\n" + res.stderr).strip()

        status = self.get_status()
        if not status["connected"] and status["state"] == "disconnected" and combined:
            status["message"] = combined
        return status

    def disconnect(self) -> dict[str, Any]:
        """Desconecta apenas o alvo do Fire TV Stick (nunca o tablet)."""
        target = self.target
        with self._lock:
            self._close_shell_unlocked()
            if target:
                try:
                    self._run_adb(["disconnect", target], timeout=3.0)
                except Exception:
                    pass
        return self.get_status()

    def _ensure_shell_unlocked(self) -> subprocess.Popen[str]:
        target = self.target
        if not target:
            raise RuntimeError("Fire Stick não configurado. Informe o IP e conecte.")
        if (
            self._shell_proc is not None
            and self._shell_proc.poll() is None
            and self._shell_target == target
        ):
            return self._shell_proc

        self._close_shell_unlocked()
        dev_res = self._run_adb(["devices"], timeout=2.5)
        dev_state = _parse_adb_devices(dev_res.stdout).get(target, {}).get("state", "disconnected")
        if dev_state == "disconnected":
            try:
                self._run_adb(["connect", target], timeout=3.0)
                dev_res = self._run_adb(["devices"], timeout=2.5)
                dev_state = _parse_adb_devices(dev_res.stdout).get(target, {}).get("state", "disconnected")
            except Exception:
                pass
        if dev_state == "unauthorized":
            raise RuntimeError("Aguardando autorização na TV: marque 'Sempre permitir' e toque OK.")
        if dev_state != "device":
            raise RuntimeError(f"Fire Stick não conectado ({target}: {dev_state}). Verifique o IP e a Depuração ADB.")

        proc = subprocess.Popen(
            [self.adb_bin, "-s", target, "shell"],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        self._shell_proc = proc
        self._shell_target = target
        return proc

    def _exec_shell_fast(self, shell_cmd: str) -> None:
        """Executa linha no shell persistente; reconecta 1x se o pipe cair."""
        if not self.ip:
            raise RuntimeError("Fire Stick não configurado. Informe o IP e conecte.")
        with self._lock:
            for attempt in range(2):
                proc = self._ensure_shell_unlocked()
                try:
                    assert proc.stdin is not None
                    proc.stdin.write(shell_cmd + "\n")
                    proc.stdin.flush()
                    if proc.poll() is None:
                        return
                except (BrokenPipeError, OSError):
                    pass

                self._close_shell_unlocked()
                if attempt == 0:
                    try:
                        self._run_adb(["connect", self.target], timeout=3.0)
                    except Exception:
                        pass

        status = self.get_status()
        raise RuntimeError(status["message"])

    def _exec_shell_sync(self, args: list[str], timeout: float = 5.0) -> subprocess.CompletedProcess[str]:
        target = self.target
        if not target:
            raise RuntimeError("Fire Stick não configurado.")
        res = self._run_adb(["-s", target, "shell", *args], timeout=timeout)
        if res.returncode != 0:
            err = (res.stderr or res.stdout).strip()
            if "not found" in err or "offline" in err or "closed" in err:
                self._run_adb(["connect", target], timeout=3.0)
                res = self._run_adb(["-s", target, "shell", *args], timeout=timeout)
        return res

    def _get_wakefulness(self) -> str:
        """Consulta se o Fire Stick está acordado (Awake) ou em repouso (Asleep/Dreaming)."""
        try:
            res = self._exec_shell_sync(
                ["dumpsys power | grep -m1 mWakefulness="],
                timeout=3.0,
            )
        except Exception:
            return ""
        if res.returncode == 0 and "mWakefulness=" in res.stdout:
            return res.stdout.split("mWakefulness=", 1)[1].strip().splitlines()[0].strip()
        return ""

    def send_key(self, key_name: str, long_press: bool = False) -> dict[str, Any]:
        """Envia tecla do controle remoto via keyevent."""
        norm = (key_name or "").strip().lower()
        if norm not in KEYCODES:
            raise ValueError(f"Tecla desconhecida: {key_name}")

        # Em Fire OS com Controle de Equipamentos ativo, KEYCODE_POWER (26) e interceptado
        # para IR do controle fisico e nao suspende o Stick; alternamos SLEEP (223) / WAKEUP (224).
        if norm == "power" and not long_press:
            wake_state = self._get_wakefulness()
            if wake_state:
                going_sleep = wake_state.lower() == "awake"
                code = KEYCODES["sleep"] if going_sleep else KEYCODES["wake"]
                self._exec_shell_fast(f"input keyevent {code}")
                return {
                    "ok": True,
                    "key": norm,
                    "resolved_key": "sleep" if going_sleep else "wake",
                    "keycode": code,
                    "long_press": False,
                    "previous_state": wake_state,
                }

        code = KEYCODES[norm]
        cmd = (
            f"input keyevent --longpress {code}"
            if long_press
            else f"input keyevent {code}"
        )
        self._exec_shell_fast(cmd)
        return {"ok": True, "key": norm, "keycode": code, "long_press": long_press}

    def send_text(
        self,
        text: str,
        press_enter: bool = False,
        ascii_fold: bool = True,
    ) -> dict[str, Any]:
        """Envia texto para caixas de busca/login do Fire TV."""
        raw = text or ""
        if not raw:
            raise ValueError("Digite algum texto antes de enviar.")
        if ascii_fold:
            raw = (
                unicodedata.normalize("NFKD", raw)
                .encode("ascii", "ignore")
                .decode("ascii")
            )
        if not raw:
            raise ValueError("O texto informado não possui caracteres compatíveis.")
        # No comando 'input text', espaços viram %s; aspas isolam caracteres especiais no sh
        encoded = raw.replace("%", "%25").replace(" ", "%s")
        self._exec_shell_fast(f"input text {shlex.quote(encoded)}")
        if press_enter:
            self._exec_shell_fast(f"input keyevent {KEYCODES['enter']}")
        return {"ok": True, "sent": raw, "enter": press_enter}

    def list_installed_packages(self, refresh: bool = False) -> list[str]:
        """Lista pacotes instalados no Fire TV Stick."""
        if self._packages_cache and not refresh:
            return list(self._packages_cache)
        res = self._exec_shell_sync(["pm", "list", "packages"], timeout=6.0)
        if res.returncode != 0:
            raise RuntimeError((res.stderr or res.stdout or "Falha ao listar apps.").strip())
        pkgs = sorted(
            line.replace("package:", "", 1).strip()
            for line in res.stdout.splitlines()
            if line.startswith("package:")
        )
        self._packages_cache = pkgs
        return list(pkgs)

    def resolve_app_package(self, app_id: str) -> str:
        """Resolve o package name real de um atalho entre candidatos e pacotes da TV."""
        resolved_map = self.config.get("resolved_apps", {})
        if isinstance(resolved_map, dict) and resolved_map.get(app_id):
            cached_pkg = str(resolved_map[app_id])
            try:
                installed = set(self.list_installed_packages())
                if cached_pkg in installed:
                    return cached_pkg
            except Exception:
                return cached_pkg

        app_def = next((a for a in DEFAULT_APPS if a["id"] == app_id), None)
        if not app_def:
            return app_id

        try:
            installed_list = self.list_installed_packages(refresh=True)
            installed_set = set(installed_list)
            for candidate in app_def["packages"]:
                if candidate in installed_set:
                    self._save_resolved_app(app_id, candidate)
                    return candidate
            for kw in app_def.get("keywords", []):
                for pkg in installed_list:
                    if kw in pkg.lower():
                        self._save_resolved_app(app_id, pkg)
                        return pkg
        except Exception:
            pass
        return app_def["packages"][0]

    def _save_resolved_app(self, app_id: str, package_name: str) -> None:
        resolved_map = self.config.setdefault("resolved_apps", {})
        if isinstance(resolved_map, dict) and resolved_map.get(app_id) != package_name:
            resolved_map[app_id] = package_name
            save_config(self.config)

    def launch_app(self, app_id_or_pkg: str) -> dict[str, Any]:
        """Abre um aplicativo instalado no Fire TV Stick."""
        if app_id_or_pkg == "settings":
            res = self._exec_shell_sync(
                ["am", "start", "-a", "android.settings.SETTINGS"],
                timeout=5.0,
            )
            if res.returncode != 0:
                raise RuntimeError((res.stderr or res.stdout or "Erro ao abrir Configurações.").strip())
            return {"ok": True, "package": "settings"}

        pkg = self.resolve_app_package(app_id_or_pkg)
        if not re.fullmatch(r"[A-Za-z0-9._-]+", pkg):
            raise ValueError("Nome de pacote inválido.")

        # Fire TV / Android TV usa prioritariamente LEANBACK_LAUNCHER (ex.: Prime Video com.amazon.firebat)
        for category in (
            "android.intent.category.LEANBACK_LAUNCHER",
            "android.intent.category.LAUNCHER",
        ):
            comp = self._exec_shell_sync(
                [
                    "cmd",
                    "package",
                    "resolve-activity",
                    "-a",
                    "android.intent.action.MAIN",
                    "-c",
                    category,
                    "--brief",
                    pkg,
                ],
                timeout=5.0,
            )
            component = ""
            for line in comp.stdout.splitlines():
                line = line.strip()
                if "/" in line and pkg in line:
                    component = line
            if component:
                start_res = self._exec_shell_sync(
                    [
                        "am",
                        "start",
                        "-a",
                        "android.intent.action.MAIN",
                        "-c",
                        category,
                        "-n",
                        component,
                    ],
                    timeout=5.0,
                )
                if start_res.returncode == 0 and "Error:" not in start_res.stderr:
                    return {"ok": True, "package": pkg, "component": component}

            m_res = self._exec_shell_sync(
                ["monkey", "-p", pkg, "-c", category, "1"],
                timeout=6.0,
            )
            if m_res.returncode == 0 and "Events injected: 1" in m_res.stdout:
                return {"ok": True, "package": pkg}

        # Fallback genérico sem filtro de categoria
        comp = self._exec_shell_sync(
            ["cmd", "package", "resolve-activity", "--brief", pkg],
            timeout=5.0,
        )
        component = ""
        for line in comp.stdout.splitlines():
            line = line.strip()
            if "/" in line and pkg in line:
                component = line
        if component:
            start_res = self._exec_shell_sync(["am", "start", "-n", component], timeout=5.0)
            if start_res.returncode == 0 and "Error:" not in start_res.stderr:
                return {"ok": True, "package": pkg, "component": component}

        if app_id_or_pkg == "prime":
            pv_res = self._exec_shell_sync(
                ["am", "start", "-a", "android.intent.action.VIEW", "-p", pkg, "-d", "amzn://avod"],
                timeout=5.0,
            )
            if pv_res.returncode == 0 and "Error:" not in pv_res.stderr:
                return {"ok": True, "package": pkg, "intent": "amzn://avod"}

        detail = (comp.stderr or comp.stdout or "Aplicativo não encontrado no Fire Stick.").strip()
        raise RuntimeError(f"Não foi possível abrir {pkg}: {detail}")
