"""iRescue 핵심 로직 단위 테스트 (stdlib unittest — 별도 의존성 없이 실행).

실행:
    python -m unittest discover -s tests -v     (iphone_rescue/ 디렉터리에서)
"""
import json
import sys
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rescue import guides                                  # noqa: E402
from rescue.demo_backend import DemoBackend                # noqa: E402
from rescue.ipsw_api import signed_firmwares, latest_signed, ipsw_filename  # noqa: E402
from rescue.jobs import JobManager                         # noqa: E402
from rescue.server import create_server                    # noqa: E402


class TestGuides(unittest.TestCase):
    def test_classify_models(self):
        self.assertEqual(guides.classify_iphone("iPhone14,5"), "side")   # iPhone 13
        self.assertEqual(guides.classify_iphone("iPhone10,3"), "side")   # iPhone X
        self.assertEqual(guides.classify_iphone("iPhone10,1"), "side")   # iPhone 8
        self.assertEqual(guides.classify_iphone("iPhone12,8"), "side")   # SE2
        self.assertEqual(guides.classify_iphone("iPhone9,1"), "ip7")     # iPhone 7
        self.assertEqual(guides.classify_iphone("iPhone8,1"), "home")    # iPhone 6s
        self.assertEqual(guides.classify_iphone("iPad8,1"), "side")      # 기본값
        self.assertEqual(guides.classify_iphone(""), "side")

    def test_recovery_guide_shape(self):
        g = guides.recovery_guide("iPhone9,3")
        self.assertEqual(g["kind"], "ip7")
        self.assertIn("볼륨 다운", " ".join(g["guide"]["steps"]))
        self.assertEqual(len(g["others"]), 2)

    def test_fmip_paths_have_official_links(self):
        texts = json.dumps(guides.FMIP_PATHS, ensure_ascii=False)
        for needle in ("iforgot", "icloud.com/find", "al-support", "support.apple.com"):
            self.assertIn(needle, texts)
        self.assertIn("우회", guides.FMIP_BANNER)  # 무암호 우회 미제공 명시


SAMPLE_IPSW_ME = {
    "name": "iPhone 13", "identifier": "iPhone14,5",
    "firmwares": [
        {"version": "17.5.1", "buildid": "21F90", "signed": True,
         "url": "https://x/apple_17.5.1.ipsw", "filesize": 7000345108},
        {"version": "18.0", "buildid": "22A3351", "signed": False,
         "url": "https://x/apple_18.ipsw", "filesize": 8000000000},
        {"version": "17.5", "buildid": "21F79", "signed": True,
         "url": "https://x/apple_17.5.ipsw", "filesize": 7000000000},
        {"version": "17.4", "buildid": "21E219", "signed": 0, "url": "https://x/a.ipsw"},
    ],
}


class TestIpswParse(unittest.TestCase):
    def test_signed_filter(self):
        fw = signed_firmwares(SAMPLE_IPSW_ME)
        self.assertEqual([f["version"] for f in fw], ["17.5.1", "17.5"])
        self.assertTrue(all(f["url"] for f in fw))

    def test_latest(self):
        self.assertEqual(latest_signed(SAMPLE_IPSW_ME)["version"], "17.5.1")

    def test_filename_fallback(self):
        entry = {"version": "17.5.1", "buildid": "21F90", "url": "https://x/y.ipsw"}
        self.assertEqual(ipsw_filename(entry, "iPhone14,5"), "y.ipsw")
        entry2 = {"version": "17.5.1", "buildid": "21F90", "url": ""}
        self.assertTrue(ipsw_filename(entry2, "iPhone14,5").endswith(".ipsw"))


