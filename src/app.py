import asyncio
import os
import queue
import sys
import threading
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk
import pyperclip

import theme
from core import (
    LinkItem,
    cleanup_stale_profile_processes,
    fetch_fitgirl_links,
    get_profile_dir,
    grab_direct_links,
    silence_pipe_teardown_noise,
    suggest_txt_filename,
)


class App(ctk.CTk):
    def __init__(self) -> None:
        theme.enable_dpi_awareness()
        super().__init__()
        sys.unraisablehook = silence_pipe_teardown_noise

        ctk.set_appearance_mode("light")
        self.configure(fg_color=theme.BG)

        self.title("FitGirl Direct Link Grabber")
        self.geometry("1040x820")
        self.minsize(900, 700)

        self._apply_window_icon()
        self.after(250, self._apply_window_icon)

        self.ui_queue: queue.Queue = queue.Queue()
        self.items: list[LinkItem] = []
        self.row_widgets: dict[str, dict] = {}
        self.game_title: str = "FitGirl_Repack"
        self.is_fetching: bool = False
        self.is_running: bool = False
        self.cancel_event = threading.Event()
        self.active_browser = None
        self.active_tab: str = "links"
        self._copy_reset_after_id = None

        self._build_ui()
        self._update_counters_and_buttons()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(50, self._drain_queue)

    def _apply_window_icon(self) -> None:
        ico_path = theme.resource_path(os.path.join("assets", "icons", "fitgirl-icon.ico"))
        if os.path.isfile(ico_path):
            try:
                self.iconbitmap(ico_path)
            except Exception:
                pass

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=3)
        self.grid_rowconfigure(4, weight=2)

        # --- Section 1: Deep Midnight Indigo Hero URL Card ---
        top_card = ctk.CTkFrame(
            self,
            fg_color=theme.HERO_BG,
            border_width=0,
            corner_radius=theme.RADIUS_CARD,
        )
        top_card.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=theme.SPACE_MD,
            pady=(14, 6),
        )
        top_card.grid_columnconfigure(0, weight=1)

        self.url_entry = ctk.CTkEntry(
            top_card,
            placeholder_text="Paste FitGirl game page URL (https://fitgirl-repacks.site/...)",
            placeholder_text_color=theme.TEXT_MUTED,
            fg_color="#FFFFFF",
            border_width=0,
            text_color=theme.TEXT,
            corner_radius=theme.RADIUS_CONTROL,
            height=theme.INPUT_HEIGHT,
            font=theme.FONT_BODY,
        )
        self.url_entry.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=(14, 10),
            pady=14,
        )
        self.url_entry.bind("<Return>", lambda _event: self._start_fetch())

        self.fetch_btn = ctk.CTkButton(
            top_card,
            text="Fetch Links",
            width=144,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            compound="left",
            command=self._start_fetch,
        )
        theme.style_button(self.fetch_btn, "hero_gold", enabled=True, icon_name="link")
        self.fetch_btn.grid(
            row=0,
            column=1,
            padx=(0, 14),
            pady=14,
        )

        # --- Section 2: Game Info & Toolbar Card ---
        toolbar_card = ctk.CTkFrame(
            self,
            fg_color=theme.CARD,
            border_width=1,
            border_color=theme.BORDER,
            corner_radius=theme.RADIUS_CARD,
        )
        toolbar_card.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=theme.SPACE_MD,
            pady=6,
        )
        toolbar_card.grid_columnconfigure(0, weight=1)

        # Row 0: Game Title + Solid High-Contrast Stat Badges
        header_row = ctk.CTkFrame(toolbar_card, fg_color="transparent")
        header_row.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=theme.SPACE_MD,
            pady=(14, 8),
        )
        header_row.grid_columnconfigure(0, weight=1)

        self.title_label = ctk.CTkLabel(
            header_row,
            text="No game loaded",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT,
            anchor="w",
        )
        self.title_label.grid(row=0, column=0, sticky="w", padx=(0, theme.SPACE_MD))

        badges_box = ctk.CTkFrame(header_row, fg_color="transparent")
        badges_box.grid(row=0, column=1, sticky="e")

        self.selected_badge = self._make_badge(
            badges_box, "Selected: 0 / 0", theme.BADGE_SELECTED_BG, theme.BADGE_SELECTED_FG
        )
        self.selected_badge.pack(side="left", padx=(0, theme.SPACE_SM))

        self.grabbed_badge = self._make_badge(
            badges_box, "Grabbed: 0", theme.BADGE_GRABBED_BG, theme.BADGE_GRABBED_FG
        )
        self.grabbed_badge.pack(side="left", padx=(0, theme.SPACE_SM))

        self.failed_badge = self._make_badge(
            badges_box, "Failed: 0", theme.BADGE_FAILED_BG, theme.BADGE_FAILED_FG
        )
        self.failed_badge.pack(side="left")

        # Row 1: Soft Periwinkle Secondary Buttons + Search Filter Input
        controls_row = ctk.CTkFrame(toolbar_card, fg_color="transparent")
        controls_row.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=theme.SPACE_MD,
            pady=(4, 14),
        )
        controls_row.grid_columnconfigure(0, weight=1)

        left_btns = ctk.CTkFrame(controls_row, fg_color="transparent")
        left_btns.grid(row=0, column=0, sticky="w")

        self.select_all_btn = ctk.CTkButton(
            left_btns,
            text="Select All",
            width=98,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            command=self._select_all,
        )
        self.select_all_btn.pack(side="left", padx=(0, theme.SPACE_SM))

        self.deselect_all_btn = ctk.CTkButton(
            left_btns,
            text="Deselect All",
            width=112,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            command=self._deselect_all,
        )
        self.deselect_all_btn.pack(side="left", padx=(0, theme.SPACE_SM))

        self.required_only_btn = ctk.CTkButton(
            left_btns,
            text="Required Only",
            width=124,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            command=self._select_required_only,
        )
        self.required_only_btn.pack(side="left")

        search_box = ctk.CTkFrame(
            controls_row,
            fg_color=theme.CARD,
            border_width=1,
            border_color=theme.INPUT_BORDER,
            corner_radius=theme.RADIUS_CONTROL,
            height=theme.INPUT_HEIGHT,
            width=260,
        )
        search_box.grid(row=0, column=1, sticky="e")
        search_box.grid_propagate(False)
        search_box.grid_columnconfigure(1, weight=1)
        search_box.grid_rowconfigure(0, weight=1)

        search_icon = ctk.CTkLabel(
            search_box,
            text="",
            image=theme.load_icon("search", theme.TEXT_MUTED, (15, 15)),
            width=20,
        )
        search_icon.grid(row=0, column=0, padx=(10, 4), pady=2)

        self.filter_entry = ctk.CTkEntry(
            search_box,
            placeholder_text="Filter filenames...",
            placeholder_text_color=theme.TEXT_MUTED,
            fg_color="transparent",
            border_width=0,
            text_color=theme.TEXT,
            font=theme.FONT_BODY,
            height=34,
        )
        self.filter_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=2)
        self.filter_entry.bind("<KeyRelease>", lambda _event: self._apply_filter())

        # --- Section 3: File List Card (Royal Indigo Header Bar + White Body) ---
        list_card = ctk.CTkFrame(
            self,
            fg_color=theme.CARD,
            border_width=1,
            border_color=theme.BORDER,
            corner_radius=theme.RADIUS_CARD,
        )
        list_card.grid(
            row=2,
            column=0,
            sticky="nsew",
            padx=theme.SPACE_MD,
            pady=6,
        )
        list_card.grid_columnconfigure(0, weight=1)
        list_card.grid_rowconfigure(1, weight=1)

        list_header = ctk.CTkFrame(
            list_card,
            fg_color=theme.HEADER_ACCENT_BG,
            corner_radius=theme.RADIUS_CARD - 2,
            height=44,
        )
        list_header.grid(row=0, column=0, sticky="ew", padx=2, pady=(2, 0))
        list_header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            list_header,
            text="",
            image=theme.load_icon("folder", "#FFFFFF", (16, 16)),
            width=20,
        ).grid(row=0, column=0, padx=(14, 6), pady=11)

        ctk.CTkLabel(
            list_header,
            text="Files to Grab",
            font=theme.FONT_HEADING,
            text_color="#FFFFFF",
            anchor="w",
        ).grid(row=0, column=1, sticky="w", pady=11)

        self.list_count_label = ctk.CTkLabel(
            list_header,
            text="",
            font=theme.FONT_CAPTION,
            text_color="#E0E7FF",
            anchor="e",
        )
        self.list_count_label.grid(row=0, column=2, sticky="e", padx=(0, 14), pady=11)

        self.list_frame = ctk.CTkScrollableFrame(
            list_card,
            height=220,
            fg_color="transparent",
            scrollbar_button_color=theme.SCROLLBAR_FG,
            scrollbar_button_hover_color=theme.SCROLLBAR_HOVER,
        )
        self.list_frame.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=theme.SPACE_SM,
            pady=theme.SPACE_SM,
        )
        self._render_empty_state()

        # --- Section 4: Actions & Progress Card ---
        action_card = ctk.CTkFrame(
            self,
            fg_color=theme.CARD,
            border_width=1,
            border_color=theme.BORDER,
            corner_radius=theme.RADIUS_CARD,
        )
        action_card.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=theme.SPACE_MD,
            pady=6,
        )
        action_card.grid_columnconfigure(3, weight=1)

        self.grab_btn = ctk.CTkButton(
            action_card,
            text="Grab Direct Links",
            width=170,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            compound="left",
            command=self._start_grab,
        )
        self.grab_btn.grid(
            row=0,
            column=0,
            padx=(theme.SPACE_MD, theme.SPACE_SM),
            pady=(12, 8),
        )

        self.retry_btn = ctk.CTkButton(
            action_card,
            text="Retry Failed",
            width=136,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            compound="left",
            command=self._retry_failed,
        )
        self.retry_btn.grid(
            row=0,
            column=1,
            padx=(0, theme.SPACE_SM),
            pady=(12, 8),
        )

        self.stop_btn = ctk.CTkButton(
            action_card,
            text="Stop",
            width=96,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            compound="left",
            command=self._stop_grab,
        )
        self.stop_btn.grid(
            row=0,
            column=2,
            padx=(0, theme.SPACE_MD),
            pady=(12, 8),
        )

        progress_box = ctk.CTkFrame(action_card, fg_color="transparent")
        progress_box.grid(
            row=0,
            column=3,
            sticky="ew",
            padx=(0, theme.SPACE_MD),
            pady=(12, 8),
        )
        progress_box.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(
            progress_box,
            height=6,
            corner_radius=3,
            fg_color=theme.PROGRESS_TRACK,
            progress_color=theme.PROGRESS_TRACK,
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 12))

        self.progress_label = ctk.CTkLabel(
            progress_box,
            text="0 / 0",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_MUTED,
            width=54,
            anchor="e",
        )
        self.progress_label.grid(row=0, column=1, sticky="e")

        status_row = ctk.CTkFrame(action_card, fg_color="transparent")
        status_row.grid(
            row=1,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=theme.SPACE_MD,
            pady=(0, 10),
        )
        status_row.grid_columnconfigure(0, weight=1)

        status_left = ctk.CTkFrame(status_row, fg_color="transparent")
        status_left.grid(row=0, column=0, sticky="w", padx=(0, theme.SPACE_MD))

        self.status_dot = ctk.CTkFrame(
            status_left,
            width=8,
            height=8,
            corner_radius=4,
            fg_color=theme.SUCCESS,
        )
        self.status_dot.pack(side="left", padx=(0, 8))

        self.status_label = ctk.CTkLabel(
            status_left,
            text="Ready",
            text_color=theme.TEXT_MUTED,
            font=theme.FONT_CAPTION,
            anchor="w",
        )
        self.status_label.pack(side="left")

        tip_label = ctk.CTkLabel(
            status_row,
            text="Direct links expire after a few hours — paste into JDownloader soon.",
            text_color=theme.TEXT_MUTED,
            font=theme.FONT_CAPTION,
            anchor="e",
        )
        tip_label.grid(row=0, column=1, sticky="e")

        # --- Section 5: Output Card (Tinted Header Strip + Deep Navy Active Tab Pill) ---
        output_card = ctk.CTkFrame(
            self,
            fg_color=theme.CARD,
            border_width=1,
            border_color=theme.BORDER,
            corner_radius=theme.RADIUS_CARD,
        )
        output_card.grid(
            row=4,
            column=0,
            sticky="nsew",
            padx=theme.SPACE_MD,
            pady=(6, 14),
        )
        output_card.grid_columnconfigure(0, weight=1)
        output_card.grid_rowconfigure(2, weight=1)

        output_header = ctk.CTkFrame(
            output_card,
            fg_color=theme.OUTPUT_HEADER_BG,
            corner_radius=theme.RADIUS_CARD - 2,
        )
        output_header.grid(row=0, column=0, sticky="ew", padx=2, pady=(2, 0))
        output_header.grid_columnconfigure(0, weight=1)

        tabs_left = ctk.CTkFrame(output_header, fg_color="transparent")
        tabs_left.grid(row=0, column=0, sticky="w", padx=12, pady=8)

        self.tab_links_btn = ctk.CTkButton(
            tabs_left,
            text="Direct Links",
            width=120,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            command=lambda: self._select_tab("links"),
        )
        self.tab_links_btn.pack(side="left", padx=(0, 8))

        self.tab_log_btn = ctk.CTkButton(
            tabs_left,
            text="Activity Log",
            width=120,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            command=lambda: self._select_tab("log"),
        )
        self.tab_log_btn.pack(side="left")

        actions_right = ctk.CTkFrame(output_header, fg_color="transparent")
        actions_right.grid(row=0, column=1, sticky="e", padx=12, pady=8)

        self.copy_btn = ctk.CTkButton(
            actions_right,
            text="Copy",
            width=100,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            compound="left",
            command=self._copy_all_links,
        )
        self.copy_btn.pack(side="left", padx=(0, theme.SPACE_SM))

        self.save_btn = ctk.CTkButton(
            actions_right,
            text="Save .txt",
            width=112,
            height=theme.BTN_HEIGHT,
            corner_radius=theme.RADIUS_CONTROL,
            font=theme.FONT_BODY_BOLD,
            compound="left",
            command=self._save_as_txt,
        )
        self.save_btn.pack(side="left")

        # 1px divider between Output header strip and body
        ctk.CTkFrame(
            output_card,
            height=1,
            fg_color=theme.DIVIDER,
            corner_radius=0,
        ).grid(row=1, column=0, sticky="ew", padx=1)

        self.links_textbox = ctk.CTkTextbox(
            output_card,
            height=136,
            wrap="none",
            font=theme.FONT_MONO_BODY,
            fg_color=theme.SURFACE,
            text_color=theme.TEXT,
            border_width=1,
            border_color=theme.INPUT_BORDER,
            corner_radius=theme.RADIUS_CONTROL,
            scrollbar_button_color=theme.SCROLLBAR_FG,
            scrollbar_button_hover_color=theme.SCROLLBAR_HOVER,
        )
        self.links_textbox.grid(
            row=2,
            column=0,
            sticky="nsew",
            padx=theme.SPACE_MD,
            pady=12,
        )
        self.links_textbox.configure(state="disabled")

        self.log_textbox = ctk.CTkTextbox(
            output_card,
            height=136,
            wrap="word",
            font=theme.FONT_MONO_BODY,
            fg_color=theme.SURFACE,
            text_color=theme.TEXT,
            border_width=1,
            border_color=theme.INPUT_BORDER,
            corner_radius=theme.RADIUS_CONTROL,
            scrollbar_button_color=theme.SCROLLBAR_FG,
            scrollbar_button_hover_color=theme.SCROLLBAR_HOVER,
        )
        self.log_textbox.grid(
            row=2,
            column=0,
            sticky="nsew",
            padx=theme.SPACE_MD,
            pady=12,
        )
        self.log_textbox.configure(state="disabled")

        self._select_tab("links")

    # --- UI Helpers ---

    def _make_badge(self, parent, text: str, bg: str, fg: str) -> ctk.CTkLabel:
        return ctk.CTkLabel(
            parent,
            text=f"  {text}  ",
            fg_color=bg,
            text_color=fg,
            corner_radius=theme.RADIUS_BADGE,
            font=theme.FONT_BADGE,
            height=26,
        )

    def _set_badge(self, badge: ctk.CTkLabel, text: str, bg: str, fg: str) -> None:
        badge.configure(text=f"  {text}  ", fg_color=bg, text_color=fg)

    def _set_status(self, message: str, dot_color: str, text_color: str | None = None) -> None:
        self.status_dot.configure(fg_color=dot_color)
        self.status_label.configure(text=message, text_color=text_color or theme.TEXT_MUTED)

    def _set_progress(self, fraction: float) -> None:
        clamped = max(0.0, min(1.0, fraction))
        self.progress_bar.set(clamped)
        self.progress_bar.configure(
            progress_color=theme.PROGRESS_FILL if clamped > 0 else theme.PROGRESS_TRACK
        )

    def _select_tab(self, tab_key: str) -> None:
        self.active_tab = tab_key
        if tab_key == "links":
            self.log_textbox.grid_remove()
            self.links_textbox.grid()
            self.tab_links_btn.configure(
                fg_color=theme.HERO_BG,
                hover_color=theme.HERO_HOVER,
                text_color="#FFFFFF",
            )
            self.tab_log_btn.configure(
                fg_color="transparent",
                hover_color="#E2E8F0",
                text_color="#334155",
            )
        else:
            self.links_textbox.grid_remove()
            self.log_textbox.grid()
            self.tab_log_btn.configure(
                fg_color=theme.HERO_BG,
                hover_color=theme.HERO_HOVER,
                text_color="#FFFFFF",
            )
            self.tab_links_btn.configure(
                fg_color="transparent",
                hover_color="#E2E8F0",
                text_color="#334155",
            )

    def _render_empty_state(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()

        empty_box = ctk.CTkFrame(
            self.list_frame,
            fg_color=theme.EMPTY_BOX_BG,
            border_width=1,
            border_color=theme.INPUT_BORDER,
            corner_radius=10,
        )
        empty_box.pack(expand=True, fill="both", padx=8, pady=6)

        inner = ctk.CTkFrame(empty_box, fg_color="transparent")
        inner.pack(expand=True, pady=24)

        icon_pill = ctk.CTkFrame(
            inner,
            fg_color="#E0E7FF",
            corner_radius=10,
            width=48,
            height=48,
        )
        icon_pill.pack(pady=(0, 10))
        icon_pill.pack_propagate(False)

        ctk.CTkLabel(
            icon_pill,
            text="",
            image=theme.load_icon("inbox", theme.ACCENT, (24, 24)),
        ).pack(expand=True)

        ctk.CTkLabel(
            inner,
            text="No files loaded yet",
            font=theme.FONT_HEADING,
            text_color=theme.TEXT,
        ).pack(pady=(0, 4))

        ctk.CTkLabel(
            inner,
            text="Paste a FitGirl game page URL above and click Fetch Links.",
            font=theme.FONT_BODY,
            text_color=theme.TEXT_MUTED,
        ).pack()

    def _bind_row_hover(self, row: ctk.CTkFrame, children: list) -> None:
        def on_enter(_event) -> None:
            row.configure(fg_color=theme.SURFACE_HOVER)

        def on_leave(_event) -> None:
            x, y = self.winfo_pointerxy()
            rx, ry = row.winfo_rootx(), row.winfo_rooty()
            rw, rh = row.winfo_width(), row.winfo_height()
            if not (rx <= x <= rx + rw and ry <= y <= ry + rh):
                row.configure(fg_color=theme.SURFACE)

        row.bind("<Enter>", on_enter)
        row.bind("<Leave>", on_leave)
        for child in children:
            child.bind("<Enter>", on_enter)
            child.bind("<Leave>", on_leave)

    # --- Logging & Queue Processing ---

    def _enqueue(self, kind: str, payload) -> None:
        self.ui_queue.put((kind, payload))

    def _drain_queue(self) -> None:
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "log":
                    level, message = payload
                    self._append_log(level, message)
                    if level == "warn":
                        self._set_status(message, theme.WARNING, "#B45309")
                    elif level == "error":
                        self._set_status(message, theme.DANGER, "#DC2626")
                    elif level == "success":
                        self._set_status(message, theme.SUCCESS, "#15803D")
                    elif level == "info":
                        self._set_status(message, theme.ACCENT, theme.TEXT_MUTED)
                elif kind == "fetch_ok":
                    game_title, items = payload
                    self._on_fetch_success(game_title, items)
                elif kind == "fetch_err":
                    self._on_fetch_error(payload)
                elif kind == "item_update":
                    self._update_item_row(payload)
                    self._refresh_direct_links_box()
                    self._update_counters_and_buttons()
                elif kind == "progress":
                    done_count, total = payload
                    self._set_progress(done_count / total if total else 0.0)
                    self.progress_label.configure(text=f"{done_count} / {total}")
                elif kind == "grab_done":
                    self._on_grab_finished(payload)
        except queue.Empty:
            pass
        finally:
            if self.winfo_exists():
                self.after(50, self._drain_queue)

    def _append_log(self, level: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {level.upper():<7} | {message}\n"
        self.log_textbox.configure(state="normal")
        self.log_textbox.insert("end", line)
        self.log_textbox.see("end")
        self.log_textbox.configure(state="disabled")

    # --- Step 1: Fetch Links ---

    def _start_fetch(self) -> None:
        if self.is_fetching or self.is_running:
            return
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Please paste a FitGirl game page URL first.")
            return

        self.is_fetching = True
        self.fetch_btn.configure(text="Fetching...")
        theme.style_button(self.fetch_btn, "hero_gold", enabled=False, icon_name="link")
        self._set_status("Fetching links from page...", theme.ACCENT, theme.ACCENT)
        self._append_log("info", f"Fetching links from: {url}")

        def worker() -> None:
            try:
                title, items = fetch_fitgirl_links(url)
                self._enqueue("fetch_ok", (title, items))
            except Exception as exc:
                self._enqueue("fetch_err", str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_fetch_success(self, game_title: str, items: list[LinkItem]) -> None:
        self.is_fetching = False
        self.fetch_btn.configure(text="Fetch Links")

        self.game_title = game_title
        self.items = items
        self.title_label.configure(text=game_title)
        self._set_progress(0.0)
        self.progress_label.configure(text=f"0 / {len(items)}")

        self._populate_checklist()
        self._refresh_direct_links_box()
        self._update_counters_and_buttons()

        msg = f"Loaded {len(items)} link(s) for {game_title}."
        self._append_log("success", msg)
        self._set_status(msg, theme.SUCCESS, "#15803D")

    def _on_fetch_error(self, err_msg: str) -> None:
        self.is_fetching = False
        self.fetch_btn.configure(text="Fetch Links")
        self._update_counters_and_buttons()
        self._append_log("error", err_msg)
        self._set_status(err_msg, theme.DANGER, "#DC2626")
        messagebox.showerror("Fetch Failed", err_msg)

    # --- Step 2 & 3: Checklist Population & Filtering ---

    def _populate_checklist(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()
        self.row_widgets.clear()

        if not self.items:
            self._render_empty_state()
            self.list_count_label.configure(text="")
            return

        self.list_count_label.configure(text=f"{len(self.items)} file(s)")

        for item in self.items:
            row = ctk.CTkFrame(
                self.list_frame,
                fg_color=theme.SURFACE,
                border_width=1,
                border_color=theme.DIVIDER,
                corner_radius=theme.RADIUS_CONTROL,
            )
            row.pack(fill="x", padx=theme.SPACE_SM, pady=theme.SPACE_XS)

            var = ctk.BooleanVar(value=True)
            cb = ctk.CTkCheckBox(
                row,
                text=item.display_name,
                variable=var,
                font=theme.FONT_BODY,
                text_color=theme.TEXT,
                fg_color=theme.ACCENT,
                hover_color=theme.ACCENT_HOVER,
                border_color=theme.INPUT_BORDER,
                checkmark_color="#FFFFFF",
                corner_radius=5,
                command=self._update_counters_and_buttons,
            )
            cb.pack(side="left", padx=(12, 8), pady=10)

            hover_targets = [cb]

            if item.is_optional:
                opt_badge = self._make_badge(
                    row, "Optional", theme.BADGE_WARNING_BG, theme.BADGE_WARNING_FG
                )
                opt_badge.pack(side="left", padx=(0, 8), pady=8)
                hover_targets.append(opt_badge)

            bg, fg = theme.STATUS_BADGE_STYLES.get(
                item.status, (theme.BADGE_MUTED_BG, theme.BADGE_MUTED_FG)
            )
            status_lbl = self._make_badge(row, item.status, bg, fg)
            status_lbl.pack(side="right", padx=12, pady=8)
            hover_targets.append(status_lbl)

            self._bind_row_hover(row, hover_targets)

            self.row_widgets[item.source_url] = {
                "frame": row,
                "var": var,
                "checkbox": cb,
                "status_label": status_lbl,
            }

        self._apply_filter()

    def _apply_filter(self) -> None:
        query = self.filter_entry.get().strip().lower()
        visible = 0
        for item in self.items:
            widgets = self.row_widgets.get(item.source_url)
            if not widgets:
                continue
            frame = widgets["frame"]
            matches = (not query) or (query in item.display_name.lower())
            if matches:
                visible += 1
                if not frame.winfo_ismapped():
                    frame.pack(fill="x", padx=theme.SPACE_SM, pady=theme.SPACE_XS)
            else:
                if frame.winfo_ismapped():
                    frame.pack_forget()

        if self.items:
            if query:
                self.list_count_label.configure(text=f"Showing {visible} of {len(self.items)}")
            else:
                self.list_count_label.configure(text=f"{len(self.items)} file(s)")

    def _select_all(self) -> None:
        if self.is_running:
            return
        for item in self.items:
            w = self.row_widgets.get(item.source_url)
            if w:
                w["var"].set(True)
        self._update_counters_and_buttons()

    def _deselect_all(self) -> None:
        if self.is_running:
            return
        for item in self.items:
            w = self.row_widgets.get(item.source_url)
            if w:
                w["var"].set(False)
        self._update_counters_and_buttons()

    def _select_required_only(self) -> None:
        if self.is_running:
            return
        for item in self.items:
            w = self.row_widgets.get(item.source_url)
            if w:
                w["var"].set(not item.is_optional)
        self._update_counters_and_buttons()

    def _update_item_row(self, item: LinkItem) -> None:
        w = self.row_widgets.get(item.source_url)
        if not w:
            return
        text = item.status
        if item.status == "Grabbing":
            text = "Grabbing..."
        elif item.status == "Failed" and item.error:
            short_err = item.error if len(item.error) <= 34 else item.error[:31] + "..."
            text = f"Failed: {short_err}"
        bg, fg = theme.STATUS_BADGE_STYLES.get(
            item.status, (theme.BADGE_MUTED_BG, theme.BADGE_MUTED_FG)
        )
        self._set_badge(w["status_label"], text, bg, fg)

    def _update_counters_and_buttons(self) -> None:
        total = len(self.items)
        selected = sum(
            1
            for item in self.items
            if (w := self.row_widgets.get(item.source_url)) and w["var"].get()
        )
        grabbed = sum(1 for item in self.items if item.status == "Done" and item.direct_url)
        failed = sum(1 for item in self.items if item.status == "Failed")

        self._set_badge(
            self.selected_badge,
            f"Selected: {selected} / {total}",
            theme.BADGE_SELECTED_BG,
            theme.BADGE_SELECTED_FG,
        )
        self._set_badge(
            self.grabbed_badge,
            f"Grabbed: {grabbed}",
            theme.BADGE_GRABBED_BG,
            theme.BADGE_GRABBED_FG,
        )
        self._set_badge(
            self.failed_badge,
            f"Failed: {failed}",
            theme.BADGE_FAILED_BG,
            theme.BADGE_FAILED_FG,
        )

        self.retry_btn.configure(text=f"Retry Failed ({failed})" if failed > 0 else "Retry Failed")

        if self.is_running:
            theme.style_button(self.grab_btn, "primary", enabled=False, icon_name="play")
            theme.style_button(self.retry_btn, "outline_warning", enabled=False, icon_name="retry")
            theme.style_button(self.stop_btn, "outline_danger", enabled=True, icon_name="stop")
            theme.style_button(self.fetch_btn, "hero_gold", enabled=False, icon_name="link")
        else:
            has_pending_selected = any(
                item.status != "Done"
                and (w := self.row_widgets.get(item.source_url))
                and w["var"].get()
                for item in self.items
            )
            theme.style_button(
                self.grab_btn, "primary", enabled=has_pending_selected, icon_name="play"
            )
            theme.style_button(
                self.retry_btn, "outline_warning", enabled=(failed > 0), icon_name="retry"
            )
            theme.style_button(self.stop_btn, "outline_danger", enabled=False, icon_name="stop")
            theme.style_button(
                self.fetch_btn, "hero_gold", enabled=(not self.is_fetching), icon_name="link"
            )

        has_output = grabbed > 0
        theme.style_button(self.copy_btn, "secondary", enabled=has_output, icon_name="copy")
        theme.style_button(self.save_btn, "secondary", enabled=has_output, icon_name="save")

        toolbar_enabled = (not self.is_running) and (total > 0)
        for btn in (self.select_all_btn, self.deselect_all_btn, self.required_only_btn):
            theme.style_button(btn, "toolbar_soft", enabled=toolbar_enabled)

    # --- Step 4: Grabbing / Retrying / Stopping ---

    def _start_grab(self) -> None:
        if self.is_running or self.is_fetching:
            return
        targets = [
            item
            for item in self.items
            if item.status != "Done"
            and (w := self.row_widgets.get(item.source_url))
            and w["var"].get()
        ]
        if not targets:
            messagebox.showinfo("Nothing to Grab", "Select at least one pending or failed link first.")
            return
        self._launch_grab_worker(targets)

    def _retry_failed(self) -> None:
        if self.is_running or self.is_fetching:
            return
        targets = [item for item in self.items if item.status == "Failed"]
        if not targets:
            return
        for item in targets:
            item.status = "Pending"
            item.error = None
            self._update_item_row(item)
        self._launch_grab_worker(targets)

    def _launch_grab_worker(self, targets: list[LinkItem]) -> None:
        self.is_running = True
        self.cancel_event.clear()
        self._set_progress(0.0)
        self.progress_label.configure(text=f"0 / {len(targets)}")
        self._update_counters_and_buttons()
        self._set_checkboxes_enabled(False)
        self._set_status(
            "Launching browser... Check the browser window if verification appears.",
            theme.ACCENT,
            theme.ACCENT,
        )

        def on_log(level: str, msg: str) -> None:
            self._enqueue("log", (level, msg))

        def on_item_update(item: LinkItem) -> None:
            self._enqueue("item_update", item)

        def on_progress(done_count: int, total: int) -> None:
            self._enqueue("progress", (done_count, total))

        def on_browser_ready(browser) -> None:
            self.active_browser = browser

        def worker() -> None:
            error_msg = None
            try:
                asyncio.run(
                    grab_direct_links(
                        items=targets,
                        cancel_event=self.cancel_event,
                        on_log=on_log,
                        on_item_update=on_item_update,
                        on_progress=on_progress,
                        on_browser_ready=on_browser_ready,
                    )
                )
            except Exception as exc:
                error_msg = str(exc)
            finally:
                self._enqueue("grab_done", error_msg)

        threading.Thread(target=worker, daemon=True).start()

    def _stop_grab(self) -> None:
        if not self.is_running:
            return
        self.cancel_event.set()
        theme.style_button(self.stop_btn, "outline_danger", enabled=False, icon_name="stop")
        self._set_status("Stopping...", theme.WARNING, "#B45309")
        self._append_log("warn", "Stop requested — finishing cleanup...")

    def _on_grab_finished(self, error_msg: str | None) -> None:
        self.is_running = False
        self.active_browser = None
        self._set_checkboxes_enabled(True)
        self._refresh_direct_links_box()
        self._update_counters_and_buttons()

        if error_msg:
            self._append_log("error", f"Grabber error: {error_msg}")
            self._set_status(f"Error: {error_msg}", theme.DANGER, "#DC2626")
            messagebox.showerror("Browser Error", error_msg)
            return

        grabbed = sum(1 for item in self.items if item.status == "Done" and item.direct_url)
        failed = sum(1 for item in self.items if item.status == "Failed")
        if self.cancel_event.is_set():
            msg = f"Stopped. {grabbed} direct link(s) ready."
            self._set_status(msg, theme.WARNING, "#B45309")
        elif failed > 0:
            msg = f"Finished with {failed} failed. {grabbed} direct link(s) ready."
            self._set_status(msg, theme.WARNING, "#B45309")
        else:
            msg = f"Done! {grabbed} direct link(s) ready to copy or save."
            self._set_status(msg, theme.SUCCESS, "#15803D")
        self._append_log("info", msg)

    def _set_checkboxes_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for w in self.row_widgets.values():
            w["checkbox"].configure(state=state)

    # --- Step 5: Direct Links Output (Copy & Save) ---

    def _get_grabbed_links(self) -> list[str]:
        return [item.direct_url for item in self.items if item.status == "Done" and item.direct_url]

    def _refresh_direct_links_box(self) -> None:
        links = self._get_grabbed_links()
        text = "\n".join(links)
        self.links_textbox.configure(state="normal")
        self.links_textbox.delete("1.0", "end")
        if text:
            self.links_textbox.insert("1.0", text)
        self.links_textbox.configure(state="disabled")

    def _copy_all_links(self) -> None:
        links = self._get_grabbed_links()
        if not links:
            return
        payload = "\n".join(links)
        try:
            pyperclip.copy(payload)
        except Exception:
            self.clipboard_clear()
            self.clipboard_append(payload)
            self.update()

        self._append_log("success", f"Copied {len(links)} direct link(s) to clipboard.")
        self.copy_btn.configure(text=f"Copied ({len(links)})")
        if self._copy_reset_after_id is not None:
            self.after_cancel(self._copy_reset_after_id)
        self._copy_reset_after_id = self.after(
            2000,
            lambda: self.copy_btn.configure(text="Copy"),
        )

    def _save_as_txt(self) -> None:
        links = self._get_grabbed_links()
        if not links:
            return
        path = filedialog.asksaveasfilename(
            title="Save Direct Download Links",
            defaultextension=".txt",
            initialfile=suggest_txt_filename(self.game_title),
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(links) + "\n")
            self._append_log("success", f"Saved {len(links)} link(s) to {path}")
            self._set_status(f"Saved {len(links)} link(s) to {path}", theme.SUCCESS, "#15803D")
        except OSError as exc:
            self._append_log("error", f"Failed to save file: {exc}")
            messagebox.showerror("Save Failed", str(exc))

    # --- Clean Window Close ---

    def _on_close(self) -> None:
        was_running = self.is_running
        self.cancel_event.set()
        if self.active_browser is not None:
            try:
                self.active_browser.stop()
            except Exception:
                pass
        if was_running:
            cleanup_stale_profile_processes(get_profile_dir())
        self.destroy()


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
