"""데모 모드 백엔드 — iPhone 없이도 프로그램 전체 흐름을 시연.

'데모 iPhone 13'을 가상으로 연결하고, 복구 모드 진입/펌웨어 다운로드/초기화 복원을
시뮬레이션한다. 샌드박스(기기·네트워크 제한)와 UI 테스트용.
실제 기기 작업은 반드시 '실제 기기 모드'에서 수행된다.
"""
import threading
import time

from . import __version__
from .config import APP_NAME, IPSW_DIR
from .jobs import Job, JobManager
from .real_backend import RealBackend

DEMO_UDID = "00008101-001A2B3C0D4E001F"
DEMO_ECID = "0x1234abcd5678"

DEMO_FIRMWARES = [
    {"version": "17.5.1", "buildid": "21F90", "signed": True,
     "url": "https://updates.cdn-apple.com/demo/iPhone14,5_17.5.1_21F90_Restore.ipsw",
     "filesize": 7_894_000_000, "sha1": "demo"},
    {"version": "17.5", "buildid": "21F79", "signed": True,
     "url": "https://updates.cdn-apple.com/demo/iPhone14,5_17.5_21F79_Restore.ipsw",
     "filesize": 7_881_000_000, "sha1": "demo"},
]

RESTORE_SCRIPT = [
    (1,  "[INFO] 복구 모드 장치 감지: ECID=0x1234abcd5678 (CPID:8110)"),
    (2,  "[INFO] IPSW 검증 중: iPhone14,5_17.5.1_21F90_Restore.ipsw"),
    (3,  "[INFO] BuildManifest 확인: iPhone14,5 / iOS 17.5.1 (21F90)"),
    (4,  "[INFO] TSS 서명 요청 — gs.apple.com ............ OK"),
    (5,  "[INFO] iBSS 전송 → 기기 응답 확인"),
    (7,  "[INFO] iBEC 전송 → 복구 램디스크 부팅"),
    (9,  "[INFO] 개인화(Personalize) 구성 요소 서명 완료"),
    (11, "[ASR] 시스템 이미지 쓰기 시작 — 0%"),
    (13, "[ASR] 시스템 이미지 쓰기 — 22%"),
    (15, "[ASR] 시스템 이미지 쓰기 — 47%"),
    (17, "[ASR] 시스템 이미지 쓰기 — 71%"),
    (19, "[ASR] 시스템 이미지 쓰기 — 96%"),
    (21, "[INFO] NOR/Firmware 플래싱 — 100%"),
    (23, "[INFO] FDR 마무리 중..."),
    (24, "[INFO] 복원 검증 완료, 기기 재부팅"),
    (25, "[SUCCESS] Restore complete — iPhone이 공장 초기화되었습니다."),
]