class TestJobs(unittest.TestCase):
    def test_register_and_cancel(self):
        jm = JobManager()
        import threading

        def long_job():  # 수동 워커
            job = jm._register(jm.__dict__ and __import__("rescue.jobs", fromlist=["Job"]).Job("download", "t"))
            while not job._cancel.is_set():
                time.sleep(0.02)
            jm._finish(job, "cancelled", "c")
            return job.id

        t = threading.Thread(target=lambda: long_job(), daemon=True)
        t.start()
        time.sleep(0.1)
        job = jm.list()[0]
        self.assertEqual(job["status"], "running")
        self.assertTrue(jm.cancel(job["id"]))
        deadline = time.time() + 2
        while time.time() < deadline and jm.get(job["id"]).status == "running":
            time.sleep(0.05)
        self.assertEqual(jm.get(job["id"]).status, "cancelled")


class TestDemoBackend(unittest.TestCase):
    def setUp(self):
        self.be = DemoBackend(JobManager())

    def test_scan_normal(self):
        devs = self.be.scan()["devices"]
        self.assertEqual(len(devs), 1)
        self.assertEqual(devs[0]["product_type"], "iPhone14,5")

    def test_recovery_cycle(self):
        self.be.enter_recovery("")
        dev = self.be.scan()["devices"][0]
        self.assertEqual(dev["mode"], "recovery")
        self.assertTrue(dev["ecid"])
        self.be.exit_recovery()
        self.assertEqual(self.be.scan()["devices"][0]["mode"], "normal")

    def test_fmip_state_after_wipe(self):
        """데모: FMiP 켜진 상태로 초기화하면 활성화 잠금(FactoryActivated)이 된다."""
        job_id = self.be.start_restore("/demo/x.ipsw", ecid=None)
        deadline = time.time() + 60
        while time.time() < deadline:
            job = self.be.jobs.get(job_id)
            if job.status != "running":
                break
            time.sleep(0.5)
        self.assertEqual(job.status, "done")
        dev = self.be.scan()["devices"][0]
        self.assertEqual(dev["activation"], "FactoryActivated")

    def test_demo_reset(self):
        self.be.demo_set(fmip_on=False)
        self.assertFalse(self.be.demo_controls()["fmip_on"])
        self.be.demo_reset()
        self.assertTrue(self.be.demo_controls()["connected"])


def _get(port, path):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def _post(port, path, body=None):
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = create_server("127.0.0.1", 0, mode="demo")
        cls.port = cls.httpd.server_address[1]
        import threading
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def test_index(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as r:
            html = r.read().decode()
        self.assertIn("iRescue", html)

    def test_env_and_scan(self):
        _, env = _get(self.port, "/api/env")
        self.assertEqual(env["mode"], "demo")
        _, scan = _get(self.port, "/api/scan")
        self.assertEqual(len(scan["devices"]), 1)

    def test_guides(self):
        _, fmip = _get(self.port, "/api/guides/fmip")
        self.assertEqual(len(fmip["paths"]), 4)
        _, rec = _get(self.port, "/api/guides/recovery?product_type=iPhone9,1")
        self.assertEqual(rec["kind"], "ip7")

    def test_restore_requires_confirm(self):
        code, res = _post(self.port, "/api/restore/start", {"ipsw_path": "/x.ipsw"})
        self.assertEqual(code, 400)
        self.assertIn("확인", res["error"])

    def test_recovery_and_restore_flow(self):
        _post(self.port, "/api/recovery/enter", {})
        _, scan = _get(self.port, "/api/scan")
        self.assertEqual(scan["devices"][0]["mode"], "recovery")

        _, r = _post(self.port, "/api/restore/start",
                     {"ipsw_path": "/demo/demo.ipsw", "confirm_erase": True})
        job_id = r["job_id"]
        deadline = time.time() + 45
        status = "running"
        while time.time() < deadline:
            _, job = _get(self.port, f"/api/job/{job_id}")
            status = job["status"]
            if status != "running":
                break
            time.sleep(1)
        self.assertEqual(status, "done")

    def test_unknown_route_404(self):
        code, _ = _get(self.port, "/api/nope")
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
