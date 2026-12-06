from datetime import datetime
import json
import math
from pathlib import Path
import re
import subprocess
import threading
import customtkinter as ctk

# * Paleta de colores - Estética nanotech ULTRA-T
BG_MAIN = "#080C09"
BG_CARD = "#0F1711"
BG_ROW = "#142017"
BG_INPUT = "#09100B"
ACCENT = "#00FF41"
ACCENT_DIM = "#00B830"
WARN_COLOR = "#FFB800"
ERR_COLOR = "#FF4D4D"
TEXT_MAIN = "#E8FFF0"
TEXT_MUTED = "#8CB397"
BORDER_COLOR = "#1E3A26"

# ! Resolución base fija para mantener proporciones limpias sin choques
BASE_WIDTH = 820
BASE_HEIGHT = 740
MIN_WIDTH = 780
MIN_HEIGHT = 680

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
HISTORY_PATH = BASE_DIR / "history.json"

DEFAULT_CONFIG = {
    "silent_mode": True,
    "include_unknown": False,
    "scope": "auto",
    "ignored_apps": [],
    "export_dir": "backups",
}


class UltraTApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("ULTRA-T // System Nanotech Updater")
        self.geometry(f"{BASE_WIDTH}x{BASE_HEIGHT}")
        self.minsize(MIN_WIDTH, MIN_HEIGHT)
        self.configure(fg_color=BG_MAIN)

        ctk.set_appearance_mode("dark")

        icon_file = BASE_DIR / "ultra_t.ico"
        if icon_file.exists():
            try:
                self.iconbitmap(str(icon_file))
            except Exception:
                pass

        self.config_data = self._load_json(CONFIG_PATH, DEFAULT_CONFIG)
        self.history_data = self._load_json(HISTORY_PATH, [])

        self.is_busy = False
        self.pulse_running = False
        self.pulse_phase = 0.0
        self.pulse_color = ACCENT_DIM

        # ? Estructuras de estado para filas de actualización
        self.apps_by_key: dict[str, dict] = {}
        self.row_frames: dict[str, ctk.CTkFrame] = {}
        self.check_vars: dict[str, ctk.BooleanVar] = {}

        self._build_ui()
        self._apply_config_to_controls()
        self._render_ignored_list()
        self._render_history()
        self._start_pulse_loop()
        self.scan_updates()

    # * Persistencia JSON
    def _load_json(self, path: Path, default):
        if not path.exists():
            self._save_json(path, default)
            return json.loads(json.dumps(default))
        try:
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return json.loads(json.dumps(default))

    def _save_json(self, path: Path, data):
        try:
            with path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        except Exception as exc:
            self.log(f"[ERR] No se pudo guardar {path.name}: {exc}", ERR_COLOR)

    def _append_history(
        self, action: str, returncode: int, details: str, items: list[str] | None = None
    ):
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "returncode": returncode,
            "details": details,
            "items": items or [],
        }
        self.history_data.insert(0, entry)
        self.history_data = self.history_data[:100]
        self._save_json(HISTORY_PATH, self.history_data)
        self._render_history()

    # * Construcción de interfaz
    def _build_ui(self):
        header = ctk.CTkFrame(
            self,
            fg_color=BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        header.pack(fill="x", padx=16, pady=(14, 8))

        top_row = ctk.CTkFrame(header, fg_color="transparent")
        top_row.pack(fill="x", padx=16, pady=(10, 2))

        ctk.CTkLabel(
            top_row,
            text="◆ ULTRA-T",
            font=ctk.CTkFont(family="Consolas", size=22, weight="bold"),
            text_color=ACCENT,
        ).pack(side="left")

        ctk.CTkLabel(
            top_row,
            text="WINGET CORE v2.1",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=BG_MAIN,
            fg_color=ACCENT,
            corner_radius=6,
            padx=10,
            pady=3,
        ).pack(side="right")

        self.status_label = ctk.CTkLabel(
            header,
            text="Inicializando núcleo...",
            font=ctk.CTkFont(family="Consolas", size=12),
            text_color=TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=740,
        )
        self.status_label.pack(fill="x", padx=16, pady=(0, 6))

        self.pulse_bar = ctk.CTkProgressBar(
            header,
            height=6,
            corner_radius=3,
            fg_color="#101B13",
            progress_color=ACCENT_DIM,
        )
        self.pulse_bar.pack(fill="x", padx=16, pady=(0, 6))
        self.pulse_bar.set(0.25)

        self.progress_bar = ctk.CTkProgressBar(
            header,
            height=12,
            corner_radius=6,
            fg_color="#101B13",
            progress_color=ACCENT,
        )
        self.progress_bar.pack(fill="x", padx=16, pady=(0, 10))
        self.progress_bar.set(0)

        self.tabs = ctk.CTkTabview(
            self,
            fg_color=BG_CARD,
            segmented_button_fg_color=BG_INPUT,
            segmented_button_selected_color=ACCENT,
            segmented_button_selected_hover_color="#38FF6E",
            segmented_button_unselected_color=BG_ROW,
            segmented_button_unselected_hover_color="#1B2E20",
            text_color=TEXT_MAIN,
            border_width=1,
            border_color=BORDER_COLOR,
            command=self._sync_tab_button_colors,
        )
        self.tabs.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        self.tab_updates = self.tabs.add("ACTUALIZAR")
        self.tab_install = self.tabs.add("INSTALAR")
        self.tab_tools = self.tabs.add("RESPALDO / HISTORIAL")

        self._build_updates_tab()
        self._build_install_tab()
        self._build_tools_tab()
        self._sync_tab_button_colors()

        self.log_box = ctk.CTkTextbox(
            self,
            height=105,
            corner_radius=10,
            fg_color="#050806",
            text_color=TEXT_MUTED,
            border_width=1,
            border_color=BORDER_COLOR,
            font=ctk.CTkFont(family="Consolas", size=11),
        )
        self.log_box.pack(fill="x", padx=16, pady=(0, 14))
        self.log_box.configure(state="disabled")

    def _sync_tab_button_colors(self):
        # ! Asegurar alto contraste en pestaña activa e inactivas
        current = self.tabs.get()
        btns = self.tabs._segmented_button._buttons_dict
        for name, btn in btns.items():
            is_selected = name == current
            btn.configure(
                font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
                text_color=BG_MAIN if is_selected else TEXT_MAIN,
                fg_color=ACCENT if is_selected else BG_ROW,
            )

    def _build_updates_tab(self):
        opts_frame = ctk.CTkFrame(self.tab_updates, fg_color=BG_ROW, corner_radius=8)
        opts_frame.pack(fill="x", padx=8, pady=(6, 8))

        self.switch_silent = ctk.CTkSwitch(
            opts_frame,
            text="Modo silencioso (--silent)",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=TEXT_MAIN,
            progress_color=ACCENT,
            command=self._on_options_changed,
        )
        self.switch_silent.pack(side="left", padx=(12, 16), pady=8)

        self.switch_unknown = ctk.CTkSwitch(
            opts_frame,
            text="Incluir desconocidos",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=TEXT_MAIN,
            progress_color=ACCENT,
            command=self._on_options_changed,
        )
        self.switch_unknown.pack(side="left", padx=(0, 16), pady=8)

        self.scope_menu = ctk.CTkOptionMenu(
            opts_frame,
            values=["auto", "user", "machine"],
            width=105,
            height=28,
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            fg_color=BG_INPUT,
            button_color=ACCENT_DIM,
            button_hover_color=ACCENT,
            text_color=TEXT_MAIN,
            command=lambda _: self._on_options_changed(),
        )
        self.scope_menu.pack(side="right", padx=(6, 12), pady=8)

        ctk.CTkLabel(
            opts_frame,
            text="Scope:",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=TEXT_MUTED,
        ).pack(side="right", padx=(8, 0), pady=8)

        list_top = ctk.CTkFrame(self.tab_updates, fg_color="transparent")
        list_top.pack(fill="x", padx=10, pady=(0, 6))

        self.selected_label = ctk.CTkLabel(
            list_top,
            text="0 seleccionadas / 0 detectadas",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=ACCENT,
        )
        self.selected_label.pack(side="left")

        ctk.CTkButton(
            list_top,
            text="Todos",
            width=76,
            height=26,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=BG_ROW,
            hover_color="#1D3323",
            text_color=TEXT_MAIN,
            command=lambda: self._set_all_checks(True),
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            list_top,
            text="Ninguno",
            width=84,
            height=26,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=BG_ROW,
            hover_color="#1D3323",
            text_color=TEXT_MAIN,
            command=lambda: self._set_all_checks(False),
        ).pack(side="right")

        self.updates_scroll = ctk.CTkScrollableFrame(
            self.tab_updates,
            fg_color=BG_INPUT,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        self.updates_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 10))

        btn_row = ctk.CTkFrame(self.tab_updates, fg_color="transparent")
        btn_row.pack(fill="x", padx=8, pady=(0, 6))

        self.btn_scan = ctk.CTkButton(
            btn_row,
            text="↻ ESCANEAR",
            height=40,
            width=140,
            corner_radius=8,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            fg_color=BG_ROW,
            hover_color="#1E3324",
            border_width=1,
            border_color=ACCENT_DIM,
            text_color=TEXT_MAIN,
            command=self.scan_updates,
        )
        self.btn_scan.pack(side="left", padx=(0, 10))

        self.btn_upgrade_selected = ctk.CTkButton(
            btn_row,
            text="✓ ACTUALIZAR MARCADAS",
            height=40,
            width=210,
            corner_radius=8,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            fg_color="#16361E",
            hover_color="#204D2B",
            border_width=1,
            border_color=ACCENT,
            text_color=ACCENT,
            command=self.upgrade_selected,
        )
        self.btn_upgrade_selected.pack(side="left", padx=(0, 10))

        self.btn_upgrade_all = ctk.CTkButton(
            btn_row,
            text="⚡ ACTUALIZAR TODO",
            height=40,
            corner_radius=8,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            fg_color=ACCENT,
            hover_color="#38FF6E",
            text_color=BG_MAIN,
            command=self.upgrade_all,
        )
        self.btn_upgrade_all.pack(side="right", expand=True, fill="x")

    def _build_install_tab(self):
        search_bar = ctk.CTkFrame(self.tab_install, fg_color="transparent")
        search_bar.pack(fill="x", padx=8, pady=(8, 8))

        self.search_entry = ctk.CTkEntry(
            search_bar,
            placeholder_text="Buscar paquete en winget (ej: 7zip, vlc, git, obs)...",
            height=38,
            font=ctk.CTkFont(family="Consolas", size=12),
            fg_color=BG_INPUT,
            border_color=BORDER_COLOR,
            text_color=TEXT_MAIN,
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.search_entry.bind("<Return>", lambda _e: self.search_packages())

        self.btn_search = ctk.CTkButton(
            search_bar,
            text="🔍 BUSCAR",
            height=38,
            width=130,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            fg_color=ACCENT,
            hover_color="#38FF6E",
            text_color=BG_MAIN,
            command=self.search_packages,
        )
        self.btn_search.pack(side="right")

        self.search_scroll = ctk.CTkScrollableFrame(
            self.tab_install,
            fg_color=BG_INPUT,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        self.search_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 6))

        ctk.CTkLabel(
            self.search_scroll,
            text="Escribí un nombre y presioná BUSCAR para explorar paquetes disponibles.",
            font=ctk.CTkFont(family="Consolas", size=12),
            text_color=TEXT_MUTED,
            wraplength=680,
        ).pack(pady=32)

    def _build_tools_tab(self):
        io_card = ctk.CTkFrame(self.tab_tools, fg_color=BG_ROW, corner_radius=8)
        io_card.pack(fill="x", padx=8, pady=(6, 8))

        ctk.CTkLabel(
            io_card,
            text="RESPALDO Y RESTAURACIÓN (winget export / import)",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=ACCENT,
        ).pack(anchor="w", padx=12, pady=(8, 4))

        io_btns = ctk.CTkFrame(io_card, fg_color="transparent")
        io_btns.pack(fill="x", padx=12, pady=(0, 10))

        self.btn_export = ctk.CTkButton(
            io_btns,
            text="💾 EXPORTAR PAQUETES",
            height=34,
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            fg_color=BG_INPUT,
            hover_color="#1D3323",
            border_width=1,
            border_color=ACCENT_DIM,
            text_color=TEXT_MAIN,
            command=self.export_packages,
        )
        self.btn_export.pack(side="left", padx=(0, 10))

        self.btn_import = ctk.CTkButton(
            io_btns,
            text="📥 IMPORTAR ÚLTIMO RESPALDO",
            height=34,
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            fg_color=BG_INPUT,
            hover_color="#1D3323",
            border_width=1,
            border_color=ACCENT_DIM,
            text_color=TEXT_MAIN,
            command=self.import_latest_backup,
        )
        self.btn_import.pack(side="left")

        split = ctk.CTkFrame(self.tab_tools, fg_color="transparent")
        split.pack(fill="both", expand=True, padx=8, pady=(0, 6))

        ign_box = ctk.CTkFrame(split, fg_color=BG_ROW, corner_radius=8)
        ign_box.pack(side="left", fill="both", expand=True, padx=(0, 5))

        ctk.CTkLabel(
            ign_box,
            text="IGNORADOS (ID o nombre)",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=WARN_COLOR,
        ).pack(anchor="w", padx=10, pady=(8, 4))

        ign_add = ctk.CTkFrame(ign_box, fg_color="transparent")
        ign_add.pack(fill="x", padx=10, pady=(0, 6))

        self.ignore_entry = ctk.CTkEntry(
            ign_add,
            placeholder_text="Ej: Wacom.WacomTabletDriver",
            height=30,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=BG_INPUT,
            border_color=BORDER_COLOR,
            text_color=TEXT_MAIN,
        )
        self.ignore_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.ignore_entry.bind("<Return>", lambda _e: self.add_ignored_app())

        ctk.CTkButton(
            ign_add,
            text="+",
            width=32,
            height=30,
            font=ctk.CTkFont(family="Consolas", size=14, weight="bold"),
            fg_color=ACCENT,
            text_color=BG_MAIN,
            command=self.add_ignored_app,
        ).pack(side="right")

        self.ignored_scroll = ctk.CTkScrollableFrame(
            ign_box,
            fg_color=BG_INPUT,
            corner_radius=6,
        )
        self.ignored_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        hist_box = ctk.CTkFrame(split, fg_color=BG_ROW, corner_radius=8)
        hist_box.pack(side="right", fill="both", expand=True, padx=(5, 0))

        hist_top = ctk.CTkFrame(hist_box, fg_color="transparent")
        hist_top.pack(fill="x", padx=10, pady=(8, 4))

        ctk.CTkLabel(
            hist_top,
            text="HISTORIAL",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=ACCENT,
        ).pack(side="left")

        ctk.CTkButton(
            hist_top,
            text="Limpiar",
            width=66,
            height=24,
            font=ctk.CTkFont(family="Consolas", size=10),
            fg_color=BG_INPUT,
            hover_color="#331616",
            text_color=TEXT_MUTED,
            command=self.clear_history,
        ).pack(side="right")

        self.history_scroll = ctk.CTkScrollableFrame(
            hist_box,
            fg_color=BG_INPUT,
            corner_radius=6,
        )
        self.history_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    # * Configuración e ignorados
    def _apply_config_to_controls(self):
        if self.config_data.get("silent_mode", True):
            self.switch_silent.select()
        else:
            self.switch_silent.deselect()

        if self.config_data.get("include_unknown", False):
            self.switch_unknown.select()
        else:
            self.switch_unknown.deselect()

        scope_val = self.config_data.get("scope", "auto")
        if scope_val in ["auto", "user", "machine"]:
            self.scope_menu.set(scope_val)

    def _on_options_changed(self):
        self.config_data["silent_mode"] = bool(self.switch_silent.get())
        self.config_data["include_unknown"] = bool(self.switch_unknown.get())
        self.config_data["scope"] = self.scope_menu.get()
        self._save_json(CONFIG_PATH, self.config_data)
        self.log("[CFG] Preferencias guardadas en config.json.")

    def _is_ignored(self, pkg_id: str, name: str) -> bool:
        ignored = [x.lower().strip() for x in self.config_data.get("ignored_apps", []) if x.strip()]
        candidates = {pkg_id.lower().strip(), name.lower().strip()} - {""}
        return bool(candidates.intersection(ignored))

    def add_ignored_app(self):
        val = self.ignore_entry.get().strip()
        if not val:
            return
        ignored = self.config_data.setdefault("ignored_apps", [])
        if val not in ignored:
            ignored.append(val)
            self._save_json(CONFIG_PATH, self.config_data)
            self.log(f"[CFG] Agregado a ignorados: {val}")
        self.ignore_entry.delete(0, "end")
        self._render_ignored_list()

    def remove_ignored_app(self, item: str):
        ignored = self.config_data.get("ignored_apps", [])
        if item in ignored:
            ignored.remove(item)
            self._save_json(CONFIG_PATH, self.config_data)
            self._render_ignored_list()

    def _render_ignored_list(self):
        for w in self.ignored_scroll.winfo_children():
            w.destroy()
        ignored = self.config_data.get("ignored_apps", [])
        if not ignored:
            ctk.CTkLabel(
                self.ignored_scroll,
                text="Sin exclusiones.",
                font=ctk.CTkFont(family="Consolas", size=11),
                text_color=TEXT_MUTED,
            ).pack(pady=14)
            return
        for item in ignored:
            row = ctk.CTkFrame(self.ignored_scroll, fg_color=BG_ROW, corner_radius=6)
            row.pack(fill="x", pady=3, padx=3)
            ctk.CTkLabel(
                row,
                text=item,
                font=ctk.CTkFont(family="Consolas", size=11),
                text_color=TEXT_MAIN,
                anchor="w",
                wraplength=250,
                justify="left",
            ).pack(side="left", padx=8, pady=5, fill="x", expand=True)
            ctk.CTkButton(
                row,
                text="✕",
                width=26,
                height=24,
                font=ctk.CTkFont(family="Consolas", size=11),
                fg_color="transparent",
                hover_color="#3A1515",
                text_color=ERR_COLOR,
                command=lambda target=item: self.remove_ignored_app(target),
            ).pack(side="right", padx=6)

    def _render_history(self):
        for w in self.history_scroll.winfo_children():
            w.destroy()
        if not self.history_data:
            ctk.CTkLabel(
                self.history_scroll,
                text="Sin registros aún.",
                font=ctk.CTkFont(family="Consolas", size=11),
                text_color=TEXT_MUTED,
            ).pack(pady=14)
            return
        for entry in self.history_data[:25]:
            card = ctk.CTkFrame(self.history_scroll, fg_color=BG_ROW, corner_radius=6)
            card.pack(fill="x", pady=3, padx=3)
            color = ACCENT if entry.get("returncode") == 0 else WARN_COLOR
            ctk.CTkLabel(
                card,
                text=f"{entry.get('timestamp', '')} • {entry.get('action', '')}",
                font=ctk.CTkFont(family="Consolas", size=10, weight="bold"),
                text_color=color,
                anchor="w",
                wraplength=280,
                justify="left",
            ).pack(fill="x", padx=8, pady=(5, 0))
            ctk.CTkLabel(
                card,
                text=entry.get("details", ""),
                font=ctk.CTkFont(family="Consolas", size=10),
                text_color=TEXT_MUTED,
                anchor="w",
                wraplength=280,
                justify="left",
            ).pack(fill="x", padx=8, pady=(0, 5))

    def clear_history(self):
        self.history_data = []
        self._save_json(HISTORY_PATH, self.history_data)
        self._render_history()

    # * Animación y consola
    def _start_pulse_loop(self):
        self.pulse_running = True
        self._animate_pulse()

    def _animate_pulse(self):
        if not self.pulse_running:
            return
        speed = 0.15 if self.is_busy else 0.045
        self.pulse_phase += speed
        val = 0.55 + 0.40 * ((1.0 + math.sin(self.pulse_phase)) / 2.0)
        self.pulse_bar.configure(progress_color=self.pulse_color)
        self.pulse_bar.set(val)
        self.after(40, self._animate_pulse)

    def _clean_line(self, line: str) -> str:
        ansi_escape = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
        cleaned = ansi_escape.sub("", line)
        cleaned = re.sub(r"[\r\b]+", " ", cleaned)
        cleaned = re.sub(r"[█▓▒░─│┌┐└┘├┤┬┴┼]+", "", cleaned)
        return re.sub(r"\s{2,}", " ", cleaned).strip()

    def log(self, message: str, color: str = TEXT_MUTED):
        clean = self._clean_line(message)
        if not clean:
            return
        self.log_box.configure(state="normal", text_color=color)
        self.log_box.insert("end", clean + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _set_busy(self, busy: bool, status_text: str, pulse_color: str | None = None):
        self.is_busy = busy
        self.status_label.configure(text=status_text)
        if pulse_color:
            self.pulse_color = pulse_color
        else:
            self.pulse_color = ACCENT if busy else ACCENT_DIM

        state = "disabled" if busy else "normal"
        for btn in (
            self.btn_scan,
            self.btn_upgrade_selected,
            self.btn_upgrade_all,
            self.btn_search,
            self.btn_export,
            self.btn_import,
        ):
            btn.configure(state=state)

    def _build_winget_common_flags(self, is_install_or_upgrade: bool = False) -> list[str]:
        flags = [
            "--accept-source-agreements",
            "--disable-interactivity",
        ]
        if is_install_or_upgrade:
            flags.append("--accept-package-agreements")
            if self.config_data.get("silent_mode", True):
                flags.append("--silent")
            scope = self.config_data.get("scope", "auto")
            if scope in ("user", "machine"):
                flags.extend(["--scope", scope])
        return flags

    # * Lista de actualizaciones
    def _reset_updates_list(self):
        self.apps_by_key.clear()
        self.row_frames.clear()
        self.check_vars.clear()
        for w in self.updates_scroll.winfo_children():
            w.destroy()
        self._refresh_selected_count()

    def _refresh_selected_count(self):
        total = len(self.check_vars)
        selected = sum(1 for v in self.check_vars.values() if v.get())
        self.selected_label.configure(text=f"{selected} seleccionadas / {total} detectadas")

    def _set_all_checks(self, checked: bool):
        for var in self.check_vars.values():
            var.set(checked)
        self._refresh_selected_count()

    def _upsert_update_row(
        self, pkg_id: str, name: str, version_info: str, state_text: str = "Pendiente"
    ):
        for w in self.updates_scroll.winfo_children():
            if getattr(w, "_is_placeholder", False):
                w.destroy()

        key = pkg_id.strip() or name.strip()
        self.apps_by_key[key] = {
            "id": pkg_id.strip(),
            "name": name.strip(),
            "version": version_info,
            "state": state_text,
        }

        if key not in self.check_vars:
            self.check_vars[key] = ctk.BooleanVar(value=True)

        if key in self.row_frames:
            row = self.row_frames[key]
            for child in row.winfo_children():
                child.destroy()
        else:
            row = ctk.CTkFrame(
                self.updates_scroll,
                fg_color=BG_ROW,
                corner_radius=8,
                border_width=1,
                border_color="#1D3323",
            )
            row.pack(fill="x", pady=4, padx=4)
            self.row_frames[key] = row

        chk = ctk.CTkCheckBox(
            row,
            text="",
            width=24,
            checkbox_width=18,
            checkbox_height=18,
            fg_color=ACCENT,
            hover_color="#38FF6E",
            checkmark_color=BG_MAIN,
            variable=self.check_vars[key],
            command=self._refresh_selected_count,
        )
        chk.pack(side="left", padx=(10, 6), pady=8)

        title_color = ACCENT if state_text == "Listo" else TEXT_MAIN
        ctk.CTkLabel(
            row,
            text=f"{name}  [{state_text}]",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=title_color,
            anchor="w",
            justify="left",
            wraplength=420,
        ).pack(side="left", padx=4, pady=8, fill="x", expand=True)

        if pkg_id.strip() and not self.is_busy:
            ctk.CTkButton(
                row,
                text="⚡",
                width=34,
                height=28,
                font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
                fg_color=BG_INPUT,
                hover_color=ACCENT,
                text_color=ACCENT,
                command=lambda pid=pkg_id.strip(), pname=name.strip(): self.upgrade_single(
                    pid, pname
                ),
            ).pack(side="right", padx=(6, 10), pady=6)

        ctk.CTkLabel(
            row,
            text=version_info,
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=ACCENT_DIM,
        ).pack(side="right", padx=6)

        self._refresh_selected_count()

    def _show_updates_placeholder(self, text: str):
        if self.apps_by_key:
            return
        lbl = ctk.CTkLabel(
            self.updates_scroll,
            text=text,
            font=ctk.CTkFont(family="Consolas", size=12),
            text_color=TEXT_MUTED,
            wraplength=680,
            justify="center",
        )
        lbl._is_placeholder = True
        lbl.pack(pady=34, padx=16)

    def _parse_upgrade_table(self, output: str) -> list[dict]:
        apps = []
        lines = [self._clean_line(line) for line in output.splitlines()]
        lines = [line for line in lines if line]

        sep_idx = None
        for idx, line in enumerate(lines):
            if re.fullmatch(r"[- ]{6,}", line) and "-" in line:
                sep_idx = idx
                break

        if sep_idx is None:
            return apps

        for line in lines[sep_idx + 1 :]:
            lower = line.lower()
            if (
                lower.startswith("las siguientes")
                or lower.startswith("the following")
                or "actualizaciones disponibles" in lower
                or "upgrades available" in lower
                or "tienen números de versión" in lower
                or "have version numbers" in lower
            ):
                break

            # ? Soportar filas con o sin ID explícito (ej. con --include-unknown)
            cols = re.split(r"\s{2,}", line)
            if len(cols) >= 3:
                name = cols[0].strip()
                if len(cols) >= 4:
                    app_id = cols[1].strip()
                    curr_ver = cols[-2].strip()
                    new_ver = cols[-1].strip()
                else:
                    app_id = ""
                    curr_ver = cols[-2].strip()
                    new_ver = cols[-1].strip()

                if self._is_ignored(app_id, name):
                    self.log(f"[SKIP] Ignorado por configuración: {name} ({app_id})", WARN_COLOR)
                    continue

                apps.append(
                    {
                        "id": app_id,
                        "name": name,
                        "version": f"{curr_ver} → {new_ver}",
                    }
                )
        return apps

    # * Acciones de escaneo y actualización
    def scan_updates(self):
        if self.is_busy:
            return
        self._reset_updates_list()
        self._set_busy(True, "Escaneando actualizaciones con winget...")
        self.progress_bar.set(0.35)
        self.log("[SCAN] Consultando winget upgrade...")
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        cmd = ["winget", "upgrade", *self._build_winget_common_flags(False)]
        if self.config_data.get("include_unknown", False):
            cmd.append("--include-unknown")
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            apps = self._parse_upgrade_table(combined)
            self.after(0, self._on_scan_done, apps, proc.returncode)
        except Exception as exc:
            self.after(0, self._on_fatal_error, f"Error al escanear: {exc}", "Escaneo")

    def _on_scan_done(self, apps: list[dict], returncode: int):
        for app in apps:
            self._upsert_update_row(app["id"], app["name"], app["version"], "Pendiente")
        if not apps:
            self._show_updates_placeholder(
                "No se detectaron paquetes en la tabla (o todos están ignorados). Probá activar 'Incluir desconocidos' o usar 'ACTUALIZAR TODO'."
            )
        self.progress_bar.set(1.0 if apps else 0.0)
        self.log(f"[SCAN] Finalizado (código {returncode}). Detectadas: {len(apps)}")
        self._set_busy(False, f"Listo: {len(apps)} paquete(s) en cola.")
        self._append_history("Escaneo", returncode, f"{len(apps)} paquetes detectados.")

    def upgrade_selected(self):
        if self.is_busy:
            return
        selected_ids = [
            key
            for key, var in self.check_vars.items()
            if var.get() and self.apps_by_key.get(key, {}).get("id")
        ]
        if not selected_ids:
            self.log("[WARN] No hay paquetes seleccionados con ID válido.", WARN_COLOR)
            return

        self._set_busy(True, f"Actualizando {len(selected_ids)} paquete(s) seleccionado(s)...")
        self.progress_bar.set(0.05)
        threading.Thread(target=self._upgrade_batch_worker, args=(selected_ids,), daemon=True).start()

    def upgrade_single(self, pkg_id: str, pkg_name: str):
        if self.is_busy:
            return
        self._set_busy(True, f"Actualizando {pkg_name}...")
        self.progress_bar.set(0.2)
        threading.Thread(target=self._upgrade_batch_worker, args=([pkg_id],), daemon=True).start()

    def upgrade_all(self):
        if self.is_busy:
            return
        self._set_busy(True, "Ejecutando actualización masiva (winget upgrade --all)...")
        self.progress_bar.set(0.08)
        self.log("[EXEC] Iniciando winget upgrade --all...")
        threading.Thread(target=self._upgrade_all_worker, daemon=True).start()

    def _upgrade_batch_worker(self, pkg_ids: list[str]):
        total = len(pkg_ids)
        completed_items = []
        last_rc = 0
        flags = self._build_winget_common_flags(True)

        for idx, pid in enumerate(pkg_ids, start=1):
            label = self.apps_by_key.get(pid, {}).get("name", pid)
            ver_txt = self.apps_by_key.get(pid, {}).get("version", "")
            self.after(0, self._upsert_update_row, pid, label, ver_txt, "Actualizando")
            self.after(0, self.status_label.configure, {"text": f"({idx}/{total}) Actualizando {label}..."})
            self.after(0, self.progress_bar.set, (idx - 0.5) / total)

            cmd = ["winget", "upgrade", "--id", pid, "--exact", *flags]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            last_rc = proc.returncode
            completed_items.append(pid)
            self.after(0, self.log, f"[{idx}/{total}] {label} -> código {proc.returncode}")
            self.after(
                0,
                self._upsert_update_row,
                pid,
                label,
                ver_txt,
                "Listo" if proc.returncode == 0 else "Revisar",
            )
            self.after(0, self.progress_bar.set, idx / total)

        self.after(0, self._set_busy, False, "Actualización por selección finalizada.", ACCENT)
        self.after(
            0,
            self._append_history,
            "Actualizar selección",
            last_rc,
            f"{total} paquete(s) procesados.",
            completed_items,
        )

    def _upgrade_all_worker(self):
        cmd = ["winget", "upgrade", "--all", *self._build_winget_common_flags(True)]
        if self.config_data.get("include_unknown", False):
            cmd.append("--include-unknown")

        found_re = re.compile(
            r"^\((\d+)/(\d+)\)\s+(?:Encontrado|Found)\s+(.+?)\s+\[([^\]]+)\]\s+(?:Versi[óo]n|Version)\s+(.+)$",
            re.IGNORECASE,
        )
        installed_re = re.compile(
            r"^(?:Instalado correctamente|Successfully installed)$",
            re.IGNORECASE,
        )

        current_key = None
        seen_packages = []

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

            if proc.stdout:
                for raw_line in proc.stdout:
                    clean = self._clean_line(raw_line)
                    if not clean:
                        continue

                    if clean.lower().startswith(("descargando ", "downloading ")):
                        self.after(0, self.status_label.configure, {"text": clean[:90]})
                        continue

                    m = found_re.match(clean)
                    if m:
                        idx_s, tot_s, name, pkg_id, ver = m.groups()
                        idx_n = int(idx_s)
                        tot_n = max(1, int(tot_s))
                        pkg_id = pkg_id.strip()
                        name = name.strip()

                        if self._is_ignored(pkg_id, name):
                            self.after(0, self.log, f"[SKIP] Ignorado: {name} [{pkg_id}]", WARN_COLOR)
                            continue

                        current_key = pkg_id
                        seen_packages.append(pkg_id)
                        prog = min(0.98, idx_n / tot_n)
                        self.after(0, self.progress_bar.set, prog)
                        self.after(0, self.status_label.configure, {"text": f"({idx_n}/{tot_n}) {name}"})
                        self.after(
                            0,
                            self._upsert_update_row,
                            pkg_id,
                            name,
                            f"v{ver.strip()}",
                            "Actualizando",
                        )
                        self.after(0, self.log, f"→ {name} [{pkg_id}] v{ver.strip()}")
                        continue

                    if installed_re.match(clean) and current_key and current_key in self.apps_by_key:
                        info = self.apps_by_key[current_key]
                        self.after(
                            0,
                            self._upsert_update_row,
                            current_key,
                            info["name"],
                            info["version"],
                            "Listo",
                        )
                        self.after(0, self.log, f"✓ {info['name']} actualizado.", ACCENT)
                        continue

                    self.after(0, self.log, clean)

            proc.wait()
            self.after(0, self._on_upgrade_all_done, proc.returncode, seen_packages)
        except Exception as exc:
            self.after(0, self._on_fatal_error, f"Error en actualización masiva: {exc}", "Actualizar todo")

    def _on_upgrade_all_done(self, returncode: int, seen_packages: list[str]):
        self.progress_bar.set(1.0)
        color = ACCENT if returncode == 0 else WARN_COLOR
        self.log(
            f"[DONE] Actualización masiva finalizada (código {returncode}).",
            color,
        )
        self._set_busy(False, "Ciclo masivo completado.", color)
        self._append_history(
            "Actualizar todo",
            returncode,
            f"{len(seen_packages)} paquete(s) detectados en sesión.",
            seen_packages,
        )

    # * Pestaña Instalar
    def search_packages(self):
        query = self.search_entry.get().strip()
        if not query or self.is_busy:
            return
        self._set_busy(True, f"Buscando '{query}' en winget...")
        self.progress_bar.set(0.4)
        threading.Thread(target=self._search_worker, args=(query,), daemon=True).start()

    def _search_worker(self, query: str):
        cmd = ["winget", "search", query, *self._build_winget_common_flags(False)]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        results = []
        lines = [self._clean_line(l) for l in (proc.stdout or "").splitlines() if self._clean_line(l)]
        sep_idx = next((i for i, l in enumerate(lines) if re.fullmatch(r"[- ]{6,}", l) and "-" in l), None)
        if sep_idx is not None:
            for l in lines[sep_idx + 1 :]:
                cols = re.split(r"\s{2,}", l)
                if len(cols) >= 2:
                    results.append(
                        {"name": cols[0], "id": cols[1], "ver": cols[2] if len(cols) >= 3 else ""}
                    )
        self.after(0, self._render_search_results, query, results)

    def _render_search_results(self, query: str, results: list[dict]):
        for w in self.search_scroll.winfo_children():
            w.destroy()
        self.progress_bar.set(1.0 if results else 0.0)
        self._set_busy(False, f"{len(results)} resultado(s) para '{query}'.")

        if not results:
            ctk.CTkLabel(
                self.search_scroll,
                text=f"Sin resultados para '{query}'.",
                font=ctk.CTkFont(family="Consolas", size=12),
                text_color=TEXT_MUTED,
            ).pack(pady=24)
            return

        for item in results[:25]:
            row = ctk.CTkFrame(self.search_scroll, fg_color=BG_ROW, corner_radius=8)
            row.pack(fill="x", pady=3, padx=4)
            ctk.CTkLabel(
                row,
                text=f"{item['name']}  ({item['id']})",
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
                text_color=TEXT_MAIN,
                anchor="w",
                wraplength=460,
                justify="left",
            ).pack(side="left", padx=10, pady=6, fill="x", expand=True)

            ctk.CTkButton(
                row,
                text="INSTALAR",
                width=92,
                height=28,
                font=ctk.CTkFont(family="Consolas", size=10, weight="bold"),
                fg_color=ACCENT,
                hover_color="#38FF6E",
                text_color=BG_MAIN,
                command=lambda pid=item["id"], pname=item["name"]: self.install_package(pid, pname),
            ).pack(side="right", padx=10, pady=6)

            if item["ver"]:
                ctk.CTkLabel(
                    row,
                    text=item["ver"],
                    font=ctk.CTkFont(family="Consolas", size=10),
                    text_color=TEXT_MUTED,
                ).pack(side="right", padx=6)

    def install_package(self, pkg_id: str, pkg_name: str):
        if self.is_busy:
            return
        self._set_busy(True, f"Instalando {pkg_name} [{pkg_id}]...")
        self.progress_bar.set(0.35)
        threading.Thread(target=self._install_worker, args=(pkg_id, pkg_name), daemon=True).start()

    def _install_worker(self, pkg_id: str, pkg_name: str):
        cmd = ["winget", "install", "--id", pkg_id, "--exact", *self._build_winget_common_flags(True)]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.after(0, self.progress_bar.set, 1.0)
        self.after(
            0,
            self.log,
            f"[INSTALL] {pkg_name} [{pkg_id}] -> código {proc.returncode}",
            ACCENT if proc.returncode == 0 else WARN_COLOR,
        )
        self.after(0, self._set_busy, False, f"Instalación finalizada ({pkg_name}).")
        self.after(0, self._append_history, "Instalar", proc.returncode, f"{pkg_name} [{pkg_id}]", [pkg_id])

    # * Respaldo (winget export / import)
    def _get_backup_dir(self) -> Path:
        folder = BASE_DIR / self.config_data.get("export_dir", "backups")
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def export_packages(self):
        if self.is_busy:
            return
        out_file = (
            self._get_backup_dir()
            / f"winget_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )
        self._set_busy(True, f"Exportando paquetes a {out_file.name}...")
        self.progress_bar.set(0.4)
        threading.Thread(target=self._export_worker, args=(out_file,), daemon=True).start()

    def _export_worker(self, out_file: Path):
        cmd = ["winget", "export", "-o", str(out_file), "--accept-source-agreements"]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.after(0, self.progress_bar.set, 1.0)
        self.after(
            0,
            self.log,
            f"[EXPORT] {out_file.name} -> código {proc.returncode}",
            ACCENT if proc.returncode == 0 else WARN_COLOR,
        )
        self.after(0, self._set_busy, False, f"Respaldo guardado en {out_file.name}.")
        self.after(0, self._append_history, "Exportar", proc.returncode, out_file.name, [str(out_file)])

    def import_latest_backup(self):
        if self.is_busy:
            return
        files = sorted(self._get_backup_dir().glob("winget_backup_*.json"), reverse=True)
        if not files:
            self.log("[WARN] No hay archivos de respaldo en la carpeta de backups.", WARN_COLOR)
            return
        latest = files[0]
        self._set_busy(True, f"Importando desde {latest.name}...")
        self.progress_bar.set(0.3)
        threading.Thread(target=self._import_worker, args=(latest,), daemon=True).start()

    def _import_worker(self, backup_file: Path):
        cmd = ["winget", "import", "-i", str(backup_file), *self._build_winget_common_flags(True)]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.after(0, self.progress_bar.set, 1.0)
        self.after(
            0,
            self.log,
            f"[IMPORT] {backup_file.name} -> código {proc.returncode}",
            ACCENT if proc.returncode == 0 else WARN_COLOR,
        )
        self.after(0, self._set_busy, False, "Importación finalizada.")
        self.after(0, self._append_history, "Importar", proc.returncode, backup_file.name, [str(backup_file)])

    def _on_fatal_error(self, msg: str, action: str):
        self.progress_bar.set(0)
        self.log(f"[ERR] {msg}", ERR_COLOR)
        self._set_busy(False, "Error en ejecución.", ERR_COLOR)
        self._append_history(action, 1, msg)


if __name__ == "__main__":
    app = UltraTApp()
    app.mainloop()