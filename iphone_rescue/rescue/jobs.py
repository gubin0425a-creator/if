"""백그라운드 작업(펌웨어 다운로드, IPSW 복원) 관리.

- 각 작업은 스레드로 실행되고 상태/진행률/로그를 JobManager에 실시간 갱신한다.
- 복원은 pymobiledevice3 CLI를 서브프로세스로 실행해 크래시가 UI 서버를 죽이지 않게 한다.
"""
import re
import subprocess
import sys
import threading
import time
import uuid
import urllib.request
from collections import deque

MAX_LOG_LINES = 800
_PERCENT_RE = re.compile(r"(\d{1,3})(?:\.\d+)?\s*%")

# pymobiledevice3/idevicerestore 출력에서 단계 추정용 키워드 (한국어 표시명)
STAGE_KEYWORDS = [
    ("extracting", "IPSW 압축 해제"),
    ("sending apticket", "서명 티켓 전송"),
    ("personalizing", "퍼스널라이즈(서명 검증)"),
    ("sending ibec", "iBEC 전송"),
    ("sending iboot", "iBoot 전송"),
    ("ramdisk", "복구 램디스크 부팅"),
    ("asr", "시스템 이미지 쓰기(ASR)"),
    ("flashing", "펌웨어 플래싱"),
    ("fdr", "데이터 동기화(FDR)"),
    ("verifying", "검증"),
    ("restore complete", "복원 완료"),
    ("success", "성공"),
]


class Job:
    def __init__(self, kind: str, title: str):
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind                # download | restore
        self.title = title
        self.status = "running"         # running | done | error | cancelled
        self.pct = 0.0
        self.stage = "준비 중"
        self.message = ""
        self.detail = {}                # bytes/total/speed 등
        self.logs = deque(maxlen=MAX_LOG_LINES)
        self.created = time.time()
        self.finished = None
        self._cancel = threading.Event()
        self._proc: subprocess.Popen | None = None

    def log(self, line: str):
        line = line.rstrip()
        if line:
            self.logs.append(line)

    def to_dict(self, with_logs: bool = True):
        d = {
            "id": self.id, "kind": self.kind, "title": self.title,
            "status": self.status, "pct": round(self.pct, 1),
            "stage": self.stage, "message": self.message,
            "detail": self.detail, "created": self.created,
            "finished": self.finished,
            "n_logs": len(self.logs),
        }
        if with_logs:
            d["logs"] = list(self.logs)
        return d


class JobManager:
    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    # -- 공통 ---------------------------------------------------------------
    def list(self):
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)
            return [j.to_dict(with_logs=False) for j in jobs]

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _register(self, job: Job) -> Job:
        with self._lock:
            self._jobs[job.id] = job
        return job

    def cancel(self, job_id: str) -> bool:
        job = self.get(job_id)
        if not job or job.status != "running":
            return False
        job._cancel.set()
        if job._proc and job._proc.poll() is None:
            try:
                job._proc.terminate()
            except Exception:
                pass
        job.message = "취소 요청됨…"
        return True

    @staticmethod
    def _finish(job: Job, status: str, message: str = ""):
        job.status = status
        job.finished = time.time()
        if message:
            job.message = message

    # -- 펌웨어 다운로드 -----------------------------------------------------
    def start_download(self, url: str, dest_path: str, filename: str) -> Job:
        job = self._register(Job("download", f"펌웨어 다운로드: {filename}"))

        def worker():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "iRescue/0.1"})
                job.log(f"[다운로드] {url}")
                with urllib.request.urlopen(req, timeout=60) as resp:
                    total = int(resp.headers.get("Content-Length") or 0)
                    job.detail["total"] = total
                    tmp = dest_path + ".part"
                    done = 0
                    t0 = time.time()
                    with open(tmp, "wb") as f:
                        while True:
                            if job._cancel.is_set():
                                f.close()
                                self._safe_remove(tmp)
                                self._finish(job, "cancelled", "사용자가 다운로드를 취소했습니다.")
                                return
                            chunk = resp.read(1024 * 512)
                            if not chunk:
                                break
                            f.write(chunk)
                            done += len(chunk)
                            if total:
                                job.pct = done / total * 100
                            elapsed = max(time.time() - t0, 0.001)
                            job.detail.update(bytes=done, total=total, speed=done / elapsed)
                    import os
                    os.replace(tmp, dest_path)
                job.pct = 100.0
                job.detail["path"] = dest_path
                self._finish(job, "done", f"다운로드 완료: {dest_path}")
                job.log(f"[완료] {dest_path}")
            except Exception as e:
                self._safe_remove(dest_path + ".part")
                self._finish(job, "error", f"다운로드 실패: {e}")
                job.log(f"[오류] {e}")

        threading.Thread(target=worker, daemon=True).start()
        return job

    @staticmethod
    def _safe_remove(path: str):
        try:
            import os
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass

    # -- IPSW 복원(초기화) ---------------------------------------------------
    def start_restore(self, ipsw_path: str, ecid: str | None = None) -> Job:
        cmd = [sys.executable, "-m", "pymobiledevice3", "restore",
               "update", "--erase", "-i", ipsw_path]
        if ecid:
            cmd += ["--ecid", str(ecid)]
        return self.start_command(
            "restore", "iPhone 초기화 복원", cmd,
            preamble="[안내] 장치가 복구 모드가 아니면 복구 모드로 들어올 때까지 대기합니다.")

    # -- 일반 명령 실행 (fastboot 등) -------------------------------------------
    def start_command(self, kind: str, title: str, cmd: list, preamble: str = "") -> Job:
        job = self._register(Job(kind, title))

        def worker():
            job.log("$ " + " ".join(cmd))
            if preamble:
                job.log(preamble)
            try:
                job._proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1, env=self._subprocess_env(),
                )
            except FileNotFoundError as e:
                self._finish(job, "error", f"실행 실패: {e}")
                return
            try:
                assert job._proc.stdout is not None
                for line in job._proc.stdout:
                    if job._cancel.is_set():
                        if job._proc.poll() is None:
                            job._proc.kill()
                        self._finish(job, "cancelled", "사용자가 복원을 취소했습니다.")
                        return
                    self._handle_restore_line(job, line)
                rc = job._proc.wait()
                if rc == 0:
                    job.pct = 100.0
                    job.stage = "완료"
                    self._finish(job, "done", f"'{job.title}' 완료 — 기기가 재시동하면 초기 설정 화면이 나타납니다.")
                else:
                    self._finish(job, "error", f"프로세스가 코드 {rc}로 종료했습니다. 로그를 확인하세요.")
            except Exception as e:
                self._finish(job, "error", f"실행 중 오류: {e}")
                job.log(f"[오류] {e}")

        threading.Thread(target=worker, daemon=True).start()
        return job

    @staticmethod
    def _subprocess_env():
        import os
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        return env

    @staticmethod
    def _handle_restore_line(job: Job, line: str):
        job.log(line)
        low = line.lower()
        m = _PERCENT_RE.search(line)
        if m:
            try:
                job.pct = max(job.pct, min(float(m.group(1)), 99.0))
            except ValueError:
                pass
        for kw, label in STAGE_KEYWORDS:
            if kw in low:
                job.stage = label
                break
