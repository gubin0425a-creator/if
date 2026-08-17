"""안드로이드 기기 제어 백엔드.

- 일반 모드:   adb devices  (USB 디버깅 허용된 기기 → getprop으로 상세 정보)
- 빠른부팅:    fastboot devices  → 'fastboot -w' 공장 초기화 실행 가능
- 삼성 다운로드(Odin)/구글 fastboot:  pyusb 원시 탐지 (도구 미설치여도 표시)
- 잠긴 기기(디버깅 허용 불가): 버튼 조합 복구 모드 가이드(android_guides) 제공

adb/fastboot(platform-tools)가 없으면 설치 안내를 내리고 탐지 기능으로만 동작한다.
"""
import re
import shutil
import subprocess
from importlib import metadata

from . import android_guides
from . import __version__
from .config import APP_NAME
from .jobs import JobManager


class BackendError(RuntimeError):
    pass


# ------------------------------------------------------------- 순수 파싱 함수
def parse_adb_devices(text: str) -> list:
    """`adb devices` 출력 파싱 → [{'serial':..., 'state':...}]

    state: device(허용됨) / unauthorized / offline / sideload / recovery
    """
    out = []
    for line in (text or "").splitlines()[1:]:
        line = line.strip()
        if not line or "\t" not in line:
            continue
        serial, state = line.split("\t", 1)
        out.append({"serial": serial.strip(), "state": state.strip()})
    return out


def parse_getprop(text: str) -> dict:
    """`adb shell getprop` 출력 파싱 → {key: value}"""
    props = {}
    for m in re.finditer(r"\[([\w.\-]+)\]:\s*\[(.*?)\]", text or ""):
        props[m.group(1)] = m.group(2)
    return props


def model_from_props(p: dict) -> dict:
    brand = p.get("ro.product.brand", "")
    model = p.get("ro.product.model", "")
    return {
        "brand": brand, "model": model,
        "android": p.get("ro.build.version.release"),
        "build": p.get("ro.build.display.id"),
        "sdk": p.get("ro.build.version.sdk"),
        "guide_key": android_guides.brand_key_from_model(model, brand),
    }


def parse_fastboot_devices(text: str) -> list:
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) == 2:
            out.append({"serial": parts[0].strip(), "state": parts[1].strip()})
        elif " " in line:
            serial, state = line.split(None, 1)
            out.append({"serial": serial, "state": state.strip()})
    return out


def _run(cmd: list, timeout=15) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + (r.stderr or "")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


