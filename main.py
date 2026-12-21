"""Dark tkinter dashboard for NVDA and AMD, with background data refresh."""
from __future__ import annotations
import csv
import json
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import pandas as pd
from PIL import Image, ImageTk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.dates as mdates
import data
import analysis
from companies import TOP_100, COMPANY_SOURCE, COMPANY_SNAPSHOT_DATE

BG, PANEL, FG, MUTED, GREEN, RED, BLUE = "#10151d", "#19212c", "#e8eef7", "#93a2b5", "#53d6a1", "#ff7185", "#6aa9ff"


class StockApp(tk.Tk):
    """Main application window."""
    def __init__(self):
        super().__init__()
        self.title("Copperline | Stock comparison")
        self.geometry("1240x900")
        self.minsize(900, 680)
        self.configure(bg=BG)
        self.range = "1Y"
        self.prices = {}
        self.news = {}
        self.settings_path = Path(__file__).resolve().parent / "copperline_settings.json"
        saved = self._read_settings()
        self.symbols = saved.get("symbols", ["NVDA", "AMD"])
        self.favorites = set(saved.get("favorites", ["NVDA", "AMD"]))
        self.company_names = {ticker: name for _, name, ticker in TOP_100}
        self.metrics = {}
        self.auto = tk.BooleanVar(value=False)
        self.turtle_phase = 0
        self.turtle_frame_index = 0
        self.turtle_mode = "idle"
        self.turtle_mode_until = 0.0
        self.turtle_canvases = []
        self.turtle_frames = self._load_turtle_frames()
        self._style()
        self._build()
        self.refresh()

    def _read_settings(self):
        """Restore the last tracker pair and favorites when available."""
        try:
            saved = json.loads(self.settings_path.read_text(encoding="utf-8"))
            symbols = saved.get("symbols", [])
            valid = {ticker for _, _, ticker in TOP_100}
            return saved if len(symbols) == 2 and all(item in valid for item in symbols) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def _open_logo_preview(self):
        """Show the Copperline logo large enough to inspect its pixel details."""
        preview = tk.Toplevel(self)
        preview.title("Copperline logo")
        preview.configure(bg=BG)
        preview.geometry("980x480")
        preview.minsize(760, 380)
        preview.transient(self)
        ttk.Label(preview, text="Copperline", style="Title.TLabel").pack(anchor="w", padx=20, pady=(16, 2))
        ttk.Label(preview, text="Click the logo in the dashboard any time to view it larger.", style="Sub.TLabel").pack(anchor="w", padx=22, pady=(0, 10))
        with Image.open(self._resource_path("assets/copperline_logo.png")) as logo:
            logo.thumbnail((920, 368), Image.Resampling.LANCZOS)
            preview.logo_image = ImageTk.PhotoImage(logo.convert("RGBA"), master=preview)
        label = ttk.Label(preview, image=preview.logo_image, background=BG)
        label.pack(fill="both", expand=True, padx=18, pady=(0, 18))

    def _save_settings(self):
        """Remember the chosen trackers and favorite tickers locally."""
        try:
            self.settings_path.write_text(json.dumps({"symbols": self.card_symbols,
                "favorites": sorted(self.favorites)}, indent=2), encoding="utf-8")
        except OSError:
            self.status.config(text="Could not save preferences")

    def _swap_trackers(self):
        """Switch the two tracker panels and their selected companies."""
        self.card_symbols.reverse()
        for slot, symbol in enumerate(self.card_symbols):
            self.cards[slot].widgets[8].config(text=self.company_names.get(symbol, symbol))
        self.render()
        self._save_settings()

    def _toggle_favorite(self, slot):
        """Add or remove the current panel company from favorites."""
        symbol = self.card_symbols[slot]
        if symbol in self.favorites:
            self.favorites.remove(symbol)
            self.status.config(text=f"Removed {symbol} from favorites")
        else:
            self.favorites.add(symbol)
            self.status.config(text=f"Saved {symbol} to favorites")
        self.favorite_buttons[slot].config(text="★" if symbol in self.favorites else "☆")
        self._save_settings()

    def _open_stock_picker(self, slot):
        """Show a searchable company and favorites picker for one tracker."""
        win = tk.Toplevel(self)
        win.title("Choose a company")
        win.geometry("520x560")
        win.configure(bg=BG)
        win.transient(self)
        ttk.Label(win, text="Choose a company", style="Title.TLabel").pack(anchor="w", padx=18, pady=(16, 3))
        ttk.Label(win, text="Search by company name or ticker.", style="Sub.TLabel").pack(anchor="w", padx=20, pady=(0, 12))
        query = tk.StringVar()
        entry = ttk.Entry(win, textvariable=query); entry.pack(fill="x", padx=18, pady=(0, 8))
        favorites_only = tk.BooleanVar(value=False)
        holder = ttk.Frame(win); holder.pack(fill="both", expand=True, padx=18)
        tree = ttk.Treeview(holder, columns=("company", "ticker"), show="headings", selectmode="browse")
        tree.heading("company", text="Company"); tree.heading("ticker", text="Ticker")
        tree.column("company", width=330); tree.column("ticker", width=100, anchor="center")
        scroll = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True); scroll.pack(side="right", fill="y")
        def populate(*_):
            term = query.get().casefold().strip()
            tree.delete(*tree.get_children())
            for _, name, ticker in TOP_100:
                if favorites_only.get() and ticker not in self.favorites: continue
                if term and term not in name.casefold() and term not in ticker.casefold(): continue
                tree.insert("", "end", iid=ticker, values=(name, ticker))
        def select(_event=None):
            chosen = tree.selection()
            if chosen:
                win.destroy()
                self._change_company(slot, chosen[0])
        ttk.Checkbutton(win, text="Show favorites only", variable=favorites_only,
                        command=populate).pack(anchor="w", padx=18, pady=6)
        query.trace_add("write", populate)
        tree.bind("<Double-1>", select)
        ttk.Button(win, text="Use selected company", command=select).pack(anchor="e", padx=18, pady=12)
        populate(); entry.focus_set()

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=FG, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground=FG)
        style.configure("Sub.TLabel", foreground=MUTED)
        style.configure("TButton", background="#293544", foreground=FG, padding=(10, 6), borderwidth=0)
        style.map("TButton", background=[("active", "#3b4c60")])
        style.configure("TCheckbutton", background=BG, foreground=FG)
        style.configure("Treeview", background=PANEL, foreground=FG, fieldbackground=PANEL, rowheight=25, borderwidth=0)
        style.configure("Treeview.Heading", background="#253140", foreground=FG, font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", "#33506c")])

    def _build(self):
        top = ttk.Frame(self, padding=(20, 14)); top.pack(fill="x")
        try:
            with Image.open(self._resource_path("assets/copperline_logo.png")) as logo:
                logo.thumbnail((180, 72), Image.Resampling.LANCZOS)
                self.logo_image = ImageTk.PhotoImage(logo.convert("RGBA"), master=self)
            self.logo_button = ttk.Label(top, image=self.logo_image, background=BG, cursor="hand2")
            self.logo_button.pack(side="left", padx=(0, 12))
            self.logo_button.bind("<Button-1>", lambda _event: self._open_logo_preview())
        except (OSError, tk.TclError):
            ttk.Label(top, text="Copperline", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="Stocks  ·  SPY", style="Sub.TLabel").pack(side="left", padx=8, pady=(9, 0))
        self.status = ttk.Label(top, text="Ready", style="Sub.TLabel"); self.status.pack(side="right", padx=10)
        ttk.Checkbutton(top, text="Auto refresh (5 min)", variable=self.auto).pack(side="right", padx=10)
        ttk.Button(top, text="Export report", command=self.export).pack(side="right", padx=5)
        ttk.Button(top, text="Top 100 companies", command=self._open_company_catalog).pack(side="right", padx=5)
        ttk.Button(top, text="Refresh", command=self.refresh).pack(side="right", padx=5)
        self.tabs = ttk.Frame(self); self.tabs.pack(fill="x", padx=20)
        for label in ("1M", "3M", "6M", "1Y", "2Y"):
            ttk.Button(self.tabs, text=label, command=lambda x=label: self.set_range(x)).pack(side="left", padx=3, pady=3)
        ttk.Label(self.tabs, text="Hover a stock chart for daily details · click a day to ask Scout", style="Sub.TLabel").pack(side="right", padx=10)
        self.body = ttk.Frame(self); self.body.pack(fill="both", expand=True, padx=20, pady=8)
        self.body.columnconfigure((0, 2), weight=1, uniform="panels")
        self.body.columnconfigure(1, weight=0)
        self.body.rowconfigure(0, weight=1)
        self.cards = {}
        self.card_symbols = []
        self.symbol_vars = []
        self.favorite_buttons = []
        for col, symbol in enumerate(self.symbols):
            card = ttk.Frame(self.body, style="Card.TFrame", padding=14); card.grid(row=0, column=col * 2, sticky="nsew", padx=6)
            self.cards[col] = card
            self.card_symbols.append(symbol)
            self._init_stock_card(card, col, symbol)
        ttk.Button(self.body, text="⇄\nSwap", command=self._swap_trackers, width=7).grid(row=0, column=1, padx=2)
        self.compare = ttk.Frame(self, style="Card.TFrame", padding=12); self.compare.pack(fill="x", padx=26, pady=(4, 8))
        self.insights = ttk.Label(self.compare, text="Head-to-head summary will appear after data loads.", style="Card.TLabel", wraplength=1100)
        self.insights.pack(fill="x", anchor="w")
        self.compare_fig = Figure(figsize=(10, 1.65), dpi=85, facecolor=PANEL)
        self.compare_ax = self.compare_fig.add_subplot(111)
        self.compare_canvas = FigureCanvasTkAgg(self.compare_fig, master=self.compare)
        self.compare_canvas.get_tk_widget().pack(fill="x", expand=True, pady=(5, 0))
        footerbar = ttk.Frame(self); footerbar.pack(fill="x", padx=24, pady=(2, 10))
        self.turtle = tk.Canvas(footerbar, width=158, height=106, bg=BG, highlightthickness=0, cursor="hand2")
        self._draw_turtle(self.turtle)
        self.turtle_canvases.append(self.turtle)
        self.turtle.bind("<Button-1>", lambda _event: self._open_companion())
        self.turtle.configure(takefocus=True)
        self.turtle.pack(side="left")
        ttk.Button(footerbar, text="Ask Scout about a move", command=self._open_companion).pack(side="left", padx=(3, 14))
        ttk.Label(footerbar, text="For educational purposes only. Not financial advice.", style="Sub.TLabel").pack(side="right")
        self.after(260, self._animate_turtle)

    def _resource_path(self, relative):
        """Find bundled assets in development and PyInstaller builds."""
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        return root / relative

    def _load_turtle_frames(self):
        """Load and retain the 15 pixel animation frames for Tkinter."""
        try:
            frames = []
            with Image.open(self._resource_path("assets/turtle_companion.gif")) as animation:
                for index in range(animation.n_frames):
                    animation.seek(index)
                    frames.append(ImageTk.PhotoImage(animation.convert("RGBA"), master=self))
            return {"idle": frames[:5], "walk": frames[5:10], "think": frames[10:]}
        except (OSError, tk.TclError):
            return {"idle": [], "walk": [], "think": []}

    def _draw_turtle(self, canvas):
        """Display the current frame from the supplied pixel-art animation."""
        canvas.delete("all")
        frames = self.turtle_frames.get(self.turtle_mode) or self.turtle_frames.get("idle", [])
        if frames:
            image = frames[self.turtle_frame_index % len(frames)]
            canvas.create_image(79, 53, image=image, anchor="center")
            canvas.image = image
        else:
            canvas.create_text(79, 53, text="Turtle animation unavailable", fill=MUTED, font=("Segoe UI", 9))

    def _set_turtle_mode(self, mode, duration_ms=0):
        """Set a short companion animation mode, then return to idle."""
        self.turtle_mode = mode
        self.turtle_mode_until = time.monotonic() + duration_ms / 1000
        self.turtle_frame_index = 0

    def _animate_turtle(self):
        """Redraw a low-cost pixel frame every quarter second."""
        self.turtle_phase += 1
        if self.turtle_mode != "idle" and time.monotonic() >= self.turtle_mode_until:
            self.turtle_mode = "idle"
            self.turtle_frame_index = 0
        else:
            self.turtle_frame_index += 1
        for canvas in tuple(self.turtle_canvases):
            try:
                if canvas.winfo_exists(): self._draw_turtle(canvas)
                else: self.turtle_canvases.remove(canvas)
            except tk.TclError:
                if canvas in self.turtle_canvases: self.turtle_canvases.remove(canvas)
        self.after(260, self._animate_turtle)

    def _init_stock_card(self, card, slot, symbol):
        picker_row = ttk.Frame(card, style="Card.TFrame"); picker_row.pack(fill="x")
        ttk.Label(picker_row, text=f"Tracker {slot + 1}", style="Card.TLabel", foreground=MUTED).pack(side="left", padx=(0, 8))
        variable = tk.StringVar(value=symbol); self.symbol_vars.append(variable)
        name_label = ttk.Label(picker_row, text=self.company_names.get(symbol, symbol), style="Card.TLabel", font=("Segoe UI", 16, "bold")); name_label.pack(side="left", padx=10)
        ttk.Button(picker_row, text="Add / change", command=lambda i=slot: self._open_stock_picker(i)).pack(side="right")
        favorite = ttk.Button(picker_row, text="★" if symbol in self.favorites else "☆", width=3,
                              command=lambda i=slot: self._toggle_favorite(i))
        favorite.pack(side="right", padx=4)
        self.favorite_buttons.append(favorite)
        summary = ttk.Label(card, text="Loading…", style="Card.TLabel", font=("Segoe UI", 12, "bold")); summary.pack(anchor="w", pady=(4, 1))
        asof = ttk.Label(card, text="", style="Card.TLabel", foreground=MUTED); asof.pack(anchor="w")
        returns_label = ttk.Label(card, text="Returns: —", style="Card.TLabel", wraplength=500); returns_label.pack(anchor="w", pady=5)
        fig = Figure(figsize=(5.0, 2.0), dpi=90, facecolor=PANEL); ax = fig.add_subplot(111); ax.set_facecolor(PANEL)
        canvas = FigureCanvasTkAgg(fig, master=card); canvas.get_tk_widget().pack(fill="both", expand=True)
        canvas.mpl_connect("motion_notify_event", lambda event, i=slot, a=ax: self._chart_hover(i, a, event))
        canvas.mpl_connect("button_press_event", lambda event, i=slot, a=ax: self._chart_click(i, a, event))
        what = ttk.Label(card, text="What happened: waiting for prices.", style="Card.TLabel", wraplength=520, justify="left")
        what.pack(anchor="w", pady=(6, 5))
        news_label = ttk.Label(card, text="Recent headlines: waiting for news.", style="Card.TLabel", wraplength=520, justify="left")
        news_label.pack(anchor="w")
        card.widgets = (summary, asof, returns_label, fig, ax, canvas, what, news_label, name_label)

    def _change_company(self, slot, symbol):
        """Replace one dashboard tracker and reload its quote in the background."""
        if symbol == self.card_symbols[slot]:
            return
        if symbol == self.card_symbols[1 - slot]:
            other = 1 - slot
            previous = self.card_symbols[slot]
            self.card_symbols[slot] = symbol
            self.card_symbols[other] = previous
            self.symbol_vars[other].set(previous)
            self.symbol_vars[slot].set(symbol)
            self.render()
            self._save_settings()
            return
        self.card_symbols[slot] = symbol
        self.symbol_vars[slot].set(symbol)
        card = self.cards[slot]
        card.widgets[8].config(text=self.company_names.get(symbol, symbol))
        card.widgets[0].config(text="Loading…")
        card.widgets[6].config(text="What happened: fetching this company…")
        self.status.config(text=f"Loading {symbol}…")
        self._save_settings()
        def worker():
            try:
                prices = data.fetch_symbol(symbol, "2y")
                headlines = data.fetch_news(symbol)
                self.after(0, lambda: self._company_loaded(slot, symbol, prices, headlines, None))
            except Exception as exc:
                self.after(0, lambda msg=str(exc): self._company_loaded(slot, symbol, None, [], msg))
        threading.Thread(target=worker, daemon=True).start()

    def _company_loaded(self, slot, symbol, prices, headlines, error):
        if self.card_symbols[slot] != symbol:
            return
        if error:
            self.status.config(text=f"Could not load {symbol}")
            self.cards[slot].widgets[6].config(text=f"What happened: data unavailable for {symbol}. Try another company or refresh.")
            return
        self.prices[symbol] = prices
        self.news[symbol] = headlines
        self.status.config(text=f"Loaded {symbol}")
        self.render()

    def set_range(self, value):
        self.range = value
        if self.prices: self.render()

    def refresh(self):
        if getattr(self, "loading", False): return
        self.loading = True; self.status.config(text="Loading prices and headlines…")
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            symbols = tuple(self.card_symbols)
            prices = {s: data.fetch_symbol(s, "2y") for s in symbols}
            prices["SPY"] = data.fetch_symbol("SPY", "2y")
            news = {s: data.fetch_news(s) for s in symbols}
            self.after(0, lambda: self._loaded(prices, news, None))
        except Exception as exc:
            self.after(0, lambda msg=str(exc): self._loaded({}, {}, msg))

    def _loaded(self, prices, news, error):
        self.loading = False
        if error:
            self.status.config(text="Could not update")
            messagebox.showwarning("Data unavailable", f"Prices could not be loaded. Check your internet connection and try again.\n\nDetails: {error[:240]}")
        else:
            self.prices, self.news = prices, news
            self.status.config(text=f"Updated {datetime.now():%H:%M}")
            self.render()
        if self.auto.get(): self.after(300000, self.refresh)

    def _visible(self, s):
        days = {"1M": 23, "3M": 66, "6M": 130, "1Y": 253, "2Y": 506}[self.range]
        return s.iloc[-days:]

    def render(self):
        symbols = tuple(self.card_symbols)
        if not all(k in self.prices and not self.prices[k].empty for k in (*symbols, "SPY")):
            self.status.config(text="Some symbols returned empty data"); return
        window = {k: self._visible(self.prices[k]) for k in (*symbols, "SPY")}
        for slot, symbol in enumerate(symbols):
            p = window[symbol]; full = self.prices[symbol]
            card = self.cards[slot]; summary, asof, retlab, fig, ax, canvas, what, newslab, name_label = card.widgets
            name_label.config(text=self.company_names.get(symbol, symbol))
            last = float(full.iloc[-1]); prev = float(full.iloc[-2]) if len(full) > 1 else last
            delta = last - prev; pct = delta / prev if prev else 0
            summary.config(text=f"${last:,.2f}   {delta:+,.2f} ({pct:+.2%})")
            asof.config(text=f"As of {pd.Timestamp(full.index[-1]).date()} · last available trading day")
            selected = self._visible(full)
            periods = [("1D", 1), ("1W", 5), ("1M", 21), ("3M", 63), ("YTD", None), ("1Y", 252)]
            vals = []
            for label, n in periods:
                if label == "YTD":
                    start = selected.index[-1].year
                    q = full[full.index.year == start]
                    value = float(full.iloc[-1] / q.iloc[0] - 1) if len(q) else None
                else: value = analysis.period_return(full, n)
                vals.append(f"{label} {('—' if value is None else f'{value:+.1%}')}")
            retlab.config(text="Returns  " + "   ·   ".join(vals))
            ax.clear(); ax.set_facecolor(PANEL); ax.tick_params(colors=MUTED, labelsize=8)
            for spine in ax.spines.values(): spine.set_color("#354253")
            ax.plot(selected.index, selected.values, color=BLUE, lw=1.7, label="Price")
            for n, color in ((50, GREEN), (200, "#f7b955")):
                ma = full.rolling(n).mean().reindex(selected.index)
                ax.plot(selected.index, ma, color=color, lw=1.1, label=f"{n}-day MA")
            ax.legend(loc="upper left", facecolor=PANEL, edgecolor=PANEL, labelcolor=FG, fontsize=7, ncol=3)
            card.chart_series = selected
            card.hover_annotation = ax.annotate("", xy=(0, 0), xytext=(12, 14), textcoords="offset points",
                bbox={"boxstyle": "round,pad=.4", "fc": "#243140", "ec": "#46576b", "alpha": .96},
                arrowprops={"arrowstyle": "->", "color": "#93a2b5"}, color=FG, fontsize=8, zorder=10)
            card.hover_annotation.set_visible(False)
            ax.grid(alpha=.12); fig.tight_layout(pad=1); canvas.draw_idle()
            paragraph, met = analysis.describe(symbol, selected, window["SPY"], pd.DataFrame())
            self.metrics[symbol] = met
            what.config(text="What happened: " + paragraph)
            items = self.news.get(symbol, [])
            text = "Recent headlines:\n" + ("\n".join(f"• {x['title']} — {x['publisher']} · {x['date']}" for x in items[:4]) if items else "No headlines available")
            newslab.config(text=text)
        self._head_to_head(window)

    def _chart_point_at(self, slot, axis, event):
        """Find the nearest plotted trading day under a mouse event."""
        series = getattr(self.cards[slot], "chart_series", None)
        if event.inaxes is not axis or event.xdata is None or series is None or series.empty:
            return None
        x_values = mdates.date2num(pd.DatetimeIndex(series.index).to_pydatetime())
        position = int(abs(x_values - event.xdata).argmin())
        return position, series

    def _chart_hover(self, slot, axis, event):
        """Show a compact tooltip with the closest date, close, and daily move."""
        card = self.cards[slot]
        annotation = getattr(card, "hover_annotation", None)
        if annotation is None:
            return
        point = self._chart_point_at(slot, axis, event)
        if point is None:
            if annotation.get_visible():
                annotation.set_visible(False)
                card.widgets[5].draw_idle()
            return
        position, series = point
        day = pd.Timestamp(series.index[position])
        price = float(series.iloc[position])
        previous = float(series.iloc[position - 1]) if position > 0 else None
        move = "first available close" if previous is None else f"day move {self._as_pct(price / previous - 1)}"
        annotation.xy = (series.index[position], price)
        annotation.set_text(f"{day:%b %d, %Y}\nClose ${price:,.2f}\n{move}\nClick for Scout's clues")
        annotation.set_visible(True)
        card.widgets[5].draw_idle()

    def _chart_click(self, slot, axis, event):
        """Open the turtle with the clicked trading day as its focus."""
        point = self._chart_point_at(slot, axis, event)
        if point is None:
            return
        position, series = point
        self._set_turtle_mode("walk", 900)
        self._open_companion(self.card_symbols[slot], pd.Timestamp(series.index[position]))

    def _head_to_head(self, prices):
        first, second = self.card_symbols
        a, b = self.metrics.get(first, {}), self.metrics.get(second, {})
        common = prices[first].index.intersection(prices[second].index)
        corr = analysis.returns(prices[first].loc[common]).corr(analysis.returns(prices[second].loc[common])) if len(common) > 2 else None
        def name(key, higher=True):
            av, bv = a.get(key), b.get(key)
            if av is None or bv is None: return "data unavailable"
            return first if (av >= bv) == higher else second
        self.insights.config(text=f"Head to head  ·  Higher return: {name('return')}  ·  Higher volatility (riskier): {name('volatility')}  ·  Better Sharpe ratio: {name('sharpe')}  ·  Daily return correlation: {('unavailable' if pd.isna(corr) else f'{corr:.2f}')} (1.00 means they moved together).")
        self.compare_ax.clear(); self.compare_ax.set_facecolor(PANEL)
        for symbol, color in ((first, BLUE), (second, GREEN), ("SPY", "#f7b955")):
            series = prices[symbol].dropna()
            if not series.empty:
                self.compare_ax.plot(series.index, series / series.iloc[0], label=symbol, color=color, lw=1.5)
        self.compare_ax.set_title("Growth of $1 invested", color=FG, fontsize=9, loc="left")
        self.compare_ax.tick_params(colors=MUTED, labelsize=7)
        self.compare_ax.grid(alpha=.12)
        for spine in self.compare_ax.spines.values(): spine.set_color("#354253")
        self.compare_ax.legend(loc="upper left", facecolor=PANEL, edgecolor=PANEL, labelcolor=FG, fontsize=7, ncol=3)
        self.compare_fig.tight_layout(pad=1)
        self.compare_canvas.draw_idle()

    def _open_companion(self, symbol="NVDA", focus_date=None, prices_override=None,
                        market_override=None, news_override=None):
        """Offer a simple evidence-based explanation for either tracked stock."""
        win = tk.Toplevel(self)
        win.title("Copperline · Scout")
        win.configure(bg=BG)
        win.geometry("680x720")
        win.minsize(580, 560)
        win.transient(self)
        header = ttk.Frame(win); header.pack(fill="x", padx=18, pady=(14, 8))
        portrait = tk.Canvas(header, width=158, height=106, bg=BG, highlightthickness=0)
        self._draw_turtle(portrait); self.turtle_canvases.append(portrait)
        portrait.pack(side="left", padx=(0, 10))
        titlebox = ttk.Frame(header); titlebox.pack(side="left", fill="x", expand=True)
        ttk.Label(titlebox, text="Hi, I'm Scout", style="Title.TLabel").pack(anchor="w")
        ttk.Label(titlebox, text="Curious about the clues, careful about the causes.", style="Sub.TLabel").pack(anchor="w", pady=(2, 0))
        chooser = ttk.Frame(win); chooser.pack(fill="x", padx=18, pady=(0, 8))
        ttk.Label(chooser, text="Take a look at:").pack(side="left")
        symbols = (symbol,) if prices_override is not None else tuple(self.card_symbols)
        selected = tk.StringVar(value=symbol)
        pick = ttk.Combobox(chooser, textvariable=selected, values=symbols, state="readonly", width=10)
        pick.pack(side="left", padx=8)
        results = ttk.Frame(win, style="Card.TFrame", padding=8)
        results.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        output = tk.Text(results, wrap="word", bg=PANEL, fg=FG, insertbackground=FG,
                         relief="flat", padx=12, pady=10, font=("Segoe UI", 10), height=18,
                         yscrollcommand=lambda *args: scrollbar.set(*args))
        scrollbar = ttk.Scrollbar(results, orient="vertical", command=output.yview)
        output.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        output.tag_configure("heading", font=("Segoe UI", 10, "bold"), foreground="#e1a35d", spacing1=8, spacing3=3)
        output.tag_configure("body", foreground=FG, spacing3=8)
        output.configure(state="disabled")

        chat = ttk.Frame(win, style="Card.TFrame", padding=10)
        chat.pack(fill="x", padx=18, pady=(0, 14))
        ttk.Label(chat, text="Ask Scout", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(chat, text="Ask about price, returns, trends, risk, comparisons, or headlines.", style="Card.TLabel", foreground=MUTED).pack(anchor="w", pady=(1, 5))
        chat_history = tk.Text(chat, height=4, wrap="word", bg="#121923", fg=FG,
                               relief="flat", padx=8, pady=6, font=("Segoe UI", 9), state="disabled")
        chat_history.pack(fill="x", pady=(0, 6))
        chat_history.tag_configure("you", foreground="#8bbaff", font=("Segoe UI", 9, "bold"))
        chat_history.tag_configure("scout", foreground="#7ee0b5", font=("Segoe UI", 9, "bold"))
        chat_row = ttk.Frame(chat, style="Card.TFrame"); chat_row.pack(fill="x")
        question = tk.StringVar()
        entry = ttk.Entry(chat_row, textvariable=question)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        thinking = tk.StringVar(value="")
        ttk.Label(chat, textvariable=thinking, style="Card.TLabel", foreground=MUTED).pack(anchor="w", pady=(3, 0))

        def append_chat(speaker, message, tag):
            chat_history.configure(state="normal")
            chat_history.insert("end", speaker + ": ", tag)
            chat_history.insert("end", message.strip() + "\n\n")
            chat_history.see("end")
            chat_history.configure(state="disabled")

        append_chat("Scout", "I'll follow the price clues with curiosity and be clear about what the data can and can't tell us.", "scout")

        def send_question(_event=None):
            prompt = question.get().strip()
            if not prompt:
                return
            question.set("")
            append_chat("You", prompt, "you")
            entry.configure(state="disabled")
            thinking.set("Scout is checking the clues")
            self._set_turtle_mode("think", 2600)
            def animate_dots(frame=0):
                try:
                    if entry.instate(("disabled",)):
                        thinking.set("Scout is checking the clues" + "." * (frame % 4))
                        win.after(240, lambda: animate_dots(frame + 1))
                except tk.TclError:
                    return
            animate_dots()
            def reply():
                response = self._answer_scout(prompt, selected.get(), focus_date,
                    prices_override, market_override, news_override)
                append_chat("Scout", response, "scout")
                thinking.set("")
                entry.configure(state="normal")
                entry.focus_set()
            win.after(1250, reply)

        ttk.Button(chat_row, text="Ask", command=send_question).pack(side="right")
        entry.bind("<Return>", send_question)

        def update(*_):
            sections = self._explain_move(selected.get(), focus_date, prices_override,
                                          market_override, news_override)
            output.configure(state="normal")
            output.delete("1.0", "end")
            for heading, body in sections:
                output.insert("end", heading + "\n", "heading")
                output.insert("end", body + "\n\n", "body")
            output.configure(state="disabled")
            self._set_turtle_mode("think", 1600)

        pick.bind("<<ComboboxSelected>>", update)
        self._set_turtle_mode("walk", 1200)
        update()

    def _answer_scout(self, question, symbol, focus_date=None, prices_override=None,
                      market_override=None, news_override=None):
        """Give a short answer grounded in downloaded prices and headline titles."""
        prices = (prices_override if prices_override is not None else
                  self.prices.get(symbol, pd.Series(dtype=float))).dropna()
        market = (market_override if market_override is not None else
                  self.prices.get("SPY", pd.Series(dtype=float))).dropna()
        headlines = news_override if news_override is not None else self.news.get(symbol, [])
        text = question.casefold()
        if len(prices) < 2:
            if any(term in text for term in ("head to head", "head-to-head", "compare the two", "which stock", "which company")):
                if not any(term in text for term in ("which", "performed", "returned", "better", "riskier", "more", "less", "correlation", "compare the two")):
                    return ("Head to head means looking at two companies side by side over the same time period. "
                            "Copperline compares their returns, risk, Sharpe ratios, and how closely their daily moves lined up.")
                return ("Head to head means comparing the two selected companies over the same period. "
                        "I need price history loaded to say which one returned more, was less volatile, or moved more closely with the other.")
            quick_terms = {
                "beta": "Beta estimates how much a stock has moved with the market. Around 1 means it tended to move about as much as SPY; above 1 means larger market-linked moves, and below 1 means smaller ones.",
                "sharpe": "The Sharpe ratio compares returns with volatility, using the dashboard's 4% risk-free rate. Higher can mean more return for each unit of historical price variation; it does not guarantee future results.",
                "volatility": "Volatility describes how much daily returns have varied. Higher volatility means the stock's daily moves have tended to be larger, either up or down.",
                "drawdown": "Maximum drawdown is the largest drop from a previous peak to a later low in the selected price history.",
                "moving average": "A moving average is the average price over a rolling number of trading days. Copperline shows 50-day and 200-day averages as trend clues.",
                "spy": "SPY is an exchange-traded fund designed to follow the S&P 500. Copperline uses it as a broad US market comparison.",
                "correlation": "Correlation describes whether two sets of daily returns tended to move together: near 1 means similar directions, near 0 little linear relationship, and near -1 opposite directions.",
                "head to head": "Head to head means comparing the two selected companies over the same period.",
                "return": "Return is the percentage change between the starting and ending prices over a period.",
            }
            for term, explanation in quick_terms.items():
                if term in text:
                    return explanation
            if any(term in text for term in ("buy", "sell", "invest", "recommend")):
                return "I can't tell you whether to buy or sell. I can explain the company's past returns, risk measures, trend clues, and available headlines once price data loads."
            return f"I don't have enough {symbol} price history yet. Try Refresh, then ask me again."
        latest = float(prices.iloc[-1])
        previous = float(prices.iloc[-2])
        daily = latest / previous - 1 if previous else 0
        asof = pd.Timestamp(prices.index[-1]).date()
        if any(term in text for term in ("head to head", "head-to-head", "compare the two", "which stock", "which company")):
            if any(term in text for term in ("mean", "definition", "what is", "explain")):
                return ("Head to head means looking at two companies side by side over the same time period. "
                        "Copperline compares their returns, risk, Sharpe ratios, and how closely their daily moves lined up.")
            first, second = self.card_symbols
            first_metrics, second_metrics = self.metrics.get(first, {}), self.metrics.get(second, {})
            common = self.prices.get(first, pd.Series(dtype=float)).index.intersection(
                self.prices.get(second, pd.Series(dtype=float)).index)
            correlation = None
            if len(common) > 2:
                correlation = analysis.returns(self.prices[first].loc[common]).corr(
                    analysis.returns(self.prices[second].loc[common]))
            def leader(key, higher=True):
                a, b = first_metrics.get(key), second_metrics.get(key)
                if a is None or b is None or pd.isna(a) or pd.isna(b): return "not enough data"
                return first if (a >= b) == higher else second
            corr_text = "unavailable" if correlation is None or pd.isna(correlation) else f"{correlation:.2f}"
            return (f"Head to head means comparing the two selected companies over the same period. "
                    f"Right now, {leader('return')} has the higher return, {leader('volatility', False)} has lower volatility, "
                    f"and {leader('sharpe')} has the better Sharpe ratio. Their daily returns have a correlation of {corr_text}; "
                    "closer to 1 means they tended to move together. These are historical comparisons, not predictions.")
        terms = {
            "beta": "Beta estimates how much a stock has moved with the market. Around 1 means it tended to move about as much as SPY; above 1 means larger market-linked moves, and below 1 means smaller ones.",
            "sharpe": "The Sharpe ratio compares returns with volatility, using the dashboard's 4% risk-free rate. Higher can mean more return for each unit of historical price variation; it does not guarantee future results.",
            "volatility": "Volatility describes how much daily returns have varied. Higher volatility means the stock's daily moves have tended to be larger, either up or down.",
            "drawdown": "Maximum drawdown is the largest drop from a previous peak to a later low in the selected price history. It describes a past decline, not the chance of a future one.",
            "moving average": "A moving average is the average price over a rolling number of trading days. The 50-day and 200-day lines help show trend direction; they don't explain what caused a move.",
            "50-day": "The 50-day moving average is the average price across the latest 50 trading sessions. Comparing price with this line is one trend clue, not a buy or sell signal.",
            "200-day": "The 200-day moving average is the average price across the latest 200 trading sessions. It gives a longer-term trend clue, not a prediction.",
            "spy": "SPY is an exchange-traded fund designed to follow the S&P 500. Copperline uses it as a broad US market comparison.",
            "return": "Return is the percentage change between the starting and ending prices over a period. It doesn't include a prediction about what happens next.",
            "correlation": "Correlation describes whether two sets of daily returns tended to move together. Near 1 means they often moved in the same direction; near 0 means little linear relationship; near -1 means opposite directions.",
        }
        for term, explanation in terms.items():
            if term in text:
                return explanation
        if any(term in text for term in ("buy", "sell", "invest", "recommend", "should i")):
            metric = analysis.metrics(prices, market)
            return (f"I can't tell you whether to buy or sell {symbol}. I can offer historical context: its latest close was ${latest:,.2f} on {asof}, "
                    f"with a {self._as_pct(metric['volatility'])} annualized volatility estimate. Past price history and headlines can't predict a future result.")
        if any(word in text for word in ("headline", "news", "article", "event")):
            if not headlines:
                return f"I don't have recent headlines for {symbol} in the feed right now. I can still explain its price and trend clues."
            rows = [f"Here are the latest headlines Copperline has for {symbol}:"]
            rows.extend(f"• {item['title']} — {item['publisher']}, {item['date']}" for item in headlines[:4])
            rows.append("I can use headline timing as a clue, but the headline alone can't prove what caused a price move. The feed provides titles and publisher/date details, not full article text.")
            return "\n".join(rows)
        if any(word in text for word in ("why", "cause", "happen", "move", "up", "down")):
            sections = self._explain_move(symbol, focus_date, prices_override, market_override, news_override)
            clues = next((body for heading, body in sections if heading == "HEADLINES TO CHECK"), "")
            return (f"{symbol} last closed at ${latest:,.2f}, moving {self._as_pct(daily)} on {asof}. "
                    f"Here's what I can verify from the chart: {clues} I can point out nearby headlines, but I can't confirm they caused the move.")
        if any(word in text for word in ("drawdown", "peak", "trough", "recovered", "recovery")):
            draw = analysis.max_drawdown(prices)
            if draw["drawdown"] is None:
                return f"I don't have enough {symbol} history to calculate its maximum drawdown."
            return (f"{symbol}'s largest peak-to-trough decline in the loaded history was {self._as_pct(draw['drawdown'])}, "
                    f"from {pd.Timestamp(draw['peak']).date()} to {pd.Timestamp(draw['trough']).date()}. "
                    f"It has {'recovered to that peak' if draw['recovered'] else 'not returned to that peak'} in the data I have.")
        if any(word in text for word in ("best day", "biggest gain", "largest gain", "worst day", "biggest loss", "largest loss")):
            daily_returns = analysis.returns(prices)
            if daily_returns.empty:
                return f"There isn't enough {symbol} history to identify its best or worst day."
            if any(word in text for word in ("worst", "loss")):
                day = daily_returns.idxmin()
                label = "worst"
            else:
                day = daily_returns.idxmax()
                label = "best"
            return f"The {label} single session in the loaded {symbol} history was {self._as_pct(float(daily_returns.loc[day]))} on {pd.Timestamp(day).date()}."
        if any(word in text for word in ("trend", "moving average", "50-day", "200-day", "50 day", "200 day")):
            ma50 = prices.rolling(50).mean().iloc[-1]
            ma200 = prices.rolling(200).mean().iloc[-1]
            if pd.isna(ma50) or pd.isna(ma200):
                return f"I need at least 200 trading sessions to compare {symbol} with both moving averages. A moving average smooths prices to show a trend clue; it isn't a cause or prediction."
            return (f"{symbol} is at ${latest:,.2f}; its 50-day average is ${float(ma50):,.2f} and its 200-day average is ${float(ma200):,.2f}. "
                    f"It is {'above' if latest >= ma50 else 'below'} the 50-day line and {'above' if latest >= ma200 else 'below'} the 200-day line. These are trend clues, not signals or causes.")
        if any(word in text for word in ("price", "quote", "close", "today", "current", "latest")):
            return f"The latest available {symbol} close is ${latest:,.2f}, with a daily move of {self._as_pct(daily)}, dated {asof}. This is the last trading-day close in the downloaded data."
        if any(word in text for word in ("risk", "volatile", "volatility", "sharpe", "beta")):
            metric = analysis.metrics(prices, market)
            vol = self._as_pct(metric["volatility"])
            sharpe = "unavailable" if metric["sharpe"] is None else f"{metric['sharpe']:.2f}"
            beta = "unavailable" if metric["beta"] is None else f"{metric['beta']:.2f}"
            return (f"{symbol}'s annualized volatility is {vol}, its Sharpe ratio is {sharpe} (using a 4% risk-free rate), "
                    f"and its beta versus SPY is {beta}. Volatility describes how much its daily returns have varied; beta describes how strongly it has moved with the market.")
        if any(word in text for word in ("return", "performance", "spy", "market", "doing", "week", "month", "year", "ytd", "since")):
            period, label = (5, "about one week") if "week" in text else (63, "about three months") if "three month" in text or "3 month" in text else (252, "about one year") if "year" in text and "ytd" not in text else (21, "about one month")
            if "ytd" in text or "year to date" in text:
                year_prices = prices[prices.index.year == pd.Timestamp(prices.index[-1]).year]
                stock_return = float(year_prices.iloc[-1] / year_prices.iloc[0] - 1) if len(year_prices) > 1 else None
                label = "year to date"
            else:
                stock_return = analysis.period_return(prices, min(period, len(prices) - 1))
            common = prices.index.intersection(market.index)
            aligned_market = market.loc[common]
            if "ytd" in text or "year to date" in text:
                market_year = aligned_market[aligned_market.index.year == pd.Timestamp(aligned_market.index[-1]).year] if len(aligned_market) else aligned_market
                spy_return = float(market_year.iloc[-1] / market_year.iloc[0] - 1) if len(market_year) > 1 else None
            else:
                spy_return = analysis.period_return(aligned_market, min(period, len(aligned_market) - 1)) if len(aligned_market) > 1 else None
            return (f"Over {label}, {symbol} returned {self._as_pct(stock_return)}; SPY returned {self._as_pct(spy_return)}. "
                    "That compares the recent price change, not the reason behind it.")
        return (f"{symbol} last closed at ${latest:,.2f} ({self._as_pct(daily)} for the latest session) on {asof}. "
                "Try asking about its latest move, headlines, monthly return, or risk. I answer from Copperline's loaded data.")

    def _explain_move(self, symbol, focus_date=None, prices_override=None,
                      market_override=None, news_override=None):
        """Return short, scannable facts and clearly qualified headline context."""
        source_prices = prices_override if prices_override is not None else self.prices.get(symbol, pd.Series(dtype=float))
        source_market = market_override if market_override is not None else self.prices.get("SPY", pd.Series(dtype=float))
        prices = source_prices.dropna()
        market = source_market.dropna()
        if len(prices) < 2:
            return [("PRICE TRAIL", f"I don't have enough recent {symbol} prices to explain a move yet. Try Refresh in a moment.")]
        recent = prices.iloc[-min(64, len(prices)):]
        recent_returns = recent.pct_change().dropna()
        top_day, low_day = recent_returns.idxmax(), recent_returns.idxmin()
        peak = recent.max()
        peak_day = recent.idxmax()
        last = float(prices.iloc[-1])
        from_peak = last / float(peak) - 1
        change_1m = analysis.period_return(prices, 21)
        change_3m = analysis.period_return(prices, 63)
        market_3m = analysis.period_return(market, 63)
        current_date = pd.Timestamp(prices.index[-1]).date()
        trail = [f"{symbol} closed at ${last:,.2f} on {current_date}. It moved {self._as_pct(change_1m)} over about one month and {self._as_pct(change_3m)} over about three months.",
                 f"The recent high was ${float(peak):,.2f} on {pd.Timestamp(peak_day).date()}; today's close is {self._as_pct(from_peak)} from that high.",
                 f"Largest up day: {self._as_pct(float(recent_returns.loc[top_day]))} on {pd.Timestamp(top_day).date()}. Largest down day: {self._as_pct(float(recent_returns.loc[low_day]))} on {pd.Timestamp(low_day).date()}."]
        focused_day = None
        if focus_date is not None:
            target = pd.Timestamp(focus_date).tz_localize(None) if pd.Timestamp(focus_date).tzinfo else pd.Timestamp(focus_date)
            index = pd.DatetimeIndex(prices.index).tz_localize(None) if pd.DatetimeIndex(prices.index).tz is not None else pd.DatetimeIndex(prices.index)
            position = index.get_indexer([target], method="nearest")[0]
            if position >= 0:
                focused_day = pd.Timestamp(index[position])
                close = float(prices.iloc[position])
                before = float(prices.iloc[position - 1]) if position > 0 else None
                day_move = "the first available close in this range" if before is None else f"a daily move of {self._as_pct(close / before - 1)}"
                trail.insert(0, f"You picked {focused_day.date()}: {symbol} closed at ${close:,.2f}, {day_move} versus the previous trading day.")
        chart_clues = []
        ma50, ma200 = prices.rolling(50).mean().iloc[-1], prices.rolling(200).mean().iloc[-1]
        if pd.notna(ma50) and pd.notna(ma200):
            chart_clues.append(f"Price is {'above' if last >= ma50 else 'below'} its 50-day average and {'above' if last >= ma200 else 'below'} its 200-day average. Averages describe the trend, not the reason for it.")
        if change_3m is not None and market_3m is not None:
            relative = change_3m - market_3m
            chart_clues.append(f"Compared with SPY over about three months, {symbol} {'was ahead' if relative >= 0 else 'was behind'} by {self._as_pct(relative)}.")

        headlines = news_override if news_override is not None else self.news.get(symbol, [])
        related = []
        for item in headlines:
            try: day = pd.Timestamp(item.get("date")).date()
            except Exception: continue
            moves = [(recent_returns.loc[top_day], top_day, "up"), (recent_returns.loc[low_day], low_day, "down")]
            if focused_day is not None:
                moves.insert(0, (0, focused_day, "selected"))
            for move, move_day, direction in moves:
                if abs((day - pd.Timestamp(move_day).date()).days) <= 1:
                    related.append((direction, item))
                    break
        if related:
            headline_clues = ["A headline appeared within a day of the selected date or a large recent move:"]
            for direction, item in related[:3]:
                relation = "the selected day" if direction == "selected" else f"the largest move {direction}"
                headline_clues.append(f"• Near {relation}: “{item['title']}” ({item['publisher']}, {item['date']}).")
            headline_clues.append("The timing is a clue to explore, not proof the headline caused the move.")
        else:
            headline_clues = ["I couldn't find a headline dated near those largest daily moves in the available feed, so I can't point to a specific event as the cause. The chart and headlines offer clues, but they don't prove why a stock moved."]
        return [("PRICE TRAIL", "\n".join(trail)),
                ("CHART CLUES", "\n".join(chart_clues) if chart_clues else "Not enough benchmark history for a comparison yet."),
                ("HEADLINES TO CHECK", "\n".join(headline_clues))]

    @staticmethod
    def _as_pct(value):
        return "unavailable" if value is None or pd.isna(value) else f"{value:+.1%}"

    def _open_company_catalog(self):
        """Show a searchable catalogue from the CompaniesMarketCap snapshot."""
        win = tk.Toplevel(self)
        win.title("Copperline · Top 100 companies")
        win.geometry("880x720")
        win.minsize(700, 520)
        win.configure(bg=BG)
        ttk.Label(win, text="Top 100 companies", style="Title.TLabel").pack(anchor="w", padx=18, pady=(16, 2))
        ttk.Label(win, text="Search by company name or ticker, then open a company to load its chart.", style="Sub.TLabel").pack(anchor="w", padx=20, pady=(0, 12))
        searchbar = ttk.Frame(win); searchbar.pack(fill="x", padx=18, pady=(0, 8))
        ttk.Label(searchbar, text="Search").pack(side="left", padx=(0, 8))
        query = tk.StringVar()
        search = ttk.Entry(searchbar, textvariable=query)
        search.pack(side="left", fill="x", expand=True)
        holder = ttk.Frame(win); holder.pack(fill="both", expand=True, padx=18)
        tree = ttk.Treeview(holder, columns=("rank", "company", "ticker"), show="headings", selectmode="browse")
        tree.heading("rank", text="Rank"); tree.heading("company", text="Company"); tree.heading("ticker", text="Ticker")
        tree.column("rank", width=70, anchor="center", stretch=False)
        tree.column("company", width=520, anchor="w")
        tree.column("ticker", width=130, anchor="center", stretch=False)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True); scroll.pack(side="right", fill="y")
        self.catalog_window = win
        self.company_tree = tree
        bottom = ttk.Frame(win); bottom.pack(fill="x", padx=18, pady=12)
        status = ttk.Label(bottom, text=f"100 entries · list snapshot {COMPANY_SNAPSHOT_DATE}", style="Sub.TLabel")
        status.pack(side="left")

        def populate(*_):
            term = query.get().strip().casefold()
            tree.delete(*tree.get_children())
            for rank, name, ticker in TOP_100:
                if term and term not in name.casefold() and term not in ticker.casefold() and term not in str(rank):
                    continue
                tree.insert("", "end", iid=str(rank), values=(rank, name, ticker))
            count = len(tree.get_children())
            status.config(text=f"{count} companies shown · list snapshot {COMPANY_SNAPSHOT_DATE}")

        def open_selected(_event=None):
            selection = tree.selection()
            if not selection: return
            rank, name, ticker = tree.item(selection[0], "values")
            self._open_company_detail(str(name), str(ticker), int(rank))

        query.trace_add("write", populate)
        tree.bind("<Double-1>", open_selected)
        ttk.Button(bottom, text="Open company", command=open_selected).pack(side="right")
        populate()
        search.focus_set()

    def _open_company_detail(self, name, symbol, rank):
        """Load one selected company in a responsive detail window."""
        win = tk.Toplevel(self)
        win.title(f"Copperline · {name} ({symbol})")
        win.geometry("920x720")
        win.minsize(700, 560)
        win.configure(bg=BG)
        ttk.Label(win, text=f"{name}  ·  {symbol}", style="Title.TLabel").pack(anchor="w", padx=20, pady=(16, 2))
        ttk.Label(win, text=f"CompaniesMarketCap rank #{rank} · Yahoo Finance adjusted-price history", style="Sub.TLabel").pack(anchor="w", padx=22)
        quote = ttk.Label(win, text="Loading price history…", font=("Segoe UI", 16, "bold")); quote.pack(anchor="w", padx=20, pady=(14, 2))
        asof = ttk.Label(win, text="", style="Sub.TLabel"); asof.pack(anchor="w", padx=22)
        returns_label = ttk.Label(win, text="", wraplength=850); returns_label.pack(anchor="w", padx=20, pady=8)
        fig = Figure(figsize=(8.6, 3.8), dpi=90, facecolor=PANEL)
        ax = fig.add_subplot(111); ax.set_facecolor(PANEL)
        chart = FigureCanvasTkAgg(fig, master=win); chart.get_tk_widget().pack(fill="both", expand=True, padx=18, pady=6)
        status = ttk.Label(win, text="", style="Sub.TLabel", wraplength=850); status.pack(anchor="w", padx=20, pady=(2, 8))
        actions = ttk.Frame(win); actions.pack(fill="x", padx=18, pady=(0, 16))
        ask = ttk.Button(actions, text="Ask Scout about this company", state="disabled")
        ask.pack(side="left")

        # Copy benchmark data on the UI thread before starting background work.
        benchmark = self.prices.get("SPY", pd.Series(dtype=float)).copy()
        def worker():
            try:
                prices = data.fetch_symbol(symbol, "2y")
                market = benchmark
                if market.empty:
                    try: market = data.fetch_symbol("SPY", "2y")
                    except Exception: market = pd.Series(dtype=float)
                headlines = data.fetch_news(symbol)
                self.after(0, lambda: loaded(prices, market, headlines, None))
            except Exception as exc:
                self.after(0, lambda msg=str(exc): loaded(None, None, [], msg))

        def loaded(prices, market, headlines, error):
            if error:
                quote.config(text="Price history unavailable")
                status.config(text=f"I couldn't load this company from Yahoo Finance. {error[:220]}")
                return
            last = float(prices.iloc[-1]); previous = float(prices.iloc[-2]) if len(prices) > 1 else last
            daily = last / previous - 1 if previous else 0
            quote.config(text=f"${last:,.2f}  ·  {daily:+.2%} today")
            asof.config(text=f"As of {pd.Timestamp(prices.index[-1]).date()} · last available trading day")
            return_1m = analysis.period_return(prices, 21)
            return_1y = analysis.period_return(prices, 252)
            returns_label.config(text=f"1 month: {self._as_pct(return_1m)}   ·   1 year: {self._as_pct(return_1y)}")
            win.company_prices = prices
            win.company_benchmark = market
            visible = prices.iloc[-253:]
            ax.clear(); ax.set_facecolor(PANEL); ax.tick_params(colors=MUTED, labelsize=8)
            for spine in ax.spines.values(): spine.set_color("#354253")
            ax.plot(visible.index, visible.values, color=BLUE, lw=1.7, label="Adjusted close")
            for length, color in ((50, GREEN), (200, "#f7b955")):
                ax.plot(visible.index, prices.rolling(length).mean().reindex(visible.index), color=color, lw=1.1, label=f"{length}-day average")
            ax.legend(loc="upper left", facecolor=PANEL, edgecolor=PANEL, labelcolor=FG, fontsize=8)
            ax.grid(alpha=.12); fig.tight_layout(pad=1); chart.draw_idle()
            status.config(text="Double-check whether this ticker has public daily trading data. Private-company estimates and some foreign listings may not be available from Yahoo Finance.")
            ask.config(state="normal", command=lambda: self._open_companion(symbol, prices_override=prices,
                market_override=market, news_override=headlines))

        threading.Thread(target=worker, daemon=True).start()

    def export(self):
        if not self.metrics:
            messagebox.showinfo("Nothing to export", "Load stock data first."); return
        stamp = datetime.now().strftime("%Y-%m-%d")
        folder = filedialog.askdirectory(title="Choose a folder for the report and metrics")
        if not folder: return
        report = [f"Copperline report — {stamp}", "For educational purposes only. Not financial advice.", ""]
        for s in self.card_symbols:
            paragraph, _ = analysis.describe(s, self._visible(self.prices[s]), self._visible(self.prices["SPY"]), pd.DataFrame())
            report.extend([f"{s}:", paragraph, "", "Headlines:"])
            report.extend([f"- {x['title']} | {x['publisher']} | {x['date']}" for x in self.news.get(s, [])] or ["No headlines available"])
            report.append("")
        Path(folder, f"copperline-report-{stamp}.txt").write_text("\n".join(report), encoding="utf-8")
        with Path(folder, f"copperline-metrics-{stamp}.csv").open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f); writer.writerow(["symbol", "metric", "value"])
            for symbol, values in self.metrics.items():
                for key, value in values.items():
                    if isinstance(value, dict):
                        for subkey, subvalue in value.items(): writer.writerow([symbol, f"{key}_{subkey}", subvalue])
                    else: writer.writerow([symbol, key, value])
        messagebox.showinfo("Export complete", f"Saved report and metrics in {folder}")


if __name__ == "__main__":
    try: StockApp().mainloop()
    except Exception as exc: messagebox.showerror("Startup problem", f"The app could not start: {exc}")
