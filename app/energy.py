"""Local, sampled GPU energy accounting for server-owned inference jobs.

This is board-power telemetry, not a wall-socket meter. The integral includes
other GPU activity during the job. Missing samples are never treated as zero.
"""
import math
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path


class EnergyStore:
    MAX_SAMPLE_GAP = 6.0

    def __init__(self, path, *, monotonic=time.monotonic, wall_clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.monotonic, self.wall_clock = monotonic, wall_clock
        self.active = None
        self.latest_power = None
        self.latest_at = None
        self.latest_monotonic = None
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY CHECK(id=1), price_eur_kwh REAL,
                additional_watts REAL NOT NULL DEFAULT 0)""")
            db.execute("INSERT OR IGNORE INTO settings(id) VALUES(1)")
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, model TEXT NOT NULL, kind TEXT NOT NULL,
                status TEXT NOT NULL, started_at REAL NOT NULL, finished_at REAL,
                last_sample_at REAL, duration_seconds REAL NOT NULL DEFAULT 0,
                measured_seconds REAL NOT NULL DEFAULT 0,
                sample_count INTEGER NOT NULL DEFAULT 0,
                gpu_energy_wh REAL NOT NULL DEFAULT 0)""")
            db.execute("CREATE INDEX IF NOT EXISTS energy_jobs_started ON jobs(started_at DESC)")
            # A previous process may have exited without receiving a finish callback.
            # Retain only its already-checkpointed intervals; never count downtime.
            db.execute("""UPDATE jobs SET status='interrupted',
                finished_at=COALESCE(last_sample_at, started_at) WHERE status='running'""")
            self.settings = dict(db.execute("SELECT price_eur_kwh,additional_watts FROM settings WHERE id=1").fetchone())

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def _save_active(self):
        item = self.active
        with self._connect() as db:
            db.execute("""INSERT INTO jobs(id,model,kind,status,started_at,finished_at,
                last_sample_at,duration_seconds,measured_seconds,sample_count,gpu_energy_wh)
                VALUES(:id,:model,:kind,:status,:started_at,:finished_at,:last_sample_at,
                    :duration_seconds,:measured_seconds,:sample_count,:gpu_energy_wh)
                ON CONFLICT(id) DO UPDATE SET status=excluded.status,
                    finished_at=excluded.finished_at,last_sample_at=excluded.last_sample_at,
                    duration_seconds=excluded.duration_seconds,measured_seconds=excluded.measured_seconds,
                    sample_count=excluded.sample_count,gpu_energy_wh=excluded.gpu_energy_wh""", item)

    def start_job(self, job):
        with self.lock:
            if self.active:
                self.finish_job(self.active['id'], 'interrupted')
            self.active = {
                'id': job['id'], 'model': str(job.get('model') or ''), 'kind': str(job.get('kind') or ''),
                'status': 'running', 'started_at': job.get('started_at') or self.wall_clock(),
                'finished_at': None, 'last_sample_at': None, 'duration_seconds': 0.0,
                'measured_seconds': 0.0, 'sample_count': 0, 'gpu_energy_wh': 0.0,
                '_started': self.monotonic(), '_previous': None,
            }
            self._save_active()

    @staticmethod
    def _power(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value) if 0 <= value <= 10000 and math.isfinite(value) else None

    def sample(self, power_w, sampled_at=None):
        value = self._power(power_w)
        with self.lock:
            now = self.monotonic()
            self.latest_power = value
            self.latest_at = sampled_at if sampled_at is not None else self.wall_clock()
            self.latest_monotonic = now
            item = self.active
            if not item:
                return
            item['duration_seconds'] = max(0, now - item['_started'])
            previous = item['_previous']
            if value is not None:
                item['sample_count'] += 1
                item['last_sample_at'] = self.latest_at
                if previous:
                    delta = now - previous[0]
                    if 0 < delta <= self.MAX_SAMPLE_GAP:
                        item['gpu_energy_wh'] += (previous[1] + value) * .5 * delta / 3600
                        item['measured_seconds'] += delta
                item['_previous'] = (now, value)
            else:
                # Do not bridge a missing reading when the sensor recovers.
                item['_previous'] = None
            self._save_active()

    def finish_job(self, identity, status):
        with self.lock:
            item = self.active
            if not item or item['id'] != identity:
                return
            now = self.monotonic()
            previous = item['_previous']
            if previous:
                delta = now - previous[0]
                if 0 < delta <= self.MAX_SAMPLE_GAP:
                    # Hold the final fresh sample only to the actual end of this job.
                    item['gpu_energy_wh'] += previous[1] * delta / 3600
                    item['measured_seconds'] += delta
            item.update(status=status, finished_at=self.wall_clock(),
                        duration_seconds=max(0, now-item['_started']))
            self._save_active()
            self.active = None

    def update_settings(self, data):
        if not isinstance(data, dict) or set(data) - {'price_eur_kwh', 'additional_watts'}:
            raise ValueError('Ungültige Energieeinstellungen.')
        with self.lock:
            updated = dict(self.settings)
            for name, maximum in [('price_eur_kwh', 10), ('additional_watts', 5000)]:
                if name not in data:
                    continue
                value = data[name]
                if value is None and name == 'price_eur_kwh':
                    updated[name] = None
                    continue
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= maximum or not math.isfinite(value):
                    raise ValueError('Strompreis: 0–10 €/kWh. Zusätzliche PC-Leistung: 0–5000 W.')
                updated[name] = float(value)
            with self._connect() as db:
                db.execute('UPDATE settings SET price_eur_kwh=?,additional_watts=? WHERE id=1',
                           (updated['price_eur_kwh'], updated['additional_watts']))
            self.settings = updated
        return self.snapshot()

    def _summary(self, item):
        item = dict(item)
        item.pop('_started', None)
        item.pop('_previous', None)
        measured = item.get('measured_seconds') or 0.0
        duration = item.get('duration_seconds') or 0.0
        energy = item['gpu_energy_wh'] if measured > 0 else None
        item['gpu_energy_wh'] = energy
        item['coverage_percent'] = min(100, measured / duration * 100) if duration > 0 else 0.0
        additional = self.settings['additional_watts']
        item['estimated_energy_wh'] = energy + additional * measured / 3600 if energy is not None else None
        price = self.settings['price_eur_kwh']
        item['cost_eur'] = item['estimated_energy_wh'] / 1000 * price if energy is not None and price is not None else None
        item['cost_basis'] = 'gpu_plus_estimate' if additional > 0 else 'gpu'
        return item

    def snapshot(self, limit=20):
        with self.lock:
            now = self.monotonic()
            fresh = self.latest_monotonic is not None and 0 <= now-self.latest_monotonic <= self.MAX_SAMPLE_GAP
            power = self.latest_power if fresh else None
            current = {
                'gpu_power_w': power,
                'estimated_total_power_w': power+self.settings['additional_watts'] if power is not None else None,
                'sampled_at': self.latest_at, 'sensor': 'nvidia-smi', 'scope': 'gpu',
                'fresh': fresh and power is not None,
            }
            with self._connect() as db:
                rows = db.execute('SELECT * FROM jobs ORDER BY started_at DESC LIMIT ?', (max(1, min(100, limit)),)).fetchall()
                totals = dict(db.execute("""SELECT COUNT(*) jobs,
                    COALESCE(SUM(duration_seconds),0) duration_seconds,
                    COALESCE(SUM(measured_seconds),0) measured_seconds,
                    COALESCE(SUM(gpu_energy_wh),0) gpu_energy_wh FROM jobs""").fetchone())
            active = None
            if self.active:
                active_data = dict(self.active)
                active_data['duration_seconds'] = max(0, now-self.active['_started'])
                active = self._summary(active_data)
                totals['duration_seconds'] += active_data['duration_seconds']-self.active['duration_seconds']
            recent = [active if active and row['id'] == active['id'] else self._summary(row) for row in rows]
            return {'settings': dict(self.settings), 'current': current, 'active': active,
                    'recent': recent, 'totals': self._summary(totals)}

    def resource_snapshot(self):
        data = self.snapshot(limit=1)
        recent = data.pop('recent')
        data['last'] = recent[0] if recent else None
        return data
