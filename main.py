"""Türkçe Tkinter arayüzü. Oyunu `python main.py` ile açın."""

import ipaddress
import queue
import tkinter as tk

from game import (
    BOARD_SIZE, Cell, CellState, ComputerOpponent, Game, InvalidMove, Move,
    Player, cell_name, fits,
)
from network import NetworkSession, player_view


BG = "#0B1524"
PANEL = "#14243A"
TEXT = "#EDF5FF"
MUTED = "#AAC0D8"
ACCENT = "#76E3D7"
GRID = "#31506C"
CELL_COLORS = {
    CellState.WATER: ("#182E48", "", TEXT),
    CellState.SHIP: ("#246F76", "", TEXT),
    CellState.HIT: ("#A73F4A", "×", "#FFF3F4"),
    CellState.MISS: ("#203B57", "•", "#C0D8EF"),
}
MOVE_DESCRIPTIONS = {
    Move.FIRE: "Ateş etmek için rakip tahtasında bir kare seç.",
    Move.RADAR: "Radar için 4×4 alanın sol üst karesini seç.",
    Move.TORPEDO: "Torpido için 3×3 alanın sol üst karesini seç.",
}


class BoardCanvas(tk.Canvas):
    cell_size = 34
    margin = 28
    edge = margin + BOARD_SIZE * cell_size

    def __init__(self, parent, **kwargs):
        super().__init__(
            parent, width=self.edge + 1, height=self.edge + 1,
            bg=PANEL, highlightthickness=0, **kwargs,
        )

    def draw(self, board):
        self.delete("all")
        half = self.cell_size / 2
        for index in range(BOARD_SIZE):
            position = self.margin + index * self.cell_size + half
            self.create_text(position, self.margin / 2, text=chr(65 + index), fill=MUTED)
            self.create_text(self.margin / 2, position, text=str(index + 1), fill=MUTED)

        for row, states in enumerate(board):
            for column, state in enumerate(states):
                x = self.margin + column * self.cell_size
                y = self.margin + row * self.cell_size
                fill, symbol, ink = CELL_COLORS[CellState(state)]
                self.create_rectangle(x, y, x + self.cell_size, y + self.cell_size,
                                      fill=fill, outline=GRID)
                if symbol:
                    self.create_text(x + half, y + half, text=symbol, fill=ink,
                                     font=("Segoe UI", 17, "bold"))

    def cell_at(self, x: int, y: int) -> Cell | None:
        cell = ((y - self.margin) // self.cell_size, (x - self.margin) // self.cell_size)
        return cell if fits(cell, 1) else None

    def preview(self, cell: Cell | None, size: int = 1):
        self.delete("preview")
        if cell is None:
            return
        row, column = cell
        x = self.margin + column * self.cell_size
        y = self.margin + row * self.cell_size
        self.create_rectangle(
            x + 1, y + 1, min(self.edge - 1, x + size * self.cell_size - 1),
            min(self.edge - 1, y + size * self.cell_size - 1),
            outline=ACCENT if fits(cell, size) else "#FF8790", width=2, tags="preview",
        )


class GameWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Amiral Battı")
        self.root.configure(bg=BG)
        self.root.minsize(850, 666)
        self.computer_timer: str | None = None
        self.hovered_cell: Cell | None = None
        self.session = None
        self.network_timer = None
        self.view = None
        self.pending = False
        self.disconnected = False
        self.root.protocol("WM_DELETE_WINDOW", self._close_window)

        self.menu = tk.Frame(root, bg=BG, padx=22, pady=15)
        self._label(self.menu, "Amiral Battı", size=25, bold=True).pack(anchor="w")
        self._button(self.menu, "Bilgisayara Karşı", self.new_game).pack(fill="x", pady=(14, 20))
        self._label(self.menu, "Ağ üzerinden iki kişilik oyun", size=13, bold=True).pack(anchor="w")
        self.port = self._entry("Port", "5050")
        self.address = self._entry("Sunucu IP adresi (katılırken)", "127.0.0.1")
        modes = tk.Frame(self.menu, bg=BG)
        modes.pack(fill="x", pady=8)
        self._button(modes, "Oyun Kur", lambda: self._start_network(True)).pack(side="left")
        self._button(modes, "Oyuna Katıl", lambda: self._start_network(False)).pack(side="left", padx=8)
        self.cancel = self._button(modes, "İptal", self._show_menu)
        self.menu_status = self._label(self.menu, "", color=ACCENT)
        self.menu_status.config(wraplength=510, justify="left")
        self.menu_status.pack(anchor="w")

        self.layout = layout = tk.Frame(root, bg=BG, padx=22, pady=15)

        heading = tk.Frame(layout, bg=BG)
        heading.pack(fill="x", pady=(0, 12))
        self._label(heading, "Amiral Battı", size=25, bold=True).pack(side="left")
        self._button(heading, "Oyun menüsü", self._show_menu).pack(side="right")
        self.restart = self._button(heading, "Yeni oyun", self.new_game)
        self.turn_label = self._label(heading, "", size=11, bold=True, color=ACCENT)
        self.turn_label.pack(side="right", padx=15)

        boards = tk.Frame(layout, bg=BG)
        boards.pack(fill="x")
        self.friendly_board = self._board_panel(boards, "Senin tahtan", False)
        self.target_board = self._board_panel(boards, "Rakip tahtası", True)
        self.target_board.bind("<Button-1>", self._on_click)
        self.target_board.bind("<Motion>", self._on_motion)
        self.target_board.bind("<Leave>", self._on_leave)

        legend = tk.Frame(layout, bg=BG)
        legend.pack(fill="x", pady=(7, 10))
        for state, text in ((CellState.SHIP, "Gemi"), (CellState.HIT, "İsabet"), (CellState.MISS, "Iska")):
            fill, symbol, ink = CELL_COLORS[state]
            marker = tk.Label(legend, text=symbol or " ", width=2, bg=fill, fg=ink)
            marker.pack(side="left", padx=(0, 5))
            self._label(legend, text, color=MUTED).pack(side="left", padx=(0, 14))
        self.computer_stock = self._label(legend, "", color=MUTED)
        self.computer_stock.pack(side="right")

        actions = tk.Frame(layout, bg=BG)
        actions.pack(fill="x")
        self.move_buttons = {}
        for move in Move:
            button = self._button(actions, "", lambda selected=move: self._select_move(selected))
            button.pack(side="left", padx=(0, 7))
            self.move_buttons[move] = button
        self.hint = self._label(actions, "", color=MUTED)
        self.hint.pack(side="left", padx=6)

        results = tk.Frame(layout, bg=PANEL, padx=10, pady=5)
        results.pack(fill="x", pady=(10, 0))
        self.player_result = self._label(results, "", bg=PANEL)
        self.player_result.pack(anchor="w")
        self.computer_result = self._label(results, "", color=MUTED, bg=PANEL)
        self.computer_result.pack(anchor="w")
        self._show_menu()

    def _entry(self, label, default):
        self._label(self.menu, label, color=MUTED).pack(anchor="w", pady=(8, 2))
        field = tk.Entry(self.menu, font=("Segoe UI", 11))
        field.insert(0, default)
        field.pack(fill="x")
        return field

    @staticmethod
    def _label(parent, text, *, size=10, bold=False, color=TEXT, bg=BG):
        return tk.Label(parent, text=text, bg=bg, fg=color, font=("Segoe UI", size, "bold" if bold else "normal"))

    @staticmethod
    def _button(parent, text, command):
        return tk.Button(
            parent, text=text, command=command, bg=PANEL, fg=TEXT,
            activebackground=ACCENT, activeforeground=BG, disabledforeground=MUTED,
            font=("Segoe UI", 10, "bold"), relief="flat", padx=12, pady=4,
        )

    def _board_panel(self, parent, title, target):
        panel = tk.Frame(parent, bg=PANEL, padx=10, pady=8)
        panel.pack(side="left", padx=(12, 0) if target else 0)
        self._label(panel, title, size=13, bold=True, bg=PANEL).pack(anchor="w", padx=6)
        canvas = BoardCanvas(panel)
        canvas.pack()
        return canvas

    def _stop(self):
        if self.computer_timer is not None:
            self.root.after_cancel(self.computer_timer)
            self.computer_timer = None
        if self.network_timer is not None:
            self.root.after_cancel(self.network_timer)
            self.network_timer = None
        if self.session is not None:
            self.session.close()
            self.session = None
        self.pending = False
        self.disconnected = False

    def _close_window(self):
        self._stop()
        self.root.destroy()

    def _show_menu(self):
        self._stop()
        self.view = None
        self.layout.pack_forget()
        self.menu.pack(expand=True)
        self.cancel.pack_forget()
        self.menu_status.config(text="")

    def new_game(self):
        self._stop()
        self.game = Game()
        self.computer = ComputerOpponent()
        self.enemy_name = "Bilgisayar"
        self.restart.pack(side="right", padx=6)
        self._open_boards()
        self._refresh(player_view(self.game, Player.FIRST))

    def _open_boards(self):
        self.menu.pack_forget()
        self.layout.pack(expand=True)
        self.selected_move = Move.FIRE
        self.hovered_cell = None
        self.player_result.config(text="Sen — Henüz hamle yapılmadı.")
        self.computer_result.config(text=f"{self.enemy_name} — Henüz hamle yapılmadı.")

    def _start_network(self, host):
        try:
            port = int(self.port.get())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.menu_status.config(text="Port için 1 ile 65535 arasında bir sayı gir.")
            return
        address = None
        if not host:
            try:
                address = str(ipaddress.IPv4Address(self.address.get().strip()))
            except ValueError:
                self.menu_status.config(text="Geçerli bir IPv4 adresi gir.")
                return
        self._show_menu()
        self.enemy_name = "Rakip"
        self.restart.pack_forget()
        self.menu_status.config(text="Oyun kuruluyor…" if host else "Sunucuya bağlanılıyor…")
        self.cancel.pack(side="left")
        self.session = NetworkSession(port, address)
        self._poll_network()

    def _poll_network(self):
        self.network_timer = None
        while True:
            try:
                event = self.session.events.get_nowait()
            except queue.Empty:
                break
            kind = event["type"]
            if kind == "listening":
                self.menu_status.config(text=f"{event['port']} numaralı portta rakip bekleniyor…")
            elif kind == "closed":
                self.disconnected = True
                if self.view is None:
                    self.menu_status.config(text=event["message"])
                    self.cancel.pack_forget()
                else:
                    if self.view["won"] is None:
                        self.turn_label.config(text="Bağlantı kesildi")
                    self._refresh_controls()
                    self.hint.config(text=event["message"])
                return
            elif kind == "error":
                self.pending = False
                if self.view is not None:
                    self._refresh_controls()
                    self.hint.config(text=event["message"], fg="#FF9CA3")
            else:
                if self.view is None:
                    self._open_boards()
                self.pending = False
                self._refresh(event)
        self.network_timer = self.root.after(40, self._poll_network)

    def _can_play(self):
        return self.view is not None and self.view["won"] is None and self.view["your_turn"] and not (
            self.pending or self.disconnected
        )

    def _refresh(self, view):
        self.view = view
        self.friendly_board.draw(view["own"])
        self.target_board.draw(view["target"])
        if view["won"] is not None:
            winner_text = "Kazandın!" if view["won"] else f"{self.enemy_name} kazandı."
            self.turn_label.config(text=f"Oyun bitti · {winner_text}")
        else:
            waiting = "Sıra rakipte" if self.session else "Sıra bilgisayarda"
            self.turn_label.config(text="Sıra sende" if view["your_turn"] else waiting)
        radar = view["enemy_stock"][Move.RADAR.value]
        torpedo = view["enemy_stock"][Move.TORPEDO.value]
        self.computer_stock.config(text=f"{self.enemy_name}   Radar {radar}  ·  Torpido {torpedo}")
        last = view["last"]
        if last is not None:
            description = self._describe(last)
            if last["yours"]:
                self.player_result.config(text=f"Sen — {description}")
                self.selected_move = Move.FIRE
            else:
                self.computer_result.config(text=f"{self.enemy_name} — {description}")
        self._refresh_controls()

    def _refresh_controls(self):
        radar = self.view["stock"][Move.RADAR.value]
        torpedo = self.view["stock"][Move.TORPEDO.value]
        labels = {Move.FIRE: "Ateş", Move.RADAR: f"Radar ({radar})", Move.TORPEDO: f"Torpido ({torpedo})"}
        can_play = self._can_play()
        for move, button in self.move_buttons.items():
            available = move is Move.FIRE or self.view["stock"][move.value] > 0
            selected = can_play and move is self.selected_move
            button.config(text=labels[move], state="normal" if can_play and available else "disabled",
                          bg=ACCENT if selected else PANEL, fg=BG if selected else TEXT)
        hint = ""
        if can_play:
            hint = MOVE_DESCRIPTIONS[self.selected_move]
        elif self.pending:
            hint = "Sunucudan hamle sonucu bekleniyor…"
        elif self.view["won"] is None and not self.disconnected:
            hint = f"{self.enemy_name} hamlesini yapıyor…"
        self.hint.config(text=hint, fg=MUTED)
        self.target_board.config(cursor="crosshair" if can_play else "")
        self.target_board.preview(self.hovered_cell if can_play else None, self.selected_move.size)

    def _select_move(self, move):
        self.selected_move = move
        self._refresh_controls()

    def _on_motion(self, event):
        self.hovered_cell = self.target_board.cell_at(event.x, event.y)
        if self._can_play():
            self.target_board.preview(self.hovered_cell, self.selected_move.size)

    def _on_leave(self, _event):
        self.hovered_cell = None
        self.target_board.preview(None)

    def _on_click(self, event):
        cell = self.target_board.cell_at(event.x, event.y)
        if cell is None or not self._can_play():
            return
        if self.session is not None:
            self.pending = True
            self._refresh_controls()
            self.session.send_move(self.selected_move, cell)
            return
        try:
            result = self.game.play(Player.FIRST, self.selected_move, cell)
        except InvalidMove as error:
            self.hint.config(text=str(error), fg="#FF9CA3")
            return

        self._refresh(player_view(self.game, Player.FIRST, Player.FIRST, result))
        if self.game.winner is None:
            self.computer_timer = self.root.after(500, self._computer_turn)

    def _computer_turn(self):
        self.computer_timer = None
        move, cell = self.computer.choose_move(self.game)
        result = self.game.play(Player.SECOND, move, cell)
        self.computer.observe(result)
        self._refresh(player_view(self.game, Player.FIRST, Player.SECOND, result))

    @staticmethod
    def _describe(last) -> str:
        name = cell_name(last["cell"])
        if last["move"] == Move.RADAR.value:
            if "count" in last:
                return f"{name} radarı · 4×4 alanda {last['count']} vurulmamış gemi karesi."
            return f"{name} karesinden başlayan 4×4 alan radarla tarandı."
        if last["move"] == Move.TORPEDO.value:
            return f"{name} torpidosu · {last['hits']} yeni isabet, {last['misses']} yeni ıska."
        return f"{name} · {'İsabet' if last['hits'] else 'Iska'}."


def main():
    root = tk.Tk()
    GameWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
