"""iRescue 내장 HTTP 서버 (stdlib만 사용).

브라우저가 곧 UI다. 로컬에서 실행해 내 폰(iPhone/Android)에 직접 연결하고,
브라우저 화면의 링크/버튼은 모두 이 로컬 서버로 향한다.
"""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from . import guides
from .android_backend import AndroidBackend, BackendError as AndroidBackendError, DemoAndroidBackend
from .android_guides import ERASE_WARNINGS_ANDROID, FRP_BANNER, FRP_PATHS
from .config import APP_TITLE, DEFAULT_HOST, DEFAULT_PORT, IPSW_DIR
from .demo_backend import DemoBackend
from .jobs import JobManager
from .real_backend import BackendError, RealBackend

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class App:
    """iOS/안드로이드 백엔드(실제/데모)와 작업 관리자를 묶는 런타임 상태."""

    def __init__(self, start_mode: str = "real"):
        self.jobs = JobManager()
        self.set_mode(start_mode)

    def set_mode(self, mode: str):
        if mode == "demo":
            self.ios = DemoBackend(self.jobs)
            self.android = DemoAndroidBackend(self.jobs)
        else:
            self.ios = RealBackend(self.jobs)
            self.android = AndroidBackend(self.jobs)
        self.mode = mode

    def env(self) -> dict:
        e = self.ios.env()
        e["mode"] = self.mode
        e["mode_label"] = "데모 모드 (가상 iPhone 13 + Galaxy S23)" if self.mode == "demo" else "실제 기기 모드"
        e["android"] = self.android.env_fragment() if hasattr(self.android, "env_fragment") else {}
        return e


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "iRescue/0.2"

        # ------------------------------------------------------------- util
        def _json(self, obj, code: int = 200):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _error(self, msg: str, code: int = 400):
            self._json({"error": msg}, code)

        def _body(self) -> dict:
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return {}
            if not n:
                return {}
            try:
                return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            except Exception:
                return {}

        def log_message(self, *args):  # 조용한 서버
            pass

        # ------------------------------------------------------------ routes
        def do_GET(self):
            p = urlparse(self.path)
            path, qs = p.path, parse_qs(p.query)
            try:
                if path == "/" or path == "/index.html":
                    return self._static("index.html")
                if path.startswith("/static/"):
                    return self._static(path[len("/static/"):])
                if path == "/logo.png":
                    return self._static("logo.png")
                if path == "/api/env":
                    return self._json(app.env())
                if path == "/api/scan":
                    ios = app.ios.scan()
                    andro = app.android.scan() if hasattr(app.android, "scan") else {"devices": [], "hints": []}
                    devices = [{**d, "platform": "ios"} for d in ios["devices"]] \
                        + [{**d, "platform": "android"} for d in andro["devices"]]
                    return self._json({"devices": devices, "hints": ios["hints"] + andro["hints"]})
                if path == "/api/firmwares":
                    identifier = (qs.get("identifier") or [""])[0]
                    if not identifier:
                        return self._error("identifier 파라미터가 필요합니다.")
                    try:
                        return self._json(app.ios.firmwares(identifier))
                    except Exception as e:
                        return self._error(str(e), 502)
                if path == "/api/local-ipsws":
                    return self._json({"ipsws": app.ios.local_ipsws(), "dir": str(IPSW_DIR)})
                if path == "/api/jobs":
                    return self._json({"jobs": app.jobs.list()})
                if path.startswith("/api/job/"):
                    job = app.jobs.get(path.rsplit("/", 1)[-1])
                    return self._json(job.to_dict()) if job else self._error("job 없음", 404)
                if path == "/api/guides/recovery":
                    pt = (qs.get("product_type") or [""])[0]
                    return self._json(guides.recovery_guide(pt))
                if path == "/api/guides/fmip":
                    return self._json({"banner": guides.FMIP_BANNER, "paths": guides.FMIP_PATHS})
                if path == "/api/guides/erase":
                    return self._json({"warnings": guides.ERASE_WARNINGS})
                # ---------- 안드로이드 ----------
                if path == "/api/android/tools":
                    return self._json(app.android.tools() if hasattr(app.android, "tools") else {})
                if path == "/api/guides/android/recovery":
                    brand = (qs.get("brand") or [""])[0]
                    return self._json(app.android.recovery_guide(brand))
                if path == "/api/guides/android/brands":
                    return self._json({"brands": app.android.brands()})
                if path == "/api/guides/frp":
                    return self._json({"banner": FRP_BANNER, "paths": FRP_PATHS})
                if path == "/api/guides/erase-android":
                    return self._json({"warnings": ERASE_WARNINGS_ANDROID})
                # ---------- 기타 ----------
                if path == "/api/legal":
                    return self._json({"notice": guides.LEGAL_NOTICE})
                if path == "/api/demo/state":
                    be = app.android if (qs.get("platform") or [""])[0] == "android" else app.ios
                    ctl = be.demo_controls() if hasattr(be, "demo_controls") else None
                    if ctl is None:
                        return self._error("데모 모드가 아닙니다.")
                    return self._json(ctl)
                return self._error("not found", 404)
            except (BackendError, AndroidBackendError) as e:
                return self._error(str(e))
            except Exception as e:
                return self._error(f"서버 오류: {e}", 500)

        def do_POST(self):
            p = urlparse(self.path)
            path = p.path
            body = self._body()
            try:
                if path == "/api/mode":
                    mode = body.get("mode")
                    if mode not in ("real", "demo"):
                        return self._error("mode는 real|demo 이어야 합니다.")
                    app.set_mode(mode)
                    return self._json({"ok": True, "mode": mode})
                # ---------- iPhone ----------
                if path == "/api/recovery/enter":
                    return self._json(app.ios.enter_recovery(body.get("udid", "")))
                if path == "/api/recovery/exit":
                    return self._json(app.ios.exit_recovery())
                if path == "/api/device/reboot":
                    return self._json(app.ios.reboot_device(body.get("udid", "")))
                if path == "/api/download/start":
                    url, filename = body.get("url", ""), body.get("filename", "firmware.ipsw")
                    if not url.startswith("http"):
                        return self._error("올바른 다운로드 URL이 아닙니다.")
                    job_id = app.ios.start_download(url, filename)
                    return self._json({"ok": True, "job_id": job_id})
                if path == "/api/restore/start":
                    ipsw_path = body.get("ipsw_path", "")
                    if not body.get("confirm_erase"):
                        return self._error("데이터 전체 삭제 확인(confirm_erase)이 필요합니다.")
                    job_id = app.ios.start_restore(ipsw_path, ecid=body.get("ecid"))
                    return self._json({"ok": True, "job_id": job_id})
                # ---------- 안드로이드 ----------
                if path == "/api/android/reboot":
                    return self._json(app.android.reboot(body.get("serial", ""), body.get("target", "system")))
                if path == "/api/android/wipe":
                    if not body.get("confirm_erase"):
                        return self._error("데이터 전체 삭제 확인(confirm_erase)이 필요합니다.")
                    job_id = app.android.wipe_fastboot(body.get("serial"))
                    return self._json({"ok": True, "job_id": job_id})
                # ---------- 공통 ----------
                if path.startswith("/api/job/") and path.endswith("/cancel"):
                    job_id = path.split("/")[-2]
                    return self._json({"ok": app.jobs.cancel(job_id)})
                if path == "/api/demo/set":
                    plat = body.pop("platform", "ios")
                    be = app.android if plat == "android" else app.ios
                    if not hasattr(be, "demo_set"):
                        return self._error("데모 모드가 아닙니다.")
                    return self._json(be.demo_set(**body))
                if path == "/api/demo/reset":
                    plat = (body or {}).get("platform")
                    outs = {}
                    for name, be in (("ios", app.ios), ("android", app.android)):
                        if plat in (None, name) and hasattr(be, "demo_reset"):
                            outs[name] = be.demo_reset()
                    if not outs:
                        return self._error("데모 모드가 아닙니다.")
                    return self._json(outs)
                return self._error("not found", 404)
            except (BackendError, AndroidBackendError) as e:
                return self._error(str(e))
            except FileNotFoundError as e:
                return self._error(str(e))
            except Exception as e:
                return self._error(f"서버 오류: {e}", 500)

        # ------------------------------------------------------------ static
        def _static(self, rel: str):
            safe = Path(rel)
            if ".." in safe.parts:
                return self._error("forbidden", 403)
            fp = WEB_DIR / safe
            if not fp.is_file():
                return self._error("not found", 404)
            ctype = mimetypes.guess_type(str(fp))[0] or "application/octet-stream"
            data = fp.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def create_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, mode: str = "real"):
    app = App(start_mode=mode)
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    httpd.app = app  # 테스트용 핸들
    return httpd


def run(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, mode: str = "real", open_browser: bool = True):
    httpd = create_server(host, port, mode)
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    url = f"http://{shown_host}:{port}"
    print(f"==================================================================")
    print(f"  {APP_TITLE}  (iPhone + Android)")
    print(f"  주소: {url}    모드: {httpd.app.env()['mode_label']}")
    print(f"  종료: Ctrl+C")
    print(f"==================================================================")
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n종료합니다.")
    finally:
        httpd.server_close()
