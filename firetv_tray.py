#!/usr/bin/env python3
"""Software residente na barra superior do XFCE com popover GTK3 para o Fire TV Stick."""

from __future__ import annotations

import os
import signal
import socket
import sys
import threading
import warnings
from pathlib import Path
from typing import Any, Callable

warnings.filterwarnings("ignore", category=DeprecationWarning)

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from firetv_core import DEFAULT_APPS, DEFAULT_PORT, FireTVController, discover_devices  # noqa: E402

ICON_SVG = Path(__file__).resolve().parent / "assets" / "app-firestick.svg"
SOCK_PATH = Path.home() / ".config" / "firestick-remote" / "tray.sock"

CSS = b"""
window.fire-popover {
    background-color: #080C14;
    color: #EEF6FF;
}
.fire-shell {
    background-color: #101726;
    border: 1px solid #00E5FF;
    border-radius: 14px;
    padding: 12px;
}
.hdr-title {
    color: #FF9900;
    font-weight: 700;
    font-size: 13px;
}
.status-sub {
    color: #8FA3BF;
    font-size: 11px;
}
.sec-label {
    color: #8FA3BF;
    font-weight: 700;
    font-size: 10px;
}
.drawer {
    background-color: #0B111E;
    border: 1px solid #22324F;
    border-radius: 10px;
    padding: 9px;
}
button.rbtn {
    background-image: none;
    background-color: #1B2438;
    color: #EEF6FF;
    border: 1px solid #2A3A59;
    border-radius: 9px;
    padding: 7px 8px;
    font-weight: 700;
    font-size: 12px;
    box-shadow: none;
}
button.rbtn:hover {
    background-color: #243350;
    border-color: #00E5FF;
}
button.rbtn:active {
    background-color: #0E3854;
}
button.dpad-ok {
    background-image: none;
    background-color: #183454;
    color: #FFFFFF;
    border: 1px solid #00E5FF;
    border-radius: 11px;
    font-weight: 700;
    font-size: 13px;
    box-shadow: none;
}
button.dpad-ok:hover {
    background-color: #0E4D74;
}
button.power-btn {
    background-image: none;
    background-color: #2A1420;
    color: #FF5573;
    border: 1px solid #6E2336;
    border-radius: 9px;
    padding: 5px 9px;
    font-weight: 700;
    box-shadow: none;
}
button.power-btn:hover {
    background-color: #461A2C;
    border-color: #FF3B5C;
}
button.cyan-btn {
    background-image: none;
    background-color: #0284C7;
    color: #FFFFFF;
    border: 1px solid #38BDF8;
    border-radius: 8px;
    padding: 6px 10px;
    font-weight: 700;
    font-size: 11px;
    box-shadow: none;
}
button.cyan-btn:hover {
    background-color: #0369A1;
}
button.app-prime { background-image: none; background-color: #00A8E1; color: #FFFFFF; border: none; border-radius: 8px; padding: 8px 6px; font-weight: 700; font-size: 11px; box-shadow: none; }
button.app-youtube { background-image: none; background-color: #D90429; color: #FFFFFF; border: none; border-radius: 8px; padding: 8px 6px; font-weight: 700; font-size: 11px; box-shadow: none; }
button.app-disney { background-image: none; background-color: #113CCF; color: #FFFFFF; border: none; border-radius: 8px; padding: 8px 6px; font-weight: 700; font-size: 11px; box-shadow: none; }
button.app-globoplay { background-image: none; background-color: #E10531; color: #FFFFFF; border: none; border-radius: 8px; padding: 8px 6px; font-weight: 700; font-size: 11px; box-shadow: none; }
button.app-skyplus { background-image: none; background-color: #B80025; color: #FFFFFF; border: none; border-radius: 8px; padding: 8px 6px; font-weight: 700; font-size: 11px; box-shadow: none; }
button.app-prime:hover, button.app-youtube:hover, button.app-disney:hover, button.app-globoplay:hover, button.app-skyplus:hover {
    opacity: 0.9;
}
entry.dark-entry {
    background-image: none;
    background-color: #070B12;
    color: #EEF6FF;
    border: 1px solid #2A3A59;
    border-radius: 8px;
    padding: 6px 8px;
    caret-color: #00E5FF;
}
entry.dark-entry:focus {
    border-color: #00E5FF;
}
list.pkg-list {
    background-color: #070B12;
    color: #EEF6FF;
}
list.pkg-list row {
    padding: 5px 8px;
}
list.pkg-list row:selected {
    background-color: #0E3854;
    color: #00E5FF;
}
.toast-msg {
    color: #00E5FF;
    font-size: 11px;
    font-weight: 700;
}
.toast-err {
    color: #FF5573;
    font-size: 11px;
    font-weight: 700;
}
"""


