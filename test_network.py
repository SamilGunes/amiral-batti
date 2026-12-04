import unittest

from game import CellState, FLEET, Move
from network import NetworkSession


class NetworkTests(unittest.TestCase):
    def event(self, session, kind):
        event = session.events.get(timeout=4)
        self.assertEqual(event["type"], kind, event)
        return event

    def setUp(self):
        self.host = NetworkSession(0)
        self.addCleanup(self.host.close)
        port = self.event(self.host, "listening")["port"]
        self.guest = NetworkSession(port, "127.0.0.1")
        self.addCleanup(self.guest.close)
        self.start = self.states()

    def states(self):
        return self.event(self.host, "state"), self.event(self.guest, "state")

    def test_two_players_take_turns_and_only_receive_their_view(self):
        host, guest = self.start
        self.assertTrue(host["your_turn"])
        self.assertFalse(guest["your_turn"])
        for view in self.start:
            self.assertEqual(sum(row.count(CellState.SHIP.value) for row in view["own"]), sum(FLEET))
            self.assertTrue(all(cell == CellState.WATER.value for row in view["target"] for cell in row))
            self.assertEqual(view["stock"], {"radar": 3, "torpido": 2})

        self.guest.send_move(Move.TORPEDO, (0, 0))
        self.assertIn("sırası", self.event(self.guest, "error")["message"])
        self.host.send_move(Move.RADAR, (9, 9))
        self.assertIn("taşıyor", self.event(self.host, "error")["message"])

        self.host.send_move(Move.RADAR, (0, 0))
        host, guest = self.states()
        self.assertFalse(host["your_turn"])
        self.assertTrue(guest["your_turn"])
        self.assertEqual(host["stock"]["radar"], 2)
        self.assertEqual(guest["stock"]["torpido"], 2)
        expected = sum(row[:4].count(CellState.SHIP.value) for row in guest["own"][:4])
        self.assertEqual(host["last"]["count"], expected)
        self.assertNotIn("count", guest["last"])
        self.assertEqual(host["target"], self.start[0]["target"])

        self.guest.send_move(Move.TORPEDO, (7, 7))
        host, guest = self.states()
        self.assertTrue(host["your_turn"])
        self.assertFalse(guest["your_turn"])
        self.assertEqual(guest["stock"]["torpido"], 1)
        self.assertEqual(host["enemy_stock"], guest["stock"])
        for row in range(10):
            for column in range(10):
                cell = guest["target"][row][column]
                if row >= 7 and column >= 7:
                    self.assertIn(cell, (CellState.HIT.value, CellState.MISS.value))
                    self.assertEqual(cell, host["own"][row][column])
                else:
                    self.assertEqual(cell, CellState.WATER.value)

        self.host.send_move(Move.FIRE, (0, 0))
        host, guest = self.states()
        self.assertEqual(host["target"][0][0], guest["own"][0][0])
        self.assertTrue(guest["your_turn"])

    def test_disconnect_is_reported_to_remaining_player(self):
        self.host.close()
        self.assertIn("bağlantı kesildi", self.event(self.guest, "closed")["message"])


if __name__ == "__main__":
    unittest.main()
