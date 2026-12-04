"""İki oyunculu TCP oturumu. Oyun ve soket işlemleri tek iş parçacığında yürür."""

import json
import queue
import select
import socket
import threading

from game import BOARD_SIZE, CellState, Game, InvalidMove, Move, Player


def player_view(game, viewer, actor=None, result=None):
    def board(owner):
        return [[cell.value for cell in row] for row in game.board_view(viewer, owner)]

    def stock(owner):
        return {m.value: game.remaining(owner, m) for m in (Move.RADAR, Move.TORPEDO)}

    view = {
        "type": "state", "own": board(viewer), "target": board(viewer.opponent),
        "stock": stock(viewer), "enemy_stock": stock(viewer.opponent),
        "your_turn": game.turn is viewer,
        "won": None if game.winner is None else game.winner is viewer,
        "last": None,
    }
    if result is not None:
        last = {"yours": actor is viewer, "move": result.move.value, "cell": list(result.anchor)}
        if result.move is Move.RADAR:
            if actor is viewer:
                last["count"] = result.radar_count
        else:
            last.update(hits=len(result.hits), misses=len(result.misses))
        view["last"] = last
    return view


def _coordinates(value):
    return isinstance(value, list) and len(value) == 2 and all(type(n) is int for n in value)


def _validate_server_message(message):
    """Yanlış bir servise bağlanılırsa hatalı veri arayüze ulaşmasın."""
    if message.get("type") == "error" and isinstance(message.get("message"), str):
        return
    if message.get("type") != "state" or type(message["your_turn"]) is not bool:
        raise ValueError
    if message["won"] is not None and type(message["won"]) is not bool:
        raise ValueError
    for key in ("own", "target"):
        board = message[key]
        if len(board) != BOARD_SIZE or any(len(row) != BOARD_SIZE for row in board):
            raise ValueError
        for row in board:
            for value in row:
                CellState(value)
    for stock in (message["stock"], message["enemy_stock"]):
        if any(type(stock[m.value]) is not int for m in (Move.RADAR, Move.TORPEDO)):
            raise ValueError
    last = message["last"]
    if last is not None:
        move = Move(last["move"])
        if type(last["yours"]) is not bool or not _coordinates(last["cell"]):
            raise ValueError
        if not all(0 <= n < BOARD_SIZE for n in last["cell"]):
            raise ValueError
        if move is Move.RADAR:
            if last["yours"] and type(last["count"]) is not int:
                raise ValueError
        elif type(last["hits"]) is not int or type(last["misses"]) is not int:
            raise ValueError


def _send(sock, message):
    sock.sendall(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")


class NetworkSession:
    """Adres verilmezse bir rakip bekler. Tk yalnızca kuyrukları kullanır."""

    def __init__(self, port, address=None):
        self.events = queue.Queue()
        self._moves = queue.Queue()
        self._stopped = threading.Event()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._worker = threading.Thread(target=self._run, args=(address, port), daemon=True)
        self._worker.start()

    def send_move(self, move, cell):
        self._moves.put({"type": "move", "move": move.value, "cell": list(cell)})

    def close(self):
        self._stopped.set()
        sock = self._socket
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        sock.close()

    def _run(self, address, port):
        sock = self._socket
        connected = False
        try:
            if address is None:
                sock.bind(("", port))
                sock.listen(1)
                self.events.put({"type": "listening", "port": sock.getsockname()[1]})
                peer, _ = sock.accept()
                sock.close()
                self._socket = sock = peer
                game = Game()
            else:
                sock.settimeout(5)
                sock.connect((address, port))
                game = None
            connected = True
            sock.settimeout(5)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            if hasattr(socket, "SIO_KEEPALIVE_VALS"):
                sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, 15000, 3000))
            if game is not None:
                self._publish(sock, game)
            self._exchange(sock, game)
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
            if not self._stopped.is_set():
                if connected and isinstance(error, OSError):
                    message = "Rakiple bağlantı kesildi."
                elif connected:
                    message = "Geçersiz oyun verisi alındığı için bağlantı kapatıldı."
                elif address is None:
                    message = f"Oyun kurulamadı. Portu kontrol et. {error}"
                else:
                    message = f"Sunucuya bağlanılamadı. IP adresini ve portu kontrol et. {error}"
                self.events.put({"type": "closed", "message": message})
        finally:
            sock.close()

    def _publish(self, sock, game, actor=None, result=None):
        _send(sock, player_view(game, Player.SECOND, actor, result))
        self.events.put(player_view(game, Player.FIRST, actor, result))

    def _apply(self, sock, game, actor, request):
        try:
            if request.get("type") != "move" or not _coordinates(request.get("cell")):
                raise ValueError
            move = Move(request.get("move"))
            result = game.play(actor, move, tuple(request["cell"]))
        except (ValueError, TypeError) as error:
            reason = str(error) if isinstance(error, InvalidMove) else "Hamle biçimi geçersiz."
            response = {"type": "error", "message": reason}
            if actor is Player.FIRST:
                self.events.put(response)
            else:
                _send(sock, response)
        else:
            self._publish(sock, game, actor, result)

    def _exchange(self, sock, game):
        buffer = bytearray()
        while not self._stopped.is_set():
            try:
                request = self._moves.get_nowait()
            except queue.Empty:
                pass
            else:
                if game is None:
                    _send(sock, request)
                else:
                    self._apply(sock, game, Player.FIRST, request)
            if not select.select([sock], [], [], 0.03)[0]:
                continue
            data = sock.recv(8192)
            if not data:
                raise ConnectionError
            buffer.extend(data)
            while b"\n" in buffer:
                end = buffer.index(b"\n")
                if end > 16384:
                    raise ValueError
                message = json.loads(buffer[:end].decode("utf-8"))
                del buffer[:end + 1]
                if not isinstance(message, dict):
                    raise ValueError
                if game is None:
                    _validate_server_message(message)
                    self.events.put(message)
                else:
                    self._apply(sock, game, Player.SECOND, message)
            if len(buffer) > 16384:
                raise ValueError
