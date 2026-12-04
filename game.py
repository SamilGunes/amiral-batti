"""Amiral Battı kuralları ve bilgisayar oyuncusu."""

from dataclasses import dataclass
from enum import Enum
from random import Random


BOARD_SIZE = 10
FLEET = (5, 4, 3, 3, 2)
Cell = tuple[int, int]


class Player(Enum):
    FIRST = 1
    SECOND = 2

    @property
    def opponent(self) -> "Player":
        return Player.SECOND if self is Player.FIRST else Player.FIRST


class Move(Enum):
    FIRE = "ates"
    RADAR = "radar"
    TORPEDO = "torpido"

    @property
    def size(self) -> int:
        return {Move.FIRE: 1, Move.RADAR: 4, Move.TORPEDO: 3}[self]


class CellState(Enum):
    WATER = "su"
    SHIP = "gemi"
    HIT = "isabet"
    MISS = "iska"


class InvalidMove(ValueError):
    pass


@dataclass(frozen=True)
class MoveResult:
    move: Move
    anchor: Cell
    hits: tuple[Cell, ...] = ()
    misses: tuple[Cell, ...] = ()
    radar_count: int | None = None
    winner: Player | None = None


def cell_name(cell: Cell) -> str:
    row, column = cell
    return f"{chr(ord('A') + column)}{row + 1}"


def fits(anchor: Cell, size: int) -> bool:
    row, column = anchor
    return 0 <= row <= BOARD_SIZE - size and 0 <= column <= BOARD_SIZE - size


def area_cells(anchor: Cell, size: int) -> tuple[Cell, ...]:
    row, column = anchor
    return tuple(
        (r, c)
        for r in range(row, row + size)
        for c in range(column, column + size)
    )


def _place_fleet(rng: Random) -> set[Cell]:
    occupied: set[Cell] = set()
    for length in FLEET:
        candidates = []
        for row, column in area_cells((0, 0), BOARD_SIZE):
            if column + length <= BOARD_SIZE:
                horizontal = tuple((row, column + offset) for offset in range(length))
                if occupied.isdisjoint(horizontal):
                    candidates.append(horizontal)
            if row + length <= BOARD_SIZE:
                vertical = tuple((row + offset, column) for offset in range(length))
                if occupied.isdisjoint(vertical):
                    candidates.append(vertical)
        occupied.update(rng.choice(candidates))
    return occupied


class Game:
    def __init__(self, rng: Random | None = None):
        rng = rng if rng is not None else Random()
        self._ships = {player: _place_fleet(rng) for player in Player}
        self._shots: dict[Player, set[Cell]] = {player: set() for player in Player}
        self._remaining = {player: {Move.RADAR: 3, Move.TORPEDO: 2} for player in Player}
        self.turn = Player.FIRST
        self.winner: Player | None = None

    def remaining(self, player: Player, move: Move) -> int:
        return self._remaining[player][move]

    def board_view(self, viewer: Player, owner: Player) -> tuple[tuple[CellState, ...], ...]:
        """Bakış açısına göre gemileri gizleyen, salt okunur tahta görünümü."""
        ships, shots = self._ships[owner], self._shots[owner]

        def state(cell: Cell) -> CellState:
            if cell in shots:
                return CellState.HIT if cell in ships else CellState.MISS
            if viewer is owner and cell in ships:
                return CellState.SHIP
            return CellState.WATER

        return tuple(
            tuple(state((row, column)) for column in range(BOARD_SIZE))
            for row in range(BOARD_SIZE)
        )

    def play(self, player: Player, move: Move, anchor: Cell) -> MoveResult:
        if self.winner is not None:
            raise InvalidMove("Oyun sona erdi.")
        if player is not self.turn:
            raise InvalidMove("Hamle sırası diğer oyuncuda.")
        if not fits(anchor, move.size):
            raise InvalidMove("Seçilen alan tahta dışına taşıyor.")
        if move is not Move.FIRE and self.remaining(player, move) == 0:
            raise InvalidMove("Bu özel hamle için hakkın kalmadı.")

        enemy = player.opponent
        ships, shots = self._ships[enemy], self._shots[enemy]
        new_targets = tuple(cell for cell in area_cells(anchor, move.size) if cell not in shots)
        if move is Move.FIRE and not new_targets:
            raise InvalidMove("Bu kareye daha önce ateş edildi.")

        hits = ()
        misses = ()
        radar_count = None
        if move is Move.RADAR:
            radar_count = sum(cell in ships for cell in new_targets)
        else:
            hits = tuple(cell for cell in new_targets if cell in ships)
            misses = tuple(cell for cell in new_targets if cell not in ships)
            shots.update(new_targets)
            if ships <= shots:
                self.winner = player

        if move is not Move.FIRE:
            self._remaining[player][move] -= 1
        self.turn = enemy
        return MoveResult(move, anchor, hits, misses, radar_count, self.winner)


class ComputerOpponent:
    def __init__(self, rng: Random | None = None):
        self._rng = rng if rng is not None else Random()
        self._radar_area: tuple[Cell, ...] = ()

    def choose_move(self, game: Game) -> tuple[Move, Cell]:
        player = Player.SECOND
        board = game.board_view(player, player.opponent)
        unknown = {
            cell for cell in area_cells((0, 0), BOARD_SIZE)
            if board[cell[0]][cell[1]] is CellState.WATER
        }
        radar_targets = sorted(unknown.intersection(self._radar_area))
        self._radar_area = ()
        if radar_targets:
            return Move.FIRE, self._rng.choice(radar_targets)

        roll = self._rng.random()
        for move, limit in ((Move.RADAR, 0.18), (Move.TORPEDO, 0.40)):
            if roll < limit and game.remaining(player, move):
                anchors = area_cells((0, 0), BOARD_SIZE - move.size + 1)
                best = max(anchors, key=lambda cell: len(unknown.intersection(area_cells(cell, move.size))))
                if len(unknown.intersection(area_cells(best, move.size))) > 1:
                    return move, best

        return Move.FIRE, self._rng.choice(sorted(unknown))

    def observe(self, result: MoveResult) -> None:
        if result.radar_count:
            self._radar_area = area_cells(result.anchor, result.move.size)