def _send_ipc(command: str) -> bool:
    if not SOCK_PATH.exists():
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(0.8)
            client.connect(str(SOCK_PATH))
            client.sendall(command.encode("utf-8"))
        return True
    except OSError:
        try:
            SOCK_PATH.unlink(missing_ok=True)
        except OSError:
            pass
        return False


class FireTVTrayPopover:
    """Ícone residente na barra superior com janela popover interativa em GTK3."""

    def __init__(self) -> None:
        self.ctrl = FireTVController()
        self._last_show_us = 0
        self._all_packages: list[str] = []
        self._sock: socket.socket | None = None

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

        self._create_tray_icon()
        self._create_popover_window()
        self._start_ipc_listener()
        self._refresh_status_async()
        GLib.timeout_add_seconds(15, self._periodic_status_tick)

    def _load_tray_pixbuf(self, size: int = 28) -> GdkPixbuf.Pixbuf | None:
        if ICON_SVG.exists():
            try:
                return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(ICON_SVG), size, size, True)
            except Exception:
                return None
        return None

    def _create_tray_icon(self) -> None:
        self.tray = Gtk.StatusIcon()
        pb = self._load_tray_pixbuf(28)
        if pb is not None:
            self.tray.set_from_pixbuf(pb)
        else:
            self.tray.set_from_icon_name("input-gaming")
        self.tray.set_title("Controle Fire Stick")
        self.tray.set_tooltip_text("Controle Fire Stick — clique para abrir")
        self.tray.set_visible(True)
        self.tray.connect("activate", self._on_tray_activate)
        self.tray.connect("popup-menu", self._on_tray_popup_menu)

    def _make_btn(
        self,
        label: str,
        callback: Callable[[], None],
        css_class: str = "rbtn",
        width: int = -1,
        height: int = 34,
    ) -> Gtk.Button:
        btn = Gtk.Button(label=label)
        btn.get_style_context().add_class(css_class)
        btn.set_can_focus(False)
        if width > 0 or height > 0:
            btn.set_size_request(width, height)
        btn.connect("clicked", lambda _b: callback())
        return btn

    def _create_popover_window(self) -> None:
        self.win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        self.win.get_style_context().add_class("fire-popover")
        self.win.set_title("Fire Stick Popover")
        self.win.set_decorated(False)
        self.win.set_resizable(False)
        self.win.set_skip_taskbar_hint(True)
        self.win.set_skip_pager_hint(True)
        self.win.set_keep_above(True)
        self.win.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.win.set_default_size(368, -1)
        self.win.connect("delete-event", lambda _w, _e: (self.hide_popover(), True)[1])
        self.win.connect("focus-out-event", self._on_focus_out)
        self.win.connect("key-press-event", self._on_key_press)

        shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        shell.get_style_context().add_class("fire-shell")
        self.win.add(shell)

        # Cabeçalho compacto
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        shell.pack_start(hdr, False, False, 0)

        self.led_label = Gtk.Label(label="●")
        self.led_label.set_markup('<span foreground="#F59E0B">●</span>')
        hdr.pack_start(self.led_label, False, False, 0)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        title_lbl = Gtk.Label(label="FIRE STICK CONTROLE")
        title_lbl.get_style_context().add_class("hdr-title")
        title_lbl.set_halign(Gtk.Align.START)
        self.status_lbl = Gtk.Label(label="Verificando conexão...")
        self.status_lbl.get_style_context().add_class("status-sub")
        self.status_lbl.set_halign(Gtk.Align.START)
        self.status_lbl.set_ellipsize(3)  # Pango.EllipsizeMode.END
        title_box.pack_start(title_lbl, False, False, 0)
        title_box.pack_start(self.status_lbl, False, False, 0)
        hdr.pack_start(title_box, True, True, 2)

        self.conn_toggle_btn = self._make_btn("⚙ Conexão", self._toggle_conn_drawer, width=82, height=30)
        hdr.pack_start(self.conn_toggle_btn, False, False, 0)
        hdr.pack_start(self._make_btn("⏻", lambda: self._send_key("power"), "power-btn", width=34, height=30), False, False, 0)
        hdr.pack_start(self._make_btn("✕", self.hide_popover, width=32, height=30), False, False, 0)

        # Drawer retrátil de conexão & Wi-Fi
        self.conn_revealer = Gtk.Revealer()
        self.conn_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.conn_revealer.set_reveal_child(False)
        shell.pack_start(self.conn_revealer, False, False, 0)

        conn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        conn_box.get_style_context().add_class("drawer")
        self.conn_revealer.add(conn_box)

        ip_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.ip_entry = Gtk.Entry()
        self.ip_entry.get_style_context().add_class("dark-entry")
        self.ip_entry.set_placeholder_text("IP do Fire Stick (ex: 192.168.x.x)")
        self.ip_entry.connect("activate", lambda _e: self._connect_clicked())
        ip_row.pack_start(self.ip_entry, True, True, 0)
        ip_row.pack_start(self._make_btn("Conectar", self._connect_clicked, "cyan-btn", width=78, height=32), False, False, 0)
        conn_box.pack_start(ip_row, False, False, 0)

        wifi_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        wifi_row.pack_start(self._make_btn("Buscar na Rede Wi-Fi", self._discover_clicked, width=-1, height=30), True, True, 0)
        wifi_row.pack_start(self._make_btn("Desconectar", self._disconnect_clicked, width=96, height=30), False, False, 0)
        conn_box.pack_start(wifi_row, False, False, 0)

        self.found_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        conn_box.pack_start(self.found_box, False, False, 0)

        help_lbl = Gtk.Label(
            label="1ª vez na TV: Configurações > Meu Fire TV > Informações (7x OK) > Opções de desenvolvedor > Depuração ADB."
        )
        help_lbl.get_style_context().add_class("status-sub")
        help_lbl.set_line_wrap(True)
        help_lbl.set_max_width_chars(46)
        help_lbl.set_halign(Gtk.Align.START)
        conn_box.pack_start(help_lbl, False, False, 0)

        # D-Pad central + atalhos rápidos nas quinas
        dpad = Gtk.Grid(row_spacing=6, column_spacing=6)
        dpad.set_halign(Gtk.Align.CENTER)
        shell.pack_start(dpad, False, False, 2)

        dpad.attach(self._make_btn("⚙ TV", lambda: self._launch_app("settings", "Configurações"), width=78, height=40), 0, 0, 1, 1)
        dpad.attach(self._make_btn("▲", lambda: self._send_key("up"), width=86, height=42), 1, 0, 1, 1)
        dpad.attach(self._make_btn("🔍 Busca", lambda: self._send_key("search"), width=78, height=40), 2, 0, 1, 1)

        dpad.attach(self._make_btn("◀", lambda: self._send_key("left"), width=78, height=48), 0, 1, 1, 1)
        dpad.attach(self._make_btn("OK", lambda: self._send_key("ok"), "dpad-ok", width=86, height=48), 1, 1, 1, 1)
        dpad.attach(self._make_btn("▶", lambda: self._send_key("right"), width=78, height=48), 2, 1, 1, 1)

        dpad.attach(self._make_btn("↩ Voltar", lambda: self._send_key("back"), width=78, height=40), 0, 2, 1, 1)
        dpad.attach(self._make_btn("▼", lambda: self._send_key("down"), width=86, height=42), 1, 2, 1, 1)
        dpad.attach(self._make_btn("☰ Menu", lambda: self._send_key("menu"), width=78, height=40), 2, 2, 1, 1)

        # Linha Home + Mídia rápida
        row_mid = Gtk.Grid(column_spacing=6, column_homogeneous=True)
        shell.pack_start(row_mid, False, False, 0)
        row_mid.attach(self._make_btn("⌂ Home", lambda: self._send_key("home"), height=35), 0, 0, 1, 1)
        row_mid.attach(self._make_btn("⏪", lambda: self._send_key("rewind"), height=35), 1, 0, 1, 1)
        row_mid.attach(self._make_btn("⏯ Play", lambda: self._send_key("play_pause"), height=35), 2, 0, 1, 1)
        row_mid.attach(self._make_btn("⏩", lambda: self._send_key("fast_forward"), height=35), 3, 0, 1, 1)

        # Volume
        row_vol = Gtk.Grid(column_spacing=6, column_homogeneous=True)
        shell.pack_start(row_vol, False, False, 0)
        row_vol.attach(self._make_btn("🔉 Vol −", lambda: self._send_key("vol_down"), height=34), 0, 0, 1, 1)
        row_vol.attach(self._make_btn("🔇 Mudo", lambda: self._send_key("mute"), height=34), 1, 0, 1, 1)
        row_vol.attach(self._make_btn("🔊 Vol +", lambda: self._send_key("vol_up"), height=34), 2, 0, 1, 1)

        # Caixa de texto direta
        txt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        shell.pack_start(txt_row, False, False, 0)
        self.text_entry = Gtk.Entry()
        self.text_entry.get_style_context().add_class("dark-entry")
        self.text_entry.set_placeholder_text("Digitar texto na TV (Enter envia)")
        self.text_entry.connect("activate", lambda _e: self._send_text(True))
        txt_row.pack_start(self.text_entry, True, True, 0)
        txt_row.pack_start(self._make_btn("Enviar", lambda: self._send_text(False), "cyan-btn", width=62, height=32), False, False, 0)
        txt_row.pack_start(self._make_btn("⌫", lambda: self._send_key("del"), width=36, height=32), False, False, 0)

        # Cabeçalho Apps
        apps_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        shell.pack_start(apps_hdr, False, False, 0)
        lbl_apps = Gtk.Label(label="STREAMING & APPS")
        lbl_apps.get_style_context().add_class("sec-label")
        lbl_apps.set_halign(Gtk.Align.START)
        apps_hdr.pack_start(lbl_apps, True, True, 0)
        apps_hdr.pack_start(self._make_btn("Outros apps ▾", self._toggle_pkgs_drawer, width=102, height=26), False, False, 0)

        # Botões dos 5 streamings
        apps_grid = Gtk.Grid(row_spacing=6, column_spacing=6, column_homogeneous=True)
        shell.pack_start(apps_grid, False, False, 0)
        for idx, app in enumerate(DEFAULT_APPS):
            r, c = divmod(idx, 3)
            apps_grid.attach(
                self._make_btn(
                    app["short"] if len(app["label"]) > 10 else app["label"],
                    lambda a=app: self._launch_app(a["id"], a["label"]),
                    css_class=f"app-{app['id']}",
                    height=34,
                ),
                c,
                r,
                1,
                1,
            )

        # Drawer retrátil de pacotes instalados
        self.pkgs_revealer = Gtk.Revealer()
        self.pkgs_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.pkgs_revealer.set_reveal_child(False)
        shell.pack_start(self.pkgs_revealer, False, False, 0)

        pkgs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        pkgs_box.get_style_context().add_class("drawer")
        self.pkgs_revealer.add(pkgs_box)

        pkg_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.pkg_filter = Gtk.Entry()
        self.pkg_filter.get_style_context().add_class("dark-entry")
        self.pkg_filter.set_placeholder_text("Filtrar pacote (ex: netflix, hbo, spotify)")
        self.pkg_filter.connect("changed", lambda _e: self._populate_pkg_list())
        pkg_top.pack_start(self.pkg_filter, True, True, 0)
        pkg_top.pack_start(self._make_btn("Atualizar", self._load_packages_async, width=76, height=30), False, False, 0)
        pkgs_box.pack_start(pkg_top, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(110)
        scroll.set_max_content_height(130)
        self.pkg_list = Gtk.ListBox()
        self.pkg_list.get_style_context().add_class("pkg-list")
        self.pkg_list.connect("row-activated", self._on_pkg_row_activated)
        scroll.add(self.pkg_list)
        pkgs_box.pack_start(scroll, True, True, 0)

        # Rodapé feedback
        self.feedback_lbl = Gtk.Label(label="Pronto.")
        self.feedback_lbl.get_style_context().add_class("status-sub")
        self.feedback_lbl.set_halign(Gtk.Align.START)
        self.feedback_lbl.set_ellipsize(3)
        shell.pack_start(self.feedback_lbl, False, False, 0)

        self.win.realize()

    def _set_feedback(self, text: str, error: bool = False) -> None:
        ctx = self.feedback_lbl.get_style_context()
        ctx.remove_class("toast-msg")
        ctx.remove_class("toast-err")
        ctx.remove_class("status-sub")
        ctx.add_class("toast-err" if error else "toast-msg")
        self.feedback_lbl.set_text(text)

    def _run_bg(
        self,
        fn: Callable[[], Any],
        cb: Callable[[Any, Exception | None], None] | None = None,
    ) -> None:
        def _worker() -> None:
            res: Any = None
            err: Exception | None = None
            try:
                res = fn()
            except Exception as exc:
                err = exc
            if cb is not None:
                GLib.idle_add(cb, res, err)

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_status(self, st: dict[str, Any]) -> None:
        state = st.get("state", "disconnected")
        ip = st.get("ip", "")
        if ip and not self.ip_entry.get_text().strip():
            self.ip_entry.set_text(ip)

        if state == "device":
            color = "#22C55E"
            short_msg = f"Conectado • {st.get('target', '')}"
            if st.get("model"):
                short_msg += f" ({st['model']})"
        elif state == "unauthorized":
            color = "#F59E0B"
            short_msg = "Autorize na TV (Sempre permitir + OK)"
        else:
            color = "#FF5573"
            short_msg = st.get("message", "Desconectado")

        self.led_label.set_markup(f'<span foreground="{color}">●</span>')
        self.status_lbl.set_text(short_msg)
        self.tray.set_tooltip_text(f"Controle Fire Stick — {short_msg}")
        if state == "unconfigured":
            self.conn_revealer.set_reveal_child(True)

    def _refresh_status_async(self) -> None:
        def _done(st: Any, err: Exception | None) -> bool:
            if err:
                self.status_lbl.set_text(str(err))
            elif isinstance(st, dict):
                self._apply_status(st)
            return False

        self._run_bg(self.ctrl.get_status, _done)

    def _periodic_status_tick(self) -> bool:
        self._refresh_status_async()
        return True

    def _toggle_conn_drawer(self) -> None:
        show = not self.conn_revealer.get_reveal_child()
        self.conn_revealer.set_reveal_child(show)
        if not show:
            GLib.timeout_add(220, lambda: (self.win.resize(368, 1), False)[1])

    def _toggle_pkgs_drawer(self) -> None:
        show = not self.pkgs_revealer.get_reveal_child()
        self.pkgs_revealer.set_reveal_child(show)
        if show and not self._all_packages:
            self._load_packages_async()
        elif not show:
            GLib.timeout_add(220, lambda: (self.win.resize(368, 1), False)[1])

    def _load_packages_async(self) -> None:
        self._set_feedback("Carregando aplicativos instalados...")

        def _done(pkgs: Any, err: Exception | None) -> bool:
            if err:
                self._set_feedback(str(err), error=True)
                return False
            self._all_packages = list(pkgs or [])
            self._populate_pkg_list()
            self._set_feedback(f"{len(self._all_packages)} pacotes listados.")
            return False

        self._run_bg(lambda: self.ctrl.list_installed_packages(refresh=True), _done)

    def _populate_pkg_list(self) -> None:
        for child in self.pkg_list.get_children():
            self.pkg_list.remove(child)
        q = self.pkg_filter.get_text().strip().lower()
        shown = 0
        for pkg in self._all_packages:
            if q and q not in pkg.lower():
                continue
            row = Gtk.ListBoxRow()
            lbl = Gtk.Label(label=pkg)
            lbl.set_halign(Gtk.Align.START)
            row.add(lbl)
            row.pkg_name = pkg  # type: ignore[attr-defined]
            self.pkg_list.add(row)
            shown += 1
            if shown >= 80:
                break
        self.pkg_list.show_all()

    def _on_pkg_row_activated(self, _box: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        pkg = getattr(row, "pkg_name", "")
        if pkg:
            self._launch_app(pkg, pkg)

    def _connect_clicked(self) -> None:
        ip = self.ip_entry.get_text().strip()
        self._set_feedback(f"Conectando em {ip}...")

        def _done(st: Any, err: Exception | None) -> bool:
            if err:
                self._set_feedback(str(err), error=True)
            else:
                self._apply_status(st)
                self._set_feedback(st.get("message", "Conectado."))
                if st.get("connected"):
                    self.conn_revealer.set_reveal_child(False)
            return False

        self._run_bg(lambda: self.ctrl.connect(ip=ip or None, port=DEFAULT_PORT), _done)

    def _disconnect_clicked(self) -> None:
        def _done(st: Any, err: Exception | None) -> bool:
            if err:
                self._set_feedback(str(err), error=True)
            else:
                self._apply_status(st)
                self._set_feedback("Desconectado.")
            return False

        self._run_bg(self.ctrl.disconnect, _done)

    def _discover_clicked(self) -> None:
        self._set_feedback("Procurando Fire Stick na rede Wi-Fi...")

        def _done(devices: Any, err: Exception | None) -> bool:
            for child in self.found_box.get_children():
                self.found_box.remove(child)
            if err:
                self._set_feedback(str(err), error=True)
                return False
            if not devices:
                self._set_feedback("Nenhum Fire Stick com ADB (5555) encontrado.", error=True)
                return False
            for dev in devices[:3]:
                ip = dev["ip"]
                btn = self._make_btn(
                    f"Usar {ip}",
                    lambda selected=ip: (self.ip_entry.set_text(selected), self._connect_clicked()),
                    css_class="cyan-btn",
                    height=28,
                )
                self.found_box.pack_start(btn, False, False, 0)
            self.found_box.show_all()
            self._set_feedback(f"{len(devices)} dispositivo(s) na porta 5555.")
            return False

        self._run_bg(discover_devices, _done)

    def _send_key(self, key_name: str) -> None:
        def _done(res: Any, err: Exception | None) -> bool:
            if err:
                self._set_feedback(str(err), error=True)
                self._refresh_status_async()
            elif isinstance(res, dict) and res.get("resolved_key") == "sleep":
                self._set_feedback("Fire Stick colocado em repouso (Sleep).")
            elif isinstance(res, dict) and res.get("resolved_key") == "wake":
                self._set_feedback("Fire Stick acordado (Wakeup).")
            else:
                self._set_feedback(f"Comando: {key_name}")
            return False

        self._run_bg(lambda: self.ctrl.send_key(key_name), _done)

    def _send_text(self, press_enter: bool) -> None:
        text = self.text_entry.get_text()
        if not text.strip():
            self._set_feedback("Digite algum texto para enviar.", error=True)
            return

        def _done(_res: Any, err: Exception | None) -> bool:
            if err:
                self._set_feedback(str(err), error=True)
            else:
                self.text_entry.set_text("")
                self._set_feedback("Texto enviado para a TV.")
            return False

        self._run_bg(lambda: self.ctrl.send_text(text, press_enter=press_enter), _done)

    def _launch_app(self, app_id: str, label: str) -> None:
        self._set_feedback(f"Abrindo {label}...")

        def _done(res: Any, err: Exception | None) -> bool:
            if err:
                self._set_feedback(str(err), error=True)
            else:
                self._set_feedback(f"Aberto: {label} ({res.get('package', '')})")
            return False

        self._run_bg(lambda: self.ctrl.launch_app(app_id), _done)

    def _position_popover(self) -> bool:
        display = Gdk.Display.get_default()
        if display is None:
            return False
        mon = display.get_primary_monitor() or display.get_monitor(0)
        geom = mon.get_geometry() if mon is not None else Gdk.Rectangle()
        if mon is None:
            geom.x, geom.y, geom.width, geom.height = 0, 0, 1920, 1200

        req_w = max(self.win.get_allocated_width(), 368)
        target_x = geom.x + geom.width - req_w - 16
        target_y = geom.y + 52

        ok, _screen, area, _orient = self.tray.get_geometry()
        if ok and area.width > 0:
            target_x = area.x + (area.width // 2) - (req_w // 2)
            target_y = area.y + area.height + 6
        else:
            seat = display.get_default_seat()
            if seat is not None:
                ptr = seat.get_pointer()
                if ptr is not None:
                    _scr, px, py = ptr.get_position()
                    if py <= 90:
                        target_x = px - (req_w // 2)
                        target_y = 52

        max_x = geom.x + geom.width - req_w - 10
        target_x = max(geom.x + 10, min(target_x, max_x))
        target_y = max(geom.y + 48, target_y)
        self.win.move(target_x, target_y)
        return False

    def show_popover(self) -> None:
        self._last_show_us = GLib.get_monotonic_time()
        self.win.show_all()
        self._position_popover()
        GLib.idle_add(self._position_popover)
        self.win.present()
        self._refresh_status_async()

    def hide_popover(self) -> None:
        self.win.hide()

    def toggle_popover(self) -> None:
        if self.win.get_visible():
            self.hide_popover()
        else:
            self.show_popover()

    def _on_tray_activate(self, _icon: Gtk.StatusIcon) -> None:
        self.toggle_popover()

    def _on_focus_out(self, _win: Gtk.Widget, _event: Gdk.EventFocus) -> bool:
        # Evita fechar no mesmo instante em que acabou de abrir
        if GLib.get_monotonic_time() - self._last_show_us < 220_000:
            return False
        self.hide_popover()
        return False

    def _on_key_press(self, _win: Gtk.Widget, event: Gdk.EventKey) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self.hide_popover()
            return True

        focus = self.win.get_focus()
        if isinstance(focus, Gtk.Entry):
            return False

        key_map = {
            Gdk.KEY_Up: "up",
            Gdk.KEY_Down: "down",
            Gdk.KEY_Left: "left",
            Gdk.KEY_Right: "right",
            Gdk.KEY_Return: "ok",
            Gdk.KEY_KP_Enter: "ok",
            Gdk.KEY_BackSpace: "back",
            Gdk.KEY_space: "play_pause",
            Gdk.KEY_h: "home",
            Gdk.KEY_H: "home",
            Gdk.KEY_m: "menu",
            Gdk.KEY_M: "menu",
            Gdk.KEY_plus: "vol_up",
            Gdk.KEY_equal: "vol_up",
            Gdk.KEY_minus: "vol_down",
        }
        cmd = key_map.get(event.keyval)
        if cmd:
            self._send_key(cmd)
            return True
        return False

    def _on_tray_popup_menu(self, icon: Gtk.StatusIcon, button: int, activate_time: int) -> None:
        menu = Gtk.Menu()

        item_toggle = Gtk.MenuItem(label="Ocultar Controle" if self.win.get_visible() else "Abrir Controle")
        item_toggle.connect("activate", lambda _i: self.toggle_popover())
        menu.append(item_toggle)

        item_discover = Gtk.MenuItem(label="Buscar Fire Stick no Wi-Fi")
        item_discover.connect("activate", lambda _i: (self.show_popover(), self.conn_revealer.set_reveal_child(True), self._discover_clicked()))
        menu.append(item_discover)

        item_status = Gtk.MenuItem(label="Atualizar Status")
        item_status.connect("activate", lambda _i: self._refresh_status_async())
        menu.append(item_status)

        menu.append(Gtk.SeparatorMenuItem())

        item_quit = Gtk.MenuItem(label="Encerrar da Barra")
        item_quit.connect("activate", lambda _i: self.quit())
        menu.append(item_quit)

        menu.show_all()
        menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, activate_time)

    def _start_ipc_listener(self) -> None:
        try:
            SOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
            SOCK_PATH.unlink(missing_ok=True)
            self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self._sock.bind(str(SOCK_PATH))
            self._sock.listen(5)
        except OSError as exc:
            print(f"Aviso IPC socket: {exc}", file=sys.stderr, flush=True)
            self._sock = None
            return

        def _accept_loop() -> None:
            assert self._sock is not None
            while True:
                try:
                    conn, _ = self._sock.accept()
                except OSError:
                    break
                with conn:
                    cmd = conn.recv(64).decode("utf-8", errors="ignore").strip()
                if cmd == "toggle":
                    GLib.idle_add(self.toggle_popover)
                elif cmd == "show":
                    GLib.idle_add(self.show_popover)
                elif cmd == "hide":
                    GLib.idle_add(self.hide_popover)
                elif cmd == "quit":
                    GLib.idle_add(self.quit)

        threading.Thread(target=_accept_loop, daemon=True).start()

    def quit(self) -> None:
        try:
            if self._sock is not None:
                self._sock.close()
        except OSError:
            pass
        try:
            SOCK_PATH.unlink(missing_ok=True)
        except OSError:
            pass
        self.ctrl.close()
        Gtk.main_quit()


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action in ("--toggle", "toggle"):
        if _send_ipc("toggle"):
            return 0
    elif action in ("--show", "show"):
        if _send_ipc("show"):
            return 0
    elif action in ("--quit", "quit"):
        _send_ipc("quit")
        return 0
    elif _send_ipc("show"):
        return 0

    app = FireTVTrayPopover()
    signal.signal(signal.SIGINT, lambda *_a: GLib.idle_add(app.quit))
    signal.signal(signal.SIGTERM, lambda *_a: GLib.idle_add(app.quit))
    if action in ("--toggle", "--show", "toggle", "show"):
        GLib.idle_add(app.show_popover)
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