class AndroidBackend:
    mode = "real"

    def __init__(self, jobs: JobManager):
        self.jobs = jobs

    # --------------------------------------------------------------- tools
    @staticmethod
    def tools() -> dict:
        info = {"adb": None, "fastboot": None, "hint": ""}
        adb = shutil.which("adb")
        fb = shutil.which("fastboot")
        if adb:
            ver = _run([adb, "--version"]).splitlines()
            info["adb"] = {"path": adb, "version": (ver[0] if ver else "")}
        if fb:
            ver = _run([fb, "--version"]).splitlines()
            info["fastboot"] = {"path": fb, "version": (ver[0] if ver else "")}
        if not adb:
            import platform
            osn = platform.system()
            hint = {
                "Windows": "https://developer.android.com/tools/releases/platform-tools 에서 다운로드 후 폰의 개발자 옵션 > USB 디버깅을 켜세요. (삼성 순정 USB 드라이버 필요할 수 있음)",
                "Darwin": "터미널: brew install android-platform-tools",
                "Linux": "터미널: sudo apt install android-tools-adb android-tools-fastboot",
            }.get(osn, "Android SDK platform-tools를 설치하세요.")
            info["hint"] = "adb/fastboot 미설치 — USB 모드 탐지만 가능. 설치: " + hint
        return info

    # ---------------------------------------------------------------- scan
    def scan(self) -> dict:
        devices, hints = [], []
        t = self.tools()
        if not t["adb"] and not t["fastboot"]:
            hints.append({"kind": "tools", "text": t["hint"]})

        # 1) fastboot 모드 (도구 있을 때)
        fast_serials = set()
        if t["fastboot"]:
            for d in parse_fastboot_devices(_run([t["fastboot"]["path"], "devices"])):
                fast_serials.add(d["serial"])
                devices.append({
                    "id": f"fb-{d['serial']}", "platform": "android", "mode": "fastboot",
                    "serial": d["serial"], "authorized": None, "name": "Android 기기",
                    "model": None, "brand": None, "android": None,
                    "can_wipe": True,
                })

        # 2) adb 모드
        if t["adb"]:
            out = _run([t["adb"]["path"], "devices"])
            for d in parse_adb_devices(out):
                st = d["state"]
                serial = d["serial"]
                if st == "device":
                    props = parse_getprop(_run([t["adb"]["path"], "-s", serial, "shell", "getprop"], timeout=20))
                    m = model_from_props(props)
                    devices.append({
                        "id": f"adb-{serial}", "platform": "android", "mode": "adb",
                        "serial": serial, "authorized": True,
                        "name": m["model"] or "Android 기기",
                        "model": m["model"], "brand": m["brand"],
                        "android": m["android"], "build": m["build"],
                        "guide_key": m["guide_key"],
                    })
                elif st == "unauthorized":
                    devices.append({
                        "id": f"adb-{serial}", "platform": "android", "mode": "unauthorized",
                        "serial": serial, "authorized": False, "name": "Android 기기 (승인 대기)",
                        "model": None, "brand": None, "android": None,
                    })
                elif st in ("sideload", "recovery"):
                    devices.append({
                        "id": f"adb-{serial}", "platform": "android", "mode": "recovery",
                        "serial": serial, "authorized": None, "name": "Android 기기 (복구 모드)",
                        "model": None, "brand": None, "android": None,
                    })
                # offline 등은 표시만
                elif st == "offline":
                    devices.append({
                        "id": f"adb-{serial}", "platform": "android", "mode": "offline",
                        "serial": serial, "authorized": None, "name": "Android 기기 (오프라인)",
                        "model": None, "brand": None, "android": None,
                    })

        # 3) 원시 USB — 도구 없이도 삼성 다운로드 모드·구글 fastboot 탐지
        for d in self._scan_usb_android():
            if d["serial"] in fast_serials:
                d["mode"] = "fastboot"
            devices.append(d)
        return {"devices": devices, "hints": hints}

    # 삼성 다운로드(Odin) 모드, 구글 fastboot USB 식별자
    _USB_IDS = {
        (0x18D1, 0xD00D): ("fastboot", "Google Fastboot 모드"),
        (0x04E8, 0x685D): ("download", "Samsung 다운로드(Odin) 모드"),
        (0x04E8, 0x6857): ("download", "Samsung 다운로드(Odin) 모드"),
        (0x04E8, 0x68C3): ("download", "Samsung 다운로드(Odin) 모드"),
        (0x18D1, 0x4EE7): ("adb", "Android (ADB 인터페이스)"),
    }

    def _scan_usb_android(self) -> list:
        out = []
        try:
            from usb.core import find as usb_find
        except Exception:
            return out
        for (vid, pid), (mode, label) in self._USB_IDS.items():
            try:
                found = usb_find(find_all=True, idVendor=vid, idProduct=pid)
            except Exception:
                found = None
            for d in found or []:
                serial = None
                try:
                    from usb.util import get_string
                    serial = get_string(d, d.iSerialNumber) if d.iSerialNumber else None
                except Exception:
                    pass
                out.append({
                    "id": f"usb-{vid:04x}-{pid:04x}-{serial or 'x'}",
                    "platform": "android", "mode": mode, "serial": serial,
                    "authorized": None, "name": label, "model": None,
                    "brand": None, "android": None,
                    "can_wipe": mode == "fastboot",
                })
        return out

    # -------------------------------------------------------------- actions
    def reboot(self, serial: str, target: str = "system") -> dict:
        t = self.tools()
        if not t["adb"]:
            raise BackendError(self.tools()["hint"] or "adb가 설치되어 있지 않습니다.")
        if target not in ("system", "recovery", "bootloader"):
            raise BackendError("target은 system|recovery|bootloader 중 하나여야 합니다.")
        adb = t["adb"]["path"]
        cmd = [adb, "-s", serial, "reboot"] + ([] if target == "system" else [target])
        out = _run(cmd, timeout=15)
        label = {"system": "일반 재시동", "recovery": "복구 모드 재부팅", "bootloader": "부트로더(Fastboot) 재부팅"}[target]
        return {"ok": True, "text": f"{label} 명령을 병냈습니다." + (f" (출력: {out.strip()})" if out.strip() else "")}

    def wipe_fastboot(self, serial: str | None = None) -> str:
        """fastboot -w (사용자 데이터·캐시 완전 삭제 = 공장 초기화).

        부트로더가 잠긴 일부 기기는 이 명령을 거절한다 — 그 경우 복구 모드 가이드를
        사용하라는 메시지를 로그에 남긴다.
        """
        t = self.tools()
        if not t["fastboot"]:
            raise BackendError(self.tools()["hint"] or "fastboot이 설치되어 있지 않습니다.")
        cmd = [t["fastboot"]["path"]]
        if serial:
            cmd += ["-s", serial]
        cmd += ["-w"]
        title = "안드로이드 공장 초기화 (fastboot -w)"
        job = self.jobs.start_command("restore", title, cmd,
                                      preamble="[주의] 부트로더 잠금 기기는 거절(FAILED)될 수 있습니다. "
                                               "그 경우 기종별 복구 모드 버튼 조합으로 초기화하세요.")
        return job.id

    # ---------------------------------------------------------------- guides
    @staticmethod
    def recovery_guide(brand_key: str) -> dict:
        return android_guides.recovery_guide_for(brand_key)

    @staticmethod
    def brands() -> list:
        return android_guides.all_brands()

    # ------------------------------------------------------------------ env
    def env_fragment(self) -> dict:
        return {"tools": self.tools()}


