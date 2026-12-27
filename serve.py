"""Stdlib WebSocket server for PLE protocol v1. One task per connection."""
import base64, hashlib, json, os, socket, struct, threading
from harness import Harness

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

class WS:
    def __init__(self, conn):
        self.c, self.buf, self.lock = conn, b"", threading.Lock()
    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.c.recv(65536)
            if not chunk: raise ConnectionError("closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out
    def handshake(self):
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = self.c.recv(4096)
            if not chunk: raise ConnectionError("closed")
            data += chunk
        key = [l.split(":",1)[1].strip() for l in data.decode(errors="replace").split("\r\n")
               if l.lower().startswith("sec-websocket-key:")][0]
        accept = base64.b64encode(hashlib.sha1((key+GUID).encode()).digest()).decode()
        self.c.sendall((f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode())
    def recv(self):
        payload, opcode = b"", None
        while True:
            b0, b1 = self._read(2)
            fin, op, masked, ln = b0 >> 7, b0 & 15, b1 >> 7, b1 & 127
            if ln == 126: ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127: ln = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if masked else b"\0"*4
            data = bytes(x ^ mask[i % 4] for i, x in enumerate(self._read(ln))) if ln else b""
            if op == 8: raise ConnectionError("close frame")
            if op == 9: self._send_raw(10, data); continue
            if opcode is None: opcode = op
            payload += data
            if fin: return payload.decode()
    def _send_raw(self, op, data):
        ln = len(data)
        hdr = bytes([128 | op]) + (bytes([ln]) if ln < 126 else
              b"\x7e" + struct.pack(">H", ln) if ln < 65536 else b"\x7f" + struct.pack(">Q", ln))
        with self.lock: self.c.sendall(hdr + data)
    def send(self, obj): self._send_raw(1, json.dumps(obj).encode())

def handle(conn):
    ws = WS(conn); ws.handshake()
    task = json.loads(ws.recv())
    assert task.get("type") == "task", task
    seq = [0]
    def send(req):
        seq[0] += 1; req["id"] = str(seq[0]); ws.send(req)
        while True:
            msg = json.loads(ws.recv())
            if msg.get("type") == "cancel": raise TimeoutError("cancelled")
            if msg.get("type") == "result" and str(msg.get("id")) == req["id"]: return msg
    h = Harness(send, log=lambda t: ws.send({"type":"log","text":t}),
                      usage=lambda u: ws.send(u))
    try:
        summary = h.run(task)
    except TimeoutError:
        summary = "Cancelled at time limit; files written so far are the deliverables."
    except Exception as e:
        summary = f"Harness error after partial work: {e}"
    ws.send({"type":"done","final_message":summary})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port)); srv.listen(1)
    print(f"listening on {port}", flush=True)
    conn, _ = srv.accept()
    with conn: handle(conn)
