from threading import Event, Thread
from unittest import TestCase
from unittest.mock import Mock, patch

from server.worker import publish_pending


class WorkerPublicationTest(TestCase):
    def test_global_dispatch_runs_while_manual_dispatch_is_waiting(self):
        stopped = Event()
        manual_started = Event()
        global_started = Event()
        release_manual = Event()
        calls = []

        def tick(*, recent_manual):
            calls.append(recent_manual)
            if recent_manual:
                manual_started.set()
                release_manual.wait(10)
            else:
                global_started.set()
            return True

        publisher = Thread(target=publish_pending, args=(Mock(tick=tick), stopped), daemon=True)
        with patch('server.worker.worker_status'):
            publisher.start()
            try:
                self.assertTrue(manual_started.wait(3))
                self.assertTrue(global_started.wait(4))
                self.assertFalse(release_manual.is_set())
            finally:
                stopped.set()
                release_manual.set()
                publisher.join(5)
        self.assertFalse(publisher.is_alive())
        self.assertEqual(calls, [True, False])
