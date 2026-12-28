"""Exercise the service callback paths with disposable data and no online store."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from unittest import TestCase
from unittest.mock import patch

from autoseller.control import Control, PANEL_TIMEOUT, supply
from autoseller.store import Stop


class Recovery(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = Control(Path(tmp.name))
        self.addCleanup(self.c.close)
        self.req = dict(keys=[supply.AV], send=False, resume=True, watch=True)

    def enable(self, **kwargs):
        with patch.object(self.c, "enqueue") as queue:
            self.c.api("supply_sync", dict(self.req, **kwargs))
            queue.assert_called_once()
        self.c.supply_due = time() + 840

    def gap(self):
        self.c.heartbeat -= PANEL_TIMEOUT + 1
        self.c.check_panel()
        self.assertTrue(self.c.abort.is_set())
        self.assertIsNone(self.c.supply_watch)
        self.assertIsNone(self.c.selection)

    def test_idle_restore_no_resend_no_burst(self):
        c = self.c
        with c.lock:
            self.enable()
            due = c.supply_due
            c.selection = {"stamp": time()}
            self.gap()
            report = c.api("run_report", {})
            self.assertTrue(report["last_panel_gap"]["discarded_preview"])
            self.assertFalse(report["last_panel_gap"]["active"])
            self.assertEqual(report["last_panel_gap"]["reason"],"heartbeat_timeout")
            self.assertEqual(report["awaiting_verification"],0)
            with patch.object(c, "enqueue") as queue:
                status = c.api("status", {})
                self.assertTrue(status["supply_active"])
                self.assertFalse(status["supply_send"])
                self.assertFalse(status["gap_notice"])
                self.assertEqual(c.supply_due, due)
                self.assertEqual(c.supply_watch, dict(keys=[supply.AV],send=False,resume=True))
                self.assertIsNone(c.selection)
                self.assertTrue(c.abort.is_set())
                self.assertEqual(status['panel_epoch'], 1)
                self.assertRaises(Stop,c.api,"supply_once",{"panel_epoch":0})
                self.assertRaises(Stop,c.api,"supply_sync",dict(self.req,panel_epoch=0))
                c.api("status", {})
                queue.assert_not_called()

    def test_stop_or_pause_cancels_suspended_read(self):
        c = self.c
        with c.lock:
            for command in ("stop","pause"):
                self.enable()
                self.gap()
                c.api(command,{})
                self.assertIsNone(c.store.get("supplier_resume"))
                self.assertFalse(c.api("state",{})["supply_active"])

    def test_no_resume_without_permission_or_during_send(self):
        c = self.c
        with c.lock:
            self.enable(resume=False)
            self.gap()
            self.assertFalse(c.api("status",{})["supply_active"])
            self.enable()
            c.supply_watch.update(send=True, policy={"owner":"sample"})
            self.gap()
            self.assertFalse(c.api("status",{})["supply_active"])
            self.enable()
            c.busy = "supply_once"
            self.gap()
            c.busy = ""
            self.assertFalse(c.api("status",{})["supply_active"])
            self.assertTrue(c.gap_notice)
            self.enable()
            self.assertFalse(c.gap_notice)

    def test_pending_and_changed_settings_fail_closed(self):
        c = self.c
        with c.lock:
            self.enable()
            self.gap()
            with c.store.db:
                c.store.put("supplier_resume", dict(keys=["brand4men"],send=False,resume=True))
            self.assertFalse(c.api("status",{})["supply_active"])
            self.enable()
            c.store.reserve("ext-avtorik_shop-12345","create","sample",1)
            self.gap()
            self.assertFalse(c.api("status",{})["supply_active"])

    def test_late_rejoin_delays_next_poll(self):
        c = self.c
        with c.lock:
            self.enable()
            c.supply_due = time()-100
            self.gap()
            self.assertTrue(c.api("status",{})["supply_active"])
            self.assertGreater(c.supply_due, time()+3)
