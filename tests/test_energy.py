"""GPU integration, missing telemetry, lifecycle attribution and durable pricing."""
import math
import tempfile
import threading
import time
import unittest
from pathlib import Path

from app.energy import EnergyStore
from app.jobs import StudioJobs


class Clock:
    def __init__(self):
        self.value = 0.0
        self.wall = 1000.0

    def monotonic(self):
        return self.value

    def time(self):
        return self.wall + self.value

    def step(self, seconds):
        self.value += seconds


class EnergyAccounting(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'energy.sqlite3'
        self.clock = Clock()
        self.store = self.open_store()

    def open_store(self):
        return EnergyStore(self.path, monotonic=self.clock.monotonic, wall_clock=self.clock.time)

    def start(self, identity='one'):
        self.store.start_job({'id':identity,'model':'Test model','kind':'image','started_at':self.clock.time()})

    def test_known_integral_pricing_and_overhead_recalculated_without_touching_gpu_measurement(self):
        self.start()
        self.store.sample(360)
        for _ in range(5):
            self.clock.step(2)
            self.store.sample(360)
        self.store.finish_job('one','completed')
        row = self.store.snapshot()['recent'][0]
        self.assertAlmostEqual(row['gpu_energy_wh'], 1)
        self.assertEqual(row['sample_count'], 6)
        self.assertEqual(row['coverage_percent'], 100)
        self.assertIsNone(row['cost_eur'])
        data = self.store.update_settings({'price_eur_kwh':.4,'additional_watts':100})
        row = data['recent'][0]
        self.assertAlmostEqual(row['estimated_energy_wh'], 1+100*10/3600)
        self.assertAlmostEqual(row['cost_eur'], (1+100*10/3600)/1000*.4)
        self.assertEqual(row['cost_basis'],'gpu_plus_estimate')
        reopened = self.open_store().snapshot()
        self.assertEqual(reopened['settings'],data['settings'])
        self.assertAlmostEqual(reopened['recent'][0]['gpu_energy_wh'],1)

    def test_gaps_and_na_never_count_as_zero_or_bridge_missing_period(self):
        self.start()
        self.store.sample(360)
        self.clock.step(2);self.store.sample(None)
        self.clock.step(2);self.store.sample(360)
        self.clock.step(2);self.store.sample(360)
        self.clock.step(24);self.store.sample(360)
        self.clock.step(1);self.store.finish_job('one','cancelled')
        row = self.store.snapshot()['recent'][0]
        self.assertAlmostEqual(row['gpu_energy_wh'],.3)
        self.assertEqual(row['measured_seconds'],3)
        self.assertAlmostEqual(row['coverage_percent'],3/31*100)
        self.assertEqual(row['status'],'cancelled')

    def test_varying_readings_use_trapezoids_and_finish_at_job_boundary(self):
        self.start()
        self.store.sample(100)
        self.clock.step(2);self.store.sample(300)
        self.clock.step(2);self.store.sample(500)
        self.clock.step(1);self.store.finish_job('one','completed')
        row = self.store.snapshot()['recent'][0]
        self.assertAlmostEqual(row['gpu_energy_wh'], (200*2+400*2+500)/3600)
        self.assertEqual(row['measured_seconds'],5)
        self.clock.step(10);self.store.sample(1000)
        self.assertEqual(self.store.snapshot()['recent'][0],row)

    def test_idle_samples_and_tiny_unsampled_jobs_do_not_fabricate_consumption(self):
        self.store.sample(100)
        self.clock.step(2)
        self.store.sample(100)
        self.assertEqual(self.store.snapshot()['totals']['jobs'],0)
        self.start()
        self.clock.step(.1)
        self.store.finish_job('one','completed')
        row = self.store.snapshot()['recent'][0]
        self.assertEqual(row['sample_count'],0)
        self.assertIsNone(row['gpu_energy_wh'])
        self.assertIsNone(row['cost_eur'])
        self.assertEqual(row['coverage_percent'],0)

    def test_zero_is_valid_but_nonfinite_or_stale_power_is_unavailable(self):
        self.start()
        self.store.sample(0)
        self.clock.step(2);self.store.sample(0)
        self.store.finish_job('one','completed')
        self.assertEqual(self.store.snapshot()['recent'][0]['gpu_energy_wh'],0)
        self.assertEqual(self.store.snapshot()['current']['gpu_power_w'],0)
        self.clock.step(7)
        self.assertIsNone(self.store.snapshot()['current']['gpu_power_w'])
        for value in [math.nan,math.inf,-1,True,'100',10**400]:
            self.store.sample(value)
            self.assertIsNone(self.store.snapshot()['current']['gpu_power_w'])

    def test_restart_retains_partial_job_without_counting_downtime_or_wall_clock_changes(self):
        self.start()
        self.store.sample(360)
        self.clock.wall -= 500
        self.clock.step(2);self.store.sample(360)
        self.clock.step(10000)
        data = self.open_store().snapshot()
        row = data['recent'][0]
        self.assertIsNone(data['active'])
        self.assertEqual(row['status'],'interrupted')
        self.assertAlmostEqual(row['gpu_energy_wh'],.2)
        self.assertEqual(row['duration_seconds'],2)
        self.assertEqual(row['measured_seconds'],2)

    def test_settings_validation_and_unset_tariff(self):
        before = self.store.snapshot()['settings']
        for payload in [{'price_eur_kwh':True},{'price_eur_kwh':math.nan},{'price_eur_kwh':11},
                        {'price_eur_kwh':-.01},{'additional_watts':math.inf},{'additional_watts':5001},
                        {'additional_watts':None},{'additional_watts':'50'},{'unknown':10},
                        {'price_eur_kwh':10**400}]:
            with self.assertRaises(ValueError):
                self.store.update_settings(payload)
            self.assertEqual(self.store.snapshot()['settings'],before)
        self.store.update_settings({'price_eur_kwh':0,'additional_watts':0})
        self.assertEqual(self.store.snapshot()['settings']['price_eur_kwh'],0)
        self.store.update_settings({'price_eur_kwh':None})
        self.assertIsNone(self.store.snapshot()['settings']['price_eur_kwh'])

    def test_sequential_queue_lifecycle_and_cancel_are_attributed_separately(self):
        jobs = StudioJobs(Path(self.directory.name)/'jobs.json')
        jobs.energy = self.store
        first_gate,second_gate,second_started = threading.Event(),threading.Event(),threading.Event()
        def first_work(context):
            first_gate.wait(3)
        def second_work(context):
            second_started.set()
            second_gate.wait(3)
            context.check()
        first = jobs.submit('first','',0,first_work,lambda:None)
        second = jobs.submit('second','',0,second_work,lambda:None)
        self.store.sample(360)
        self.clock.step(2);self.store.sample(360)
        first_gate.set()
        self.assertTrue(second_started.wait(2))
        self.store.sample(720)
        self.clock.step(2);self.store.sample(720)
        jobs.cancel(second['submission']['id'])
        second_gate.set()
        deadline = time.monotonic()+2
        while jobs.snapshot()['active'] and time.monotonic()<deadline:
            time.sleep(.01)
        data = self.store.snapshot()
        self.assertIsNone(data['active'])
        by_id = {r['id']:r for r in data['recent']}
        self.assertEqual(by_id[first['id']]['status'],'completed')
        self.assertEqual(by_id[second['submission']['id']]['status'],'cancelled')
        self.assertAlmostEqual(by_id[first['id']]['gpu_energy_wh'],.2)
        self.assertAlmostEqual(by_id[second['submission']['id']]['gpu_energy_wh'],.4)
        self.assertAlmostEqual(data['totals']['gpu_energy_wh'],.6)


if __name__ == '__main__':
    unittest.main()