# =====================================================================
# 데모 백엔드 — 가상 Galaxy S23
# =====================================================================

class DemoAndroidBackend(AndroidBackend):
    mode = "demo"

    @staticmethod
    def tools() -> dict:  # 데모에선 도구가 설치된 것처럼 표시
        return {"adb": {"path": "(데모)", "version": "Android Debug Bridge version 34.0.0 (데모)"},
                "fastboot": {"path": "(데모)", "version": "fastboot version 34.0.0 (데모)"},
                "hint": ""}

    DEMO_STATE_SCRIPT = [
        (0.6, "erasing 'userdata'...\nOKAY [  3.215s]"),
        (0.4, "erasing 'cache'...\nOKAY [  0.104s]"),
        (0.4, "erasing 'metadata'...\nOKAY [  0.083s]"),
        (0.3, "wipe task complete\nFinished. Total time: 4.021s"),
    ]

    def __init__(self, jobs: JobManager):
        super().__init__(jobs)
        import threading
        self._lock = threading.Lock()
        self._s = {
            "connected": True,
            "adb_authorized": False,   # 처음엔 잠긴 폰 → 승인 불가 상태 시연
            "mode": "unauthorized",    # unauthorized | adb | fastboot | recovery
            "wiped": False,
            "frp_on": True,            # 초기화 후 구글 계정 잠금 걸리는 시연
        }

    def scan(self) -> dict:
        with self._lock:
            s = dict(self._s)
        if not s["connected"]:
            return {"devices": [], "hints": [{"kind": "demo", "text": "데모: 안드로이드 장치가 연결돼 있지 않습니다."}]}
        base = {"id": "demo-fb-RF8M12345" if s["mode"] == "fastboot" else "demo-adb-RF8M12345",
                "platform": "android", "serial": "RF8M12345DEMO"}
        if s["mode"] == "fastboot":
            dev = {**base, "mode": "fastboot", "name": "Android 기기 (Fastboot 모드)",
                   "model": None, "brand": None, "android": None, "authorized": None,
                   "can_wipe": True}
        elif s["mode"] == "recovery":
            dev = {**base, "id": "demo-adb-RF8M12345", "mode": "recovery",
                   "name": "Galaxy S23 (복구 모드)", "model": "SM-S916N",
                   "brand": "samsung", "android": None, "authorized": None}
        elif s["mode"] == "adb" and s["adb_authorized"]:
            dev = {**base, "mode": "adb", "authorized": True,
                   "name": "Galaxy S23", "model": "SM-S916N", "brand": "samsung",
                   "android": "14", "build": "UP1A.231005.007.S916NKSU3CWK7",
                   "guide_key": "samsung_new",
                   "frp_simulated_on": s["frp_on"] and s["wiped"]}
        else:
            dev = {**base, "mode": "unauthorized", "authorized": False,
                   "name": "Android 기기 (승인 대기/잠김)", "model": None,
                   "brand": None, "android": None}
        hints = [{"kind": "demo", "text": "데모: 가상 Galaxy S23 — 모든 동작은 시연입니다."}]
        return {"devices": [dev], "hints": hints}

    def reboot(self, serial: str, target: str = "system") -> dict:
        with self._lock:
            if self._s["mode"] == "unauthorized":
                raise BackendError("기기가 USB 디버깅을 승인하지 않았습니다(데모). 화면이 잠겨 있으면 버튼 조합 복구 모드를 사용하세요.")
            if target == "recovery":
                self._s["mode"] = "recovery"
            elif target == "bootloader":
                self._s["mode"] = "fastboot"
            else:
                self._s["mode"] = "adb"
        return {"ok": True, "text": f"(데모) {target} 재부팅 명령을 병냈습니다. 스캔을 새로고침해 보세요."}

    def wipe_fastboot(self, serial: str | None = None) -> str:
        from .jobs import Job
        import threading, time
        job = self.jobs._register(Job("restore", "안드로이드 공장 초기화 (fastboot -w, 데모)"))
        with self._lock:
            if self._s["mode"] != "fastboot":
                raise BackendError("기기가 Fastboot 모드가 아닙니다(데모).")

        def worker():
            for delay, text in self.DEMO_STATE_SCRIPT:
                time.sleep(delay)
                for line in text.splitlines():
                    self.jobs._handle_restore_line(job, line)
            job.pct = 100.0
            with self._lock:
                self._s.update(mode="adb", adb_authorized=True, wiped=True)
            self.jobs._finish(job, "done",
                              "(데모) 공장 초기화 완료 — 기기가 초기 설정 화면으로 부팅합니다. "
                              "구글 계정 잠금(FRP)은 초기화로 사라지지 않습니다.")
        threading.Thread(target=worker, daemon=True).start()
        return job.id

    # ----------------------------------------------------------- demo state
    def demo_controls(self):
        with self._lock:
            return dict(self._s)

    def demo_set(self, **kw):
        with self._lock:
            for k in ("connected", "adb_authorized", "frp_on", "wiped"):
                if k in kw:
                    self._s[k] = bool(kw[k])
            if kw.get("mode") in ("unauthorized", "adb", "fastboot", "recovery"):
                self._s["mode"] = kw["mode"]
            return dict(self._s)

    def demo_reset(self):
        with self._lock:
            self._s = {"connected": True, "adb_authorized": False, "mode": "unauthorized",
                       "wiped": False, "frp_on": True}
            return dict(self._s)
