import unittest
from random import Random

from game import (
    BOARD_SIZE, FLEET, CellState, ComputerOpponent, Game, InvalidMove, Move, Player,
    area_cells, cell_name,
)


FIRST = Player.FIRST
SECOND = Player.SECOND
ALL_CELLS = area_cells((0, 0), BOARD_SIZE)


def cells_with(board, state):
    return {cell for cell in ALL_CELLS if board[cell[0]][cell[1]] is state}


class GameTests(unittest.TestCase):
    def setUp(self):
        self.game = Game(Random(320))

    def test_fleets_are_random_non_overlapping_and_hidden(self):
        layouts = set()
        for seed in range(12):
            game = Game(Random(seed))
            for owner in Player:
                friendly = game.board_view(owner, owner)
                self.assertEqual(tuple(map(len, friendly)), (10,) * 10)
                ships = cells_with(friendly, CellState.SHIP)
                self.assertEqual(len(ships), sum(FLEET))
                self.assertEqual(cells_with(game.board_view(owner.opponent, owner), CellState.WATER), set(ALL_CELLS))
                layouts.add(frozenset(ships))
        self.assertGreater(len(layouts), 1)
        self.assertEqual(cell_name((0, 0)), "A1")
        self.assertEqual(cell_name((9, 9)), "J10")

    def test_shots_mark_hits_and_misses_and_cannot_be_repeated(self):
        enemy = self.game.board_view(SECOND, SECOND)
        hit = min(cells_with(enemy, CellState.SHIP))
        miss = min(cells_with(enemy, CellState.WATER))
        first = self.game.play(FIRST, Move.FIRE, hit)
        self.assertEqual(first.hits, (hit,))
        self.assertEqual(self.game.turn, SECOND)
        self.game.play(SECOND, Move.FIRE, (0, 0))
        with self.assertRaises(InvalidMove):
            self.game.play(FIRST, Move.FIRE, hit)
        self.assertEqual(self.game.turn, FIRST)
        second = self.game.play(FIRST, Move.FIRE, miss)
        self.assertEqual(second.misses, (miss,))
        target = self.game.board_view(FIRST, SECOND)
        self.assertEqual(cells_with(target, CellState.HIT), {hit})
        self.assertEqual(cells_with(target, CellState.MISS), {miss})
        self.assertFalse(cells_with(target, CellState.SHIP))

    def test_invalid_moves_preserve_turn_boards_and_rights(self):
        before = self.game.board_view(SECOND, SECOND)
        for move, anchors in (
            (Move.FIRE, ((-1, 0), (0, 10))),
            (Move.RADAR, ((7, 6), (6, 7), (0, -1))),
            (Move.TORPEDO, ((8, 7), (7, 8), (-1, 0))),
        ):
            with self.subTest(move=move):
                with self.assertRaises(InvalidMove):
                    self.game.play(SECOND, move, (0, 0))
                for anchor in anchors:
                    with self.assertRaises(InvalidMove):
                        self.game.play(FIRST, move, anchor)
        self.assertEqual(self.game.turn, FIRST)
        self.assertEqual(self.game.board_view(SECOND, SECOND), before)
        for player in Player:
            self.assertEqual(self.game.remaining(player, Move.RADAR), 3)
            self.assertEqual(self.game.remaining(player, Move.TORPEDO), 2)
        self.game.play(FIRST, Move.RADAR, (6, 6))
        self.game.play(SECOND, Move.TORPEDO, (7, 7))
        self.assertEqual(self.game.turn, FIRST)

    def test_radar_uses_top_left_and_excludes_hits_without_firing(self):
        ships = cells_with(self.game.board_view(SECOND, SECOND), CellState.SHIP)
        anchor = next(cell for cell in area_cells((0, 0), 7) if ships.intersection(area_cells(cell, 4)))
        ships_in_area = ships.intersection(area_cells(anchor, 4))
        hit = min(ships_in_area)
        self.game.play(FIRST, Move.FIRE, hit)
        self.game.play(SECOND, Move.FIRE, (0, 0))
        before = self.game.board_view(SECOND, SECOND)
        result = self.game.play(FIRST, Move.RADAR, anchor)
        self.assertEqual(result.radar_count, len(ships_in_area) - 1)
        self.assertEqual(self.game.board_view(SECOND, SECOND), before)
        self.assertEqual(self.game.remaining(FIRST, Move.RADAR), 2)
        self.assertEqual(self.game.turn, SECOND)

    def test_torpedo_hits_every_square_in_its_area(self):
        anchor = (7, 7)
        area = set(area_cells(anchor, 3))
        ships = cells_with(self.game.board_view(SECOND, SECOND), CellState.SHIP)
        prior_shot = (9, 9)
        self.game.play(FIRST, Move.FIRE, prior_shot)
        self.game.play(SECOND, Move.FIRE, (0, 0))
        result = self.game.play(FIRST, Move.TORPEDO, anchor)
        self.assertEqual(set(result.hits), (area & ships) - {prior_shot})
        self.assertEqual(set(result.misses), (area - ships) - {prior_shot})
        board = self.game.board_view(FIRST, SECOND)
        self.assertEqual(cells_with(board, CellState.HIT) | cells_with(board, CellState.MISS), area)
        self.game.play(SECOND, Move.FIRE, (0, 1))
        result = self.game.play(FIRST, Move.TORPEDO, anchor)
        self.assertFalse(result.hits or result.misses)
        self.assertEqual(self.game.remaining(FIRST, Move.TORPEDO), 0)
        self.assertEqual(self.game.turn, SECOND)

    def test_special_move_limits_are_independent_for_both_players(self):
        for _ in range(3):
            for player in Player:
                self.game.play(player, Move.RADAR, (0, 0))
        for _ in range(2):
            for player in Player:
                with self.assertRaises(InvalidMove):
                    self.game.play(player, Move.RADAR, (0, 0))
                self.game.play(player, Move.TORPEDO, (0, 0))
        for player in Player:
            with self.assertRaises(InvalidMove):
                self.game.play(player, Move.TORPEDO, (0, 0))
            self.assertEqual(self.game.turn, player)
            self.game.play(player, Move.FIRE, (9, 9))

    def test_final_hit_ends_game_and_prevents_further_moves(self):
        ships = sorted(cells_with(self.game.board_view(SECOND, SECOND), CellState.SHIP))
        safe_shots = sorted(cells_with(self.game.board_view(FIRST, FIRST), CellState.WATER))
        for ship, water in zip(ships[:-1], safe_shots):
            self.game.play(FIRST, Move.FIRE, ship)
            self.game.play(SECOND, Move.FIRE, water)
            self.assertIsNone(self.game.winner)
        result = self.game.play(FIRST, Move.FIRE, ships[-1])
        self.assertEqual(result.winner, FIRST)
        self.assertEqual(self.game.winner, FIRST)
        self.assertEqual(self.game.turn, SECOND)
        for move in Move:
            with self.assertRaises(InvalidMove):
                self.game.play(SECOND, move, (0, 0))

    def test_computer_completes_games_using_legal_moves(self):
        computer_moves = set()
        for seed in range(12):
            game = Game(Random(seed))
            computer = ComputerOpponent(Random(seed))
            shots = iter(ALL_CELLS)
            for _ in range(2 * len(ALL_CELLS)):
                if game.turn is FIRST:
                    game.play(FIRST, Move.FIRE, next(shots))
                else:
                    move, cell = computer.choose_move(game)
                    result = game.play(SECOND, move, cell)
                    computer.observe(result)
                    computer_moves.add(move)
                if game.winner is not None:
                    break
            self.assertIsNotNone(game.winner)
        self.assertEqual(computer_moves, set(Move))


if __name__ == "__main__":
    unittest.main()