class DemoBackend(RealBackend):
    mode = "demo"
    mode_label = "데모 모드 (가상 iPhone)"

    def __init__(self, jobs: JobManager):
        super().__init__(jobs)
        self._lock = threading.Lock()
        self._state = {
            "connected": True,
            "device_mode": "normal",      # normal | recovery
            "paired": True,
            "fmip_on": True,              # 나의 찾기 켜짐(복원 후 활성화 잠금 표시용)
            "wiped": False,
        }

    # ------------------------------------------------------------------ env
    def env(self) -> dict:
        env = super().env()
        env.update({
            "mode": self.mode, "mode_label": self.mode_label,
            "version": __version__, "app": APP_NAME,
            "install_hint": "데모 모드: 실제 기기 없이 기능을 체험합니다. 실제 사용 시에는 iPhone을 케이블로 연결하세요.",
        })
        return env

    # ----------------------------------------------------------------- scan
    def scan(self) -> dict:
        with self._lock:
            s = dict(self._state)
        if not s["connected"]:
            return {"devices": [], "hints": [{"kind": "demo", "text": "데모: 장치가 분리된 상태입니다. 아래 '데모 다시 연결'을 눌러보세요."}]}
        if s["device_mode"] == "recovery":
            dev = {
                "id": "demo-recovery", "mode": "recovery", "paired": None,
                "name": None, "product_type": "iPhone14,5", "display_name": "iPhone 13",
                "ios": None, "udid": None, "serial": "DNPDEMO1234",
                "ecid": DEMO_ECID, "activation": None,
                "raw": "CPID:8110 BDID:0C ECID:001234ABCD5678 SRNM:DNPDEMO1234",
            }
        else:
            activation = "Activated" if not (s["wiped"] and s["fmip_on"]) else "FactoryActivated"
            dev = {
                "id": f"mux-{DEMO_UDID}", "udid": DEMO_UDID, "mode": "normal",
                "paired": s["paired"], "name": "데모 iPhone",
                "product_type": "iPhone14,5", "display_name": "iPhone 13",
                "ios": "17.5.1" if not s["wiped"] else "17.5.1", "build": "21F90",
                "serial": "DNPDEMO1234", "ecid": DEMO_ECID,
                "activation": activation,
                "fmip_simulated_on": s["fmip_on"],
            }
        return {"devices": [dev], "hints": [{"kind": "demo", "text": "데모 모드 — 모든 동작은 가상으로 시연됩니다."}]}

    # -------------------------------------------------------------- actions
    def enter_recovery(self, udid: str = "") -> dict:
        with self._lock:
            self._state["device_mode"] = "recovery"
        return {"ok": True, "text": "(데모) 복구 모드로 전환했습니다. 스캔을 새로고침해 보세요."}

    def exit_recovery(self) -> dict:
        with self._lock:
            self._state["device_mode"] = "normal"
        return {"ok": True, "text": "(데모) 일반 모드로 재부팅했습니다."}

    def reboot_device(self, udid: str = "") -> dict:
        return {"ok": True, "text": "(데모) 재시동 명령을 병냈습니다."}

    # ----------------------------------------------------------------- ipsw
    def firmwares(self, identifier: str) -> dict:
        return {
            "identifier": identifier or "iPhone14,5",
            "name": "iPhone 13",
            "firmwares": [dict(f) for f in DEMO_FIRMWARES],
        }

    def start_download(self, url: str, filename: str) -> str:
        job = self.jobs._register(Job("download", f"펌웨어 다운로드(데모): {filename}"))

        def worker():
            total = 7_894_000_000
            step = total // 25
            job.log(f"[데모] {url}")
            done = 0
            while done < total:
                if job._cancel.is_set():
                    self.jobs._finish(job, "cancelled", "취소됨")
                    return
                time.sleep(0.35)
                done += step
                job.detail.update(bytes=min(done, total), total=total, speed=1_150_000_000)
                job.pct = min(done / total * 100, 100)
            dest = IPSW_DIR / ("DEMO_" + filename)
            try:
                dest.write_bytes(b"")  # 실제 파일 대신 플레이스홀더
            except OSError:
                pass
            job.detail["path"] = str(dest)
            job.log(f"[데모 완료] {dest}")
            self.jobs._finish(job, "done", "(데모) 다운로드 완료")
            job.pct = 100.0

        threading.Thread(target=worker, daemon=True).start()
        return job.id

    def start_restore(self, ipsw_path: str, ecid: str | None = None) -> str:
        job = self.jobs._register(Job("restore", "iPhone 초기화 복원(데모)"))

        def worker():
            n = len(RESTORE_SCRIPT)
            for i, (sec, line) in enumerate(RESTORE_SCRIPT):
                if job._cancel.is_set():
                    self.jobs._finish(job, "cancelled", "취소됨")
                    return
                time.sleep(0.8)
                self.jobs._handle_restore_line(job, line)
                job.pct = max(job.pct, (i + 1) / n * 96)
            with self._lock:
                self._state.update(device_mode="normal", wiped=True, paired=True)
            job.pct = 100.0
            job.stage = "복원 완료"
            extra = ""
            if self._state["fmip_on"]:
                extra = (" 데모에서는 '나의 찾기'가 켜져 있어, 재활성화 시 원래 Apple ID가 필요한 "
                         "'활성화 잠금' 상태가 됩니다(초기화로 잠금이 해제되지 않음).")
            self.jobs._finish(
                job, "done",
                "(데모) 초기화 완료 — iPhone이 재시동하며 '안녕하세요' 화면이 나타납니다." + extra)

        threading.Thread(target=worker, daemon=True).start()
        return job.id

    def local_ipsws(self) -> list:
        out = super().local_ipsws()
        return out

    # ------------------------------------------------------------- demo ctl
    def demo_controls(self) -> dict:
        with self._lock:
            return dict(self._state)

    def demo_set(self, **kw) -> dict:
        with self._lock:
            for k in ("connected", "fmip_on", "paired"):
                if k in kw:
                    self._state[k] = bool(kw[k])
            if "device_mode" in kw and kw["device_mode"] in ("normal", "recovery"):
                self._state["device_mode"] = kw["device_mode"]
            return dict(self._state)

    def demo_reset(self) -> dict:
        with self._lock:
            self._state = {
                "connected": True, "device_mode": "normal", "paired": True,
                "fmip_on": True, "wiped": False,
            }
            return dict(self._state)
