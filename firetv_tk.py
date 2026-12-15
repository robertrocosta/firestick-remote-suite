#!/usr/bin/env python3
"""Interface gráfica nativa e leve em Tkinter para controle do Fire TV Stick."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Any, Callable

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from firetv_core import DEFAULT_APPS, DEFAULT_PORT, FireTVController, discover_devices  # noqa: E402

BG = "#080C14"
CARD = "#121826"
BTN = "#1B2438"
BTN_ACTIVE = "#0E3854"
CYAN = "#00E5FF"
ORANGE = "#FF9900"
TEXT = "#EEF6FF"
MUTED = "#8FA3BF"
GREEN = "#22C55E"
AMBER = "#F59E0B"
RED = "#FF3B5C"


class FireTVTkApp:
    """Janela principal do controle Fire TV em Tkinter."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Fire Stick Controle")
        self.root.configure(bg=BG)
        self.root.geometry("420x780")
        self.root.minsize(370, 680)

        self.ctrl = FireTVController()
        self._tasks: queue.Queue[tuple[Callable[[], Any], Callable[[Any, Exception | None], None] | None]] = queue.Queue()
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

        self._build_ui()
        self._bind_keys()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._refresh_status_async()

    def _worker_loop(self) -> None:
        while True:
            fn, cb = self._tasks.get()
            result: Any = None
            err: Exception | None = None
            try:
                result = fn()
            except Exception as exc:
                err = exc
            if cb is not None:
                self.root.after(0, lambda c=cb, r=result, e=err: c(r, e))

    def _run_async(
        self,
        fn: Callable[[], Any],
        cb: Callable[[Any, Exception | None], None] | None = None,
    ) -> None:
        self._tasks.put((fn, cb))

    def _btn(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        bg: str = BTN,
        fg: str = TEXT,
        font: tuple[str, int, str] = ("DejaVu Sans", 11, "bold"),
        padx: int = 8,
        pady: int = 8,
        width: int | None = None,
    ) -> tk.Button:
        kw: dict[str, Any] = {
            "text": text,
            "command": command,
            "bg": bg,
            "fg": fg,
            "activebackground": BTN_ACTIVE,
            "activeforeground": "#FFFFFF",
            "relief": tk.FLAT,
            "bd": 0,
            "highlightthickness": 1,
            "highlightbackground": "#263654",
            "highlightcolor": CYAN,
            "font": font,
            "padx": padx,
            "pady": pady,
            "cursor": "hand2",
        }
        if width is not None:
            kw["width"] = width
        return tk.Button(parent, **kw)

    def _build_ui(self) -> None:
        outer = tk.Frame(self.root, bg=BG, padx=12, pady=10)
        outer.pack(fill=tk.BOTH, expand=True)

        # Card de status e conexão
        conn_card = tk.Frame(outer, bg=CARD, padx=12, pady=10, highlightthickness=1, highlightbackground="#22304A")
        conn_card.pack(fill=tk.X, pady=(0, 10))

        top_status = tk.Frame(conn_card, bg=CARD)
        top_status.pack(fill=tk.X)

        self.led_canvas = tk.Canvas(top_status, width=14, height=14, bg=CARD, highlightthickness=0)
        self.led_dot = self.led_canvas.create_oval(2, 2, 12, 12, fill=RED, outline="")
        self.led_canvas.pack(side=tk.LEFT, padx=(0, 8))

        self.status_var = tk.StringVar(value="Verificando Fire Stick...")
        tk.Label(
            top_status,
            textvariable=self.status_var,
            bg=CARD,
            fg=TEXT,
            font=("DejaVu Sans", 10, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self._btn(
            top_status,
            "? ADB",
            self._show_adb_help,
            font=("DejaVu Sans", 9, "bold"),
            fg=CYAN,
            padx=8,
            pady=4,
        ).pack(side=tk.RIGHT)

        self.sub_var = tk.StringVar(value="Informe o IP ou clique em Buscar.")
        tk.Label(
            conn_card,
            textvariable=self.sub_var,
            bg=CARD,
            fg=MUTED,
            font=("DejaVu Sans", 8),
            anchor="w",
            wraplength=360,
            justify=tk.LEFT,
        ).pack(fill=tk.X, pady=(4, 8))

        ip_row = tk.Frame(conn_card, bg=CARD)
        ip_row.pack(fill=tk.X)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Fire.TCombobox",
            fieldbackground="#0B101B",
            background=BTN,
            foreground=TEXT,
            arrowcolor=CYAN,
        )

        self.ip_var = tk.StringVar(value=self.ctrl.ip)
        self.ip_combo = ttk.Combobox(
            ip_row,
            textvariable=self.ip_var,
            values=self.ctrl.config.get("history", []),
            style="Fire.TCombobox",
            font=("DejaVu Sans", 10),
        )
        self.ip_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self._btn(
            ip_row,
            "Conectar",
            self._connect_clicked,
            bg="#0284C7",
            fg="#FFFFFF",
            font=("DejaVu Sans", 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side=tk.LEFT, padx=(0, 4))

        self._btn(
            ip_row,
            "Buscar",
            self._discover_clicked,
            fg=CYAN,
            font=("DejaVu Sans", 9, "bold"),
            padx=8,
            pady=5,
        ).pack(side=tk.LEFT)

        # Corpo do Controle
        remote = tk.Frame(outer, bg=CARD, padx=14, pady=12, highlightthickness=1, highlightbackground="#22304A")
        remote.pack(fill=tk.BOTH, expand=True)

        header = tk.Frame(remote, bg=CARD)
        header.pack(fill=tk.X, pady=(0, 10))

        self._btn(
            header,
            "⏻",
            lambda: self._send_key("power"),
            fg=RED,
            font=("DejaVu Sans", 13, "bold"),
            width=4,
            pady=6,
        ).pack(side=tk.LEFT)

        tk.Label(
            header,
            text="FIRE TV REMOTE",
            bg=CARD,
            fg=ORANGE,
            font=("DejaVu Sans", 10, "bold"),
        ).pack(side=tk.LEFT, expand=True)

        self._btn(
            header,
            "🔍",
            lambda: self._send_key("search"),
            font=("DejaVu Sans", 12, "bold"),
            width=4,
            pady=6,
        ).pack(side=tk.RIGHT, padx=(4, 0))

        self._btn(
            header,
            "⚙",
            lambda: self._launch_app("settings", "Configurações"),
            font=("DejaVu Sans", 12, "bold"),
            width=4,
            pady=6,
        ).pack(side=tk.RIGHT)

        # D-Pad
        dpad = tk.Frame(remote, bg=CARD, pady=4)
        dpad.pack()

        self._btn(dpad, "▲", lambda: self._send_key("up"), font=("DejaVu Sans", 15, "bold"), width=5, pady=10).grid(row=0, column=1, padx=4, pady=4)
        self._btn(dpad, "◀", lambda: self._send_key("left"), font=("DejaVu Sans", 15, "bold"), width=5, pady=10).grid(row=1, column=0, padx=4, pady=4)
        self._btn(dpad, "OK", lambda: self._send_key("ok"), bg="#1D3354", fg="#FFFFFF", font=("DejaVu Sans", 13, "bold"), width=5, pady=12).grid(row=1, column=1, padx=4, pady=4)
        self._btn(dpad, "▶", lambda: self._send_key("right"), font=("DejaVu Sans", 15, "bold"), width=5, pady=10).grid(row=1, column=2, padx=4, pady=4)
        self._btn(dpad, "▼", lambda: self._send_key("down"), font=("DejaVu Sans", 15, "bold"), width=5, pady=10).grid(row=2, column=1, padx=4, pady=4)

        # Navegação
        nav_row = tk.Frame(remote, bg=CARD)
        nav_row.pack(fill=tk.X, pady=(10, 6))
        for col in range(3):
            nav_row.columnconfigure(col, weight=1)
        self._btn(nav_row, "↩ Voltar", lambda: self._send_key("back"), font=("DejaVu Sans", 10, "bold"), pady=9).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._btn(nav_row, "⌂ Home", lambda: self._send_key("home"), font=("DejaVu Sans", 10, "bold"), pady=9).grid(row=0, column=1, sticky="ew", padx=4)
        self._btn(nav_row, "☰ Menu", lambda: self._send_key("menu"), font=("DejaVu Sans", 10, "bold"), pady=9).grid(row=0, column=2, sticky="ew", padx=(4, 0))

        # Mídia
        media_row = tk.Frame(remote, bg=CARD)
        media_row.pack(fill=tk.X, pady=6)
        for col in range(3):
            media_row.columnconfigure(col, weight=1)
        self._btn(media_row, "⏪", lambda: self._send_key("rewind"), font=("DejaVu Sans", 12, "bold"), pady=8).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._btn(media_row, "⏯ Play/Pause", lambda: self._send_key("play_pause"), font=("DejaVu Sans", 10, "bold"), pady=8).grid(row=0, column=1, sticky="ew", padx=4)
        self._btn(media_row, "⏩", lambda: self._send_key("fast_forward"), font=("DejaVu Sans", 12, "bold"), pady=8).grid(row=0, column=2, sticky="ew", padx=(4, 0))

        # Volume
        vol_row = tk.Frame(remote, bg=CARD)
        vol_row.pack(fill=tk.X, pady=6)
        for col in range(3):
            vol_row.columnconfigure(col, weight=1)
        self._btn(vol_row, "🔉 Vol −", lambda: self._send_key("vol_down"), font=("DejaVu Sans", 10, "bold"), pady=8).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self._btn(vol_row, "🔇 Mudo", lambda: self._send_key("mute"), font=("DejaVu Sans", 10, "bold"), pady=8).grid(row=0, column=1, sticky="ew", padx=4)
        self._btn(vol_row, "🔊 Vol +", lambda: self._send_key("vol_up"), font=("DejaVu Sans", 10, "bold"), pady=8).grid(row=0, column=2, sticky="ew", padx=(4, 0))

        # Digitar texto
        tk.Label(remote, text="DIGITAR NA TV", bg=CARD, fg=MUTED, font=("DejaVu Sans", 8, "bold"), anchor="w").pack(fill=tk.X, pady=(8, 4))
        text_row = tk.Frame(remote, bg=CARD)
        text_row.pack(fill=tk.X)
        self.text_entry = tk.Entry(
            text_row,
            bg="#0B101B",
            fg=TEXT,
            insertbackground=CYAN,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground="#2B3D5F",
            highlightcolor=CYAN,
            font=("DejaVu Sans", 10),
        )
        self.text_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 6))
        self.text_entry.bind("<Return>", lambda _e: self._send_text(press_enter=True))

        self._btn(text_row, "Enviar", lambda: self._send_text(False), bg="#0284C7", fg="#FFFFFF", font=("DejaVu Sans", 9, "bold"), padx=10, pady=6).pack(side=tk.LEFT, padx=(0, 4))
        self._btn(text_row, "⌫", lambda: self._send_key("del"), font=("DejaVu Sans", 10, "bold"), padx=8, pady=6).pack(side=tk.LEFT)

        # Atalhos de apps
        apps_hdr = tk.Frame(remote, bg=CARD)
        apps_hdr.pack(fill=tk.X, pady=(10, 4))
        tk.Label(apps_hdr, text="ATALHOS DE APPS", bg=CARD, fg=MUTED, font=("DejaVu Sans", 8, "bold")).pack(side=tk.LEFT)
        self._btn(apps_hdr, "Outros apps...", self._open_packages_dialog, fg=CYAN, font=("DejaVu Sans", 8, "bold"), padx=6, pady=2).pack(side=tk.RIGHT)

        apps_grid = tk.Frame(remote, bg=CARD)
        apps_grid.pack(fill=tk.X)
        for col in range(3):
            apps_grid.columnconfigure(col, weight=1)
        for idx, app in enumerate(DEFAULT_APPS):
            r, c = divmod(idx, 3)
            self._btn(
                apps_grid,
                app["label"],
                lambda a=app: self._launch_app(a["id"], a["label"]),
                bg=app["bg"],
                fg=app["fg"],
                font=("DejaVu Sans", 9, "bold"),
                pady=9,
            ).grid(row=r, column=c, sticky="ew", padx=3, pady=3)

    def _bind_keys(self) -> None:
        key_map = {
            "<Up>": "up",
            "<Down>": "down",
            "<Left>": "left",
            "<Right>": "right",
            "<Return>": "ok",
            "<Escape>": "back",
            "<BackSpace>": "back",
            "<space>": "play_pause",
        }
        for tk_key, cmd in key_map.items():
            self.root.bind(tk_key, lambda e, c=cmd: self._on_hotkey(e, c))

    def _on_hotkey(self, event: tk.Event[Any], cmd: str) -> None:
        if event.widget in (self.text_entry, self.ip_combo):
            return
        self._send_key(cmd)

    def _apply_status(self, st: dict[str, Any]) -> None:
        if st.get("connected"):
            self.led_canvas.itemconfig(self.led_dot, fill=GREEN)
            model = st.get("model")
            self.status_var.set(f"Conectado • {model}" if model else f"Conectado • {st.get('target')}")
        elif st.get("state") == "unauthorized":
            self.led_canvas.itemconfig(self.led_dot, fill=AMBER)
            self.status_var.set("Autorize na tela da TV")
        else:
            self.led_canvas.itemconfig(self.led_dot, fill=RED)
            self.status_var.set("Desconectado" if st.get("target") else "Fire Stick não configurado")
        self.sub_var.set(st.get("message", ""))
        if st.get("ip") and not self.ip_var.get().strip():
            self.ip_var.set(st["ip"])
        hist = st.get("config", {}).get("history", [])
        if hist:
            self.ip_combo["values"] = hist

    def _refresh_status_async(self) -> None:
        self._run_async(
            self.ctrl.get_status,
            lambda res, err: self._apply_status(res) if not err and res else self.sub_var.set(str(err)),
        )

    def _connect_clicked(self) -> None:
        ip = self.ip_var.get().strip()
        self.sub_var.set(f"Conectando em {ip}:{DEFAULT_PORT}...")

        def _done(res: Any, err: Exception | None) -> None:
            if err:
                self.sub_var.set(str(err))
                return
            self._apply_status(res)

        self._run_async(lambda: self.ctrl.connect(ip=ip or None, port=DEFAULT_PORT), _done)

    def _discover_clicked(self) -> None:
        self.sub_var.set("Buscando Fire Stick na rede Wi-Fi (porta 5555)...")

        def _done(devices: Any, err: Exception | None) -> None:
            if err:
                self.sub_var.set(f"Erro na busca: {err}")
                return
            if not devices:
                self.sub_var.set("Nenhum dispositivo com ADB (5555) encontrado. Ligue a Depuração ADB na TV.")
                return
            first = devices[0]
            self.ip_combo["values"] = [d["ip"] for d in devices]
            self.ip_var.set(first["ip"])
            self._connect_clicked()

        self._run_async(lambda: discover_devices(DEFAULT_PORT), _done)

    def _send_key(self, key_name: str) -> None:
        def _done(_res: Any, err: Exception | None) -> None:
            if err:
                self.sub_var.set(str(err))
                self._refresh_status_async()

        self._run_async(lambda: self.ctrl.send_key(key_name), _done)

    def _send_text(self, press_enter: bool) -> None:
        txt = self.text_entry.get()
        if not txt:
            return
        self.text_entry.delete(0, tk.END)

        def _done(_res: Any, err: Exception | None) -> None:
            self.sub_var.set(str(err) if err else "Texto enviado para a TV.")

        self._run_async(lambda: self.ctrl.send_text(txt, press_enter=press_enter), _done)

    def _launch_app(self, app_id: str, label: str) -> None:
        self.sub_var.set(f"Abrindo {label}...")

        def _done(res: Any, err: Exception | None) -> None:
            if err:
                self.sub_var.set(str(err))
            else:
                self.sub_var.set(f"{label} aberto ({res.get('package', '')}).")

        self._run_async(lambda: self.ctrl.launch_app(app_id), _done)

    def _open_packages_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Apps instalados no Fire Stick")
        win.configure(bg=CARD)
        win.geometry("380x440")

        info = tk.Label(win, text="Carregando pacotes da TV...", bg=CARD, fg=MUTED, font=("DejaVu Sans", 9))
        info.pack(fill=tk.X, padx=10, pady=8)

        listbox = tk.Listbox(win, bg="#0B101B", fg=TEXT, selectbackground="#0284C7", font=("DejaVu Sans", 9))
        listbox.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 8))

        def _open_selected() -> None:
            sel = listbox.curselection()
            if not sel:
                return
            pkg = listbox.get(sel[0])
            self._launch_app(pkg, pkg)
            win.destroy()

        self._btn(win, "Abrir selecionado", _open_selected, bg="#0284C7", fg="#FFFFFF", pady=7).pack(fill=tk.X, padx=10, pady=(0, 10))

        def _loaded(pkgs: Any, err: Exception | None) -> None:
            if not win.winfo_exists():
                return
            if err:
                info.config(text=str(err), fg=RED)
                return
            info.config(text=f"{len(pkgs)} pacotes encontrados:", fg=CYAN)
            for p in pkgs:
                listbox.insert(tk.END, p)

        self._run_async(lambda: self.ctrl.list_installed_packages(refresh=True), _loaded)

    def _show_adb_help(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Como ativar Depuração ADB no Fire Stick")
        win.configure(bg=CARD)
        win.geometry("400x340")
        msg = (
            "Passo a passo (fazer só 1 vez na TV):\n\n"
            "1. No Fire Stick: Configurações > Meu Fire TV > Informações.\n"
            "2. Selecione o nome do Fire TV e aperte OK (botão central) 7 vezes\n"
            "   até liberar 'Opções de desenvolvedor'.\n"
            "3. Volte uma tela, abra 'Opções de desenvolvedor' e ligue\n"
            "   'Depuração ADB'.\n"
            "4. Aqui no controle, clique em 'Buscar' (ou digite o IP visto em\n"
            "   Meu Fire TV > Informações > Rede) e clique em 'Conectar'.\n"
            "5. Na TV, marque 'Sempre permitir deste computador' e dê OK."
        )
        tk.Label(
            win,
            text=msg,
            bg=CARD,
            fg=TEXT,
            justify=tk.LEFT,
            wraplength=365,
            font=("DejaVu Sans", 9),
            padx=14,
            pady=14,
        ).pack(fill=tk.BOTH, expand=True)
        self._btn(win, "Fechar", win.destroy, bg="#0284C7", fg="#FFFFFF", pady=7).pack(fill=tk.X, padx=14, pady=(0, 12))

    def _on_close(self) -> None:
        self.ctrl.close()
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    FireTVTkApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
