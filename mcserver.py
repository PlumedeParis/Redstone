"""Drive a local Paper 1.21.11 server over RCON (used for in-game testing only;
the delivered world contains no command blocks and needs no commands)."""
import socket, struct, subprocess, time, os, shutil, re

PAPER = '/home/user/paper'
PORT = 25575
PASS = 'snaketest'


class Rcon:
    def __init__(self, host='127.0.0.1', port=PORT, pw=PASS):
        self.s = socket.create_connection((host, port), timeout=30)
        self.rid = 0
        self._send(3, pw)
        rid, typ, _ = self._recv()
        if rid == -1: raise RuntimeError('rcon auth failed')
    def _send(self, typ, body):
        self.rid += 1
        b = body.encode() + b'\x00\x00'
        self.s.sendall(struct.pack('<iii', len(b) + 8, self.rid, typ) + b)
    def _recvn(self, n):
        out = b''
        while len(out) < n:
            c = self.s.recv(n - len(out))
            if not c: raise EOFError
            out += c
        return out
    def _recv(self):
        ln = struct.unpack('<i', self._recvn(4))[0]
        d = self._recvn(ln)
        rid, typ = struct.unpack('<ii', d[:8])
        return rid, typ, d[8:-2].decode('utf-8', 'replace')
    def cmd(self, c):
        self._send(2, c)
        return self._recv()[2]


def write_props(world='world', sim_dist=16, view_dist=16):
    props = {
        'enable-rcon': 'true', 'rcon.port': str(PORT), 'rcon.password': PASS,
        'level-name': world, 'level-type': 'minecraft\\:flat',
        'generator-settings': '{"layers"\\:[{"block"\\:"minecraft\\:air","height"\\:1}],"biome"\\:"minecraft\\:the_void"}',
        'generate-structures': 'false', 'spawn-protection': '0', 'online-mode': 'false',
        'simulation-distance': str(sim_dist), 'view-distance': str(view_dist),
        'spawn-monsters': 'false', 'spawn-animals': 'false', 'gamemode': 'creative',
        'max-tick-time': '-1', 'sync-chunk-writes': 'false',
    }
    path = os.path.join(PAPER, 'server.properties')
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    seen = set(); out = []
    for ln in lines:
        k = ln.split('=', 1)[0]
        if k in props: out.append(f'{k}={props[k]}'); seen.add(k)
        else: out.append(ln)
    for k, v in props.items():
        if k not in seen: out.append(f'{k}={v}')
    open(path, 'w').write('\n'.join(out) + '\n')


class Server:
    def __init__(self, world='world'):
        self.world = world
        self.log = open(os.path.join(PAPER, 'server_run.log'), 'w')
        write_props(world)
        self.p = subprocess.Popen(['java', '-Xmx6G', '-jar', 'paper.jar', '--nogui'], cwd=PAPER,
                                  stdin=subprocess.PIPE, stdout=self.log, stderr=subprocess.STDOUT)
        t0 = time.time()
        while True:
            txt = open(os.path.join(PAPER, 'server_run.log')).read()
            if 'Done (' in txt and 'RCON running' in txt: break
            if self.p.poll() is not None: raise RuntimeError('server died:\n' + txt[-3000:])
            if time.time() - t0 > 240: raise RuntimeError('server start timeout')
            time.sleep(1)
        self.r = Rcon()
    def cmd(self, c): return self.r.cmd(c)
    def stop(self):
        try: self.r.cmd('stop')
        except Exception: pass
        try: self.p.wait(120)
        except Exception: self.p.kill()


def is_block(srv, x, y, z, state):
    out = srv.cmd(f'execute if block {x} {y} {z} {state}')
    return out.startswith('Test passed')
