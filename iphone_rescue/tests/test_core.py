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
        plats = {d["platform"] for d in scan["devices"]}
        self.assertEqual(plats, {"ios", "android"})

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
        ios_devs = [d for d in scan["devices"] if d["platform"] == "ios"]
        self.assertEqual(ios_devs[0]["mode"], "recovery")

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


# ==========================================================================
# 안드로이드
# ==========================================================================
from rescue import android_guides                            # noqa: E402
from rescue.android_backend import (                         # noqa: E402
    BackendError as AndroidBackendError,
    DemoAndroidBackend,
    model_from_props,
    parse_adb_devices,
    parse_fastboot_devices,
    parse_getprop,
)

ADB_SAMPLE = """List of devices attached
emulator-5554\tdevice
RF8M1234AB\tunauthorized
00xx11\toffline
SIDELoadX\t sideload

"""
GETPROP_SAMPLE = """[ro.product.brand]: [samsung]
[ro.product.model]: [SM-S916N]
[ro.build.version.release]: [14]
[ro.build.version.sdk]: [34]
[ro.build.display.id]: [UP1A.231005.007.S916NKSU3CWK7]
[init.svc.adbd]: [running]
"""


class TestAndroidGuides(unittest.TestCase):
    def test_brand_from_model(self):
        self.assertEqual(android_guides.brand_key_from_model("SM-S916N", "samsung"), "samsung_new")
        self.assertEqual(android_guides.brand_key_from_model("Pixel 8", "google"), "google")
        self.assertEqual(android_guides.brand_key_from_model("LM-V500N", "lge"), "lg")
        self.assertEqual(android_guides.brand_key_from_model("Redmi Note 12", "Xiaomi"), "xiaomi")
        self.assertEqual(android_guides.brand_key_from_model("moto g84", "motorola"), "other")

    def test_recovery_guide_has_wipe_steps(self):
        g = android_guides.recovery_guide_for("samsung_new")
        self.assertTrue(g["wipe_steps"])
        self.assertEqual(len(g["others"]), 1)  # 삼성 구형 가이드 함께 제공
        self.assertIn("Wipe data", " ".join(g["wipe_steps"]))

    def test_frp_paths_have_links(self):
        text = json.dumps(android_guides.FRP_PATHS, ensure_ascii=False)
        for needle in ("accounts.google.com/signin/recovery", "samsung.com", "이전 소유자"):
            self.assertIn(needle, text)
        self.assertIn("우회", android_guides.FRP_BANNER)


class TestAndroidParsing(unittest.TestCase):
    def test_parse_adb_devices(self):
        devs = parse_adb_devices(ADB_SAMPLE)
        states = {d["serial"]: d["state"] for d in devs}
        self.assertEqual(states["emulator-5554"], "device")
        self.assertEqual(states["RF8M1234AB"], "unauthorized")
        self.assertEqual(states["SIDELoadX"], "sideload")

    def test_parse_getprop(self):
        props = parse_getprop(GETPROP_SAMPLE)
        self.assertEqual(props["ro.product.model"], "SM-S916N")
        m = model_from_props(props)
        self.assertEqual(m["android"], "14")
        self.assertEqual(m["guide_key"], "samsung_new")

    def test_parse_fastboot_devices(self):
        out = parse_fastboot_devices("RF8M1234AB\tfastboot\n")
        self.assertEqual(out[0]["serial"], "RF8M1234AB")
        self.assertEqual(parse_fastboot_devices(""), [])


