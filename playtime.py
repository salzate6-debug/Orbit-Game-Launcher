"""Una sola fuente de tiempo para la ficha, las tarjetas y la bandeja."""
import time

def hms(seconds):
    hours,rem = divmod(max(0,int(seconds)),3600)
    minutes,seconds = divmod(rem,60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"

class Playtime:
    def __init__(self,game):
        self.key = game["id"]
        self.name = game["name"]
        self.initial = game["seconds"]
        self.started = time.monotonic()
        self.wall = time.time()
        self.origin = self.started
        self.stopped = None
        self.saved = 0.
        self.elapsed = 0.
        self.last = self.wall
        self.dirty = True
        self.phase = "playing"
        self.detected = True

    def sync(self,state):
        # La gracia final se excluye. Una transferencia confirmada conserva el reloj.
        phase,start,end,_ = state
        self.phase = phase
        self.detected = start is not None
        if self.detected:
            self.started = start
            if phase=="playing":
                end = min(time.monotonic(),end+.5)
            self.elapsed = max(0.,end-start)
            self.last = self.wall+(end-self.origin)
        if phase=="done":
            self.stopped = end

    def sample(self,finished=False):
        if self.stopped is None:
            now = time.monotonic()
            self.elapsed = max(0.,now-self.started)
            self.last = time.time()
            if finished:
                self.stopped = now

    @property
    def clock(self):
        return hms(self.elapsed)

    def save(self,library,force=False):
        # El marcador avanza solo tras confirmar la transacción.
        if not self.detected:
            return
        delta = self.elapsed-self.saved
        if self.dirty or delta>=10 or (delta>0 and force):
            library.record(self.key,delta,self.last)
            self.saved = self.elapsed
            self.dirty = False