class TestDemoAndroid(unittest.TestCase):
    def setUp(self):
        self.be = DemoAndroidBackend(JobManager())

    def test_initial_unauthorized(self):
        dev = self.be.scan()["devices"][0]
        self.assertEqual(dev["platform"], "android")
        self.assertEqual(dev["mode"], "unauthorized")

    def test_reboot_blocked_when_unauthorized(self):
        with self.assertRaises(AndroidBackendError):
            self.be.reboot("RF8M12345DEMO", "recovery")

    def test_full_demo_cycle(self):
        st = self.be.demo_set(adb_authorized=True, mode="adb")
        self.assertTrue(st["adb_authorized"])
        dev = self.be.scan()["devices"][0]
        self.assertEqual(dev["mode"], "adb")
        self.assertEqual(dev["model"], "SM-S916N")
        self.assertEqual(dev["android"], "14")

        self.be.reboot(dev["serial"], "bootloader")
        dev = self.be.scan()["devices"][0]
        self.assertEqual(dev["mode"], "fastboot")
        self.assertTrue(dev["can_wipe"])

        job_id = self.be.wipe_fastboot(dev["serial"])
        job = self.be.jobs.get(job_id)
        deadline = time.time() + 20
        while time.time() < deadline and job.status == "running":
            time.sleep(0.2)
        self.assertEqual(job.status, "done")
        self.assertTrue(any("userdata" in line for line in job.logs))

        dev = self.be.scan()["devices"][0]
        self.assertEqual(dev["mode"], "adb")
        self.assertTrue(dev["frp_simulated_on"])  # FRP는 초기화로 사라지지 않음 표시

    def test_wipe_requires_fastboot(self):
        self.be.demo_set(mode="adb", adb_authorized=True)
        with self.assertRaises(AndroidBackendError):
            self.be.wipe_fastboot("RF8M12345DEMO")


class TestServerAndroid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = create_server("127.0.0.1", 0, mode="demo")
        cls.port = cls.httpd.server_address[1]
        import threading
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def _android(self):
        _, scan = _get(self.port, "/api/scan")
        return [d for d in scan["devices"] if d["platform"] == "android"][0]

    def test_android_guides_endpoints(self):
        _, frp = _get(self.port, "/api/guides/frp")
        self.assertEqual(len(frp["paths"]), 4)
        _, rec = _get(self.port, "/api/guides/android/recovery?brand=google")
        self.assertIn("Pixel", rec["title"])
        self.assertTrue(rec["wipe_steps"])
        _, brands = _get(self.port, "/api/guides/android/brands")
        self.assertTrue(any(b["key"] == "samsung_new" for b in brands["brands"]))

    def test_android_tools_demo(self):
        _, t = _get(self.port, "/api/android/tools")
        self.assertTrue(t["adb"])
        self.assertTrue(t["fastboot"])

    def test_wipe_requires_confirm(self):
        code, res = _post(self.port, "/api/android/wipe", {"serial": "x"})
        self.assertEqual(code, 400)
        self.assertIn("확인", res["error"])

    def test_demo_android_cycle_over_http(self):
        # 승인 → fastboot 재부팅 → 초기화까지 HTTP로 전체 흐름
        _post(self.port, "/api/demo/set", {"platform": "android", "adb_authorized": True, "mode": "adb"})
        dev = self._android()
        self.assertEqual(dev["mode"], "adb")

        _, r = _post(self.port, "/api/android/reboot", {"serial": dev["serial"], "target": "bootloader"})
        self.assertTrue(r["ok"])
        dev = self._android()
        self.assertEqual(dev["mode"], "fastboot")

        _, r = _post(self.port, "/api/android/wipe", {"serial": dev["serial"], "confirm_erase": True})
        job_id = r["job_id"]
        deadline = time.time() + 20
        status = "running"
        while time.time() < deadline:
            _, job = _get(self.port, f"/api/job/{job_id}")
            status = job["status"]
            if status != "running":
                break
            time.sleep(0.3)
        self.assertEqual(status, "done")
        dev = self._android()
        self.assertTrue(dev.get("frp_simulated_on"))

        _post(self.port, "/api/demo/reset", {"platform": "android"})
        self.assertEqual(self._android()["mode"], "unauthorized")


if __name__ == "__main__":
    unittest.main()
