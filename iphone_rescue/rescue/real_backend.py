"""실제 iPhone 제어 백엔드.

- 일반 모드 장치: usbmux(lockdownd)로 조회 — pymobiledevice3 사용
- 복구/DFU 모드 장치: USB 열거(Apple vendor + product-id)로 탐지 — pyusb 사용
- 잠금 해제(암호/Face ID 분실): 기종별 버튼 조합으로 복구 모드 진입 안내 후
  `pymobiledevice3 restore update --erase -i <ipsw>` 로 공장 초기화

pymobiledevice3 는 "실기기 모드"에서만 필요하므로 지연 임포트한다
(없으면 UI에서 설치 안내를 띄운다).
"""
import asyncio
import platform
import re
from importlib import metadata

from . import __version__
from .config import APP_NAME, IPSW_DIR, USB_APPLE_VENDOR, USB_MODE_IDS
from .jobs import JobManager


class BackendError(RuntimeError):
    pass


def _pm3_available() -> tuple[bool, str]:
    """pymobiledevice3 설치 여부와 버전."""
    try:
        return True, metadata.version("pymobiledevice3")
    except metadata.PackageNotFoundError:
        return False, ""


class RealBackend:
    mode = "real"
    mode_label = "실제 기기 모드"

    def __init__(self, jobs: JobManager):
        self.jobs = jobs
        ok, ver = _pm3_available()
        self._pm3_ok = ok
        self._pm3_ver = ver

    # ------------------------------------------------------------------ env
    def env(self) -> dict:
        os_name = platform.system()
        install_hint = ""
        if not self._pm3_ok:
            install_hint = "pip install pymobiledevice3 후 다시 실행하세요."
        elif os_name == "Windows":
            install_hint = "Windows에서는 Apple Devices 앱(또는 iTunes)이 설치되어 있어야 USB로 인식됩니다."
        elif os_name == "Linux":
            install_hint = "Linux에서는 usbmuxd(usbmuxd2)가 실행 중이어야 합니다. 예: sudo apt install usbmuxd libimobiledevice-utils"
        return {
            "app": APP_NAME, "version": __version__,
            "mode": self.mode, "mode_label": self.mode_label,
            "os": f"{os_name} {platform.release()}",
            "pm3_installed": self._pm3_ok,
            "pm3_version": self._pm3_ver,
            "install_hint": install_hint,
        }

    def _need_pm3(self):
        if not self._pm3_ok:
            raise BackendError("pymobiledevice3가 설치되어 있지 않습니다. (pip install pymobiledevice3)")

    # ------------------------------------------------------------------ scan
    def scan(self) -> dict:
        devices, hints = [], []
        devices += self._scan_usb_recovery()
        if self._pm3_ok:
            normal, usbmux_ok, err = self._scan_usbmux()
            devices += normal
            if not usbmux_ok:
                hints.append({
                    "kind": "usbmux",
                    "text": "usbmux 연결 실패 — iTunes/Apple Devices(Windows) 또는 usbmuxd(Linux)가 "
                            "설치·실행 중인지 확인하세요." + (f" ({err})" if err else ""),
                })
        else:
            hints.append({"kind": "pm3", "text": "pymobiledevice3 미설치 — 일반 모드 장치 조회 불가. "
                                                 "'pip install pymobiledevice3' 후 재시작하세요."})
        # 중복 제거: 복구 모드로 이미 잡힌 장치와 usbmux 장치는 별개 모드로 간주
        return {"devices": devices, "hints": hints}

    def _scan_usb_recovery(self) -> list:
        """pyusb로 복구/DFU 모드 장치 탐지 (비차단, 권한 실패는 조용히 건너뜀)."""
        out = []
        try:
            from usb.core import find as usb_find  # pymobiledevice3 의존성인 pyusb 재사용
            from usb.util import get_string
        except Exception:
            return out
        try:
            devs = usb_find(find_all=True, idVendor=USB_APPLE_VENDOR)
            for d in devs or []:
                mode = USB_MODE_IDS.get(d.idProduct)
                if not mode:
                    continue
                info = {
                    "mode": mode, "paired": None, "name": None,
                    "product_type": None, "display_name": None,
                    "ios": None, "udid": None, "serial": None,
                    "ecid": None, "activation": None,
                }
                # 복구모드 장치는 시리얼 문자열에 "CPID:8011 BDID:0C ECID:xxxx SRNM:..." 형태를 담는다.
                try:
                    raw = get_string(d, d.iSerialNumber) if d.iSerialNumber else ""
                except Exception:
                    raw = ""
                info["raw"] = raw or ""
                m = re.search(r"CPID:([0-9A-Fa-f]+)\s+BDID:([0-9A-Fa-f]+)", raw or "")
                if m:
                    info["chip_id"] = int(m.group(1), 16)
                    info["board_id"] = int(m.group(2), 16)
                    pt = self._product_type_from_chip(info["chip_id"], info["board_id"])
                    info["product_type"] = pt
                    info["display_name"] = self._display_name(pt)
                ec = re.search(r"ECID:([0-9A-Fa-f]+)", raw or "")
                if ec:
                    info["ecid"] = hex(int(ec.group(1), 16))
                sn = re.search(r"SRNM:([A-Z0-9]+)", raw or "")
                if sn:
                    info["serial"] = sn.group(1)
                info["id"] = f"usb-{d.idProduct:04x}-{info['serial'] or 'unknown'}"
                out.append(info)
        except Exception:
            pass
        return out

    @staticmethod
    def _product_type_from_chip(chip_id: int, board_id: int):
        try:
            from pymobiledevice3.irecv_devices import IRECV_DEVICES
            for dev in IRECV_DEVICES:
                if dev.chip_id == chip_id and dev.board_id == board_id:
                    return dev.product_type
        except Exception:
            pass
        return None

    @staticmethod
    def _display_name(product_type: str | None):
        if not product_type:
            return None
        try:
            from pymobiledevice3.irecv_devices import IRECV_DEVICES
            for dev in IRECV_DEVICES:
                if dev.product_type == product_type:
                    return dev.display_name
        except Exception:
            pass
        return product_type

    def _scan_usbmux(self):
        devices, err = [], ""
        try:
            devices = asyncio.run(asyncio.wait_for(self._scan_usbmux_async(), timeout=12))
        except Exception as e:  # ConnectionFailedToUsbmuxdError 등
            err = str(e) or type(e).__name__
        return devices, not err, err

    async def _scan_usbmux_async(self) -> list:
        from pymobiledevice3 import usbmux
        from pymobiledevice3.lockdown import create_using_usbmux

        out = []
        try:
            listed = await usbmux.list_devices()
        except Exception:
            raise
        for dev in listed:
            if getattr(dev, "connection_type", "") != "USB":
                continue  # 네트워크 장치는 제외 (케이블 연결만 안내)
            serial = getattr(dev, "serial", "")
            info = {
                "id": f"mux-{serial}", "udid": serial, "mode": "normal",
                "paired": False, "name": None, "product_type": None,
                "display_name": None, "ios": None, "build": None,
                "serial": None, "ecid": None, "activation": None,
            }
            try:
                lockdown = await create_using_usbmux(serial=serial, connection_type="USB", autopair=False)
                try:
                    vals = lockdown.all_values or {}
                except Exception:
                    vals = {}
                info.update({
                    "paired": True,
                    "name": vals.get("DeviceName"),
                    "product_type": vals.get("ProductType"),
                    "display_name": self._display_name(vals.get("ProductType")),
                    "ios": vals.get("ProductVersion"),
                    "build": vals.get("BuildVersion"),
                    "serial": vals.get("SerialNumber"),
                    "activation": vals.get("ActivationState"),
                })
                try:
                    info["ecid"] = hex(lockdown.ecid) if lockdown.ecid else None
                except Exception:
                    pass
                try:
                    lockdown.close()
                except Exception:
                    pass
            except Exception:
                # 미페어링/잠금 상태 — UDID만 표시하고 '신뢰 필요' 안내
                info["paired"] = False
            out.append(info)
        return out

    # -------------------------------------------------------------- actions
    def enter_recovery(self, udid: str) -> dict:
        """페어링된 일반 모드 장치를 소프트웨어로 복구 모드에 진입시킨다."""
        self._need_pm3()
        async def _enter():
            from pymobiledevice3.lockdown import create_using_usbmux
            lockdown = await create_using_usbmux(serial=udid, connection_type="USB", autopair=False)
            lockdown.enter_recovery()
        try:
            asyncio.run(asyncio.wait_for(_enter(), timeout=30))
        except Exception as e:
            raise BackendError(
                "복구 모드 진입 실패(잠긴 기기는 페어링이 안 되므로 버튼 조합으로 진입하세요): "
                f"{e}") from e
        return {"ok": True, "text": "복구 모드 진입 명령을 병냈습니다. 화면에 '컴퓨터+케이블'이 뜨는지 확인하세요."}

    def exit_recovery(self) -> dict:
        self._need_pm3()
        try:
            from pymobiledevice3.irecv import IRecv
            irecv = IRecv(timeout=3, is_recovery=True)
            try:
                irecv.send_command("setenv auto-boot true")
                irecv.send_command("saveenv")
            except Exception:
                pass
            irecv.reboot()
        except Exception as e:
            raise BackendError(f"복구 모드 종료 실패(복구 모드 장치가 연결돼 있나요?): {e}") from e
        return {"ok": True, "text": "복구 모드 종료(재부팅) 명령을 병냈습니다."}

    def reboot_device(self, udid: str) -> dict:
        self._need_pm3()
        async def _reboot():
            from pymobiledevice3.lockdown import create_using_usbmux
            from pymobiledevice3.services.diagnostics import DiagnosticsService
            lockdown = await create_using_usbmux(serial=udid, connection_type="USB", autopair=False)
            DiagnosticsService(lockdown).restart()
        try:
            asyncio.run(asyncio.wait_for(_reboot(), timeout=30))
        except Exception as e:
            raise BackendError(f"재시동 실패: {e}") from e
        return {"ok": True, "text": "재시동 명령을 병냈습니다."}

    # ----------------------------------------------------------------- ipsw
    def firmwares(self, identifier: str) -> dict:
        from .ipsw_api import fetch_device_info, signed_firmwares
        info = fetch_device_info(identifier)
        return {
            "identifier": info.get("identifier", identifier),
            "name": info.get("name", identifier),
            "firmwares": signed_firmwares(info),
        }

    def local_ipsws(self) -> list:
        out = []
        for p in sorted(IPSW_DIR.glob("*.ipsw")):
            try:
                st = p.stat()
                out.append({"path": str(p), "name": p.name, "size": st.st_size})
            except OSError:
                pass
        return out

    def start_download(self, url: str, filename: str) -> str:
        dest = IPSW_DIR / filename
        job = self.jobs.start_download(url, str(dest), filename)
        return job.id

    def start_restore(self, ipsw_path: str, ecid: str | None = None) -> str:
        self._need_pm3()
        import os
        if not os.path.exists(ipsw_path):
            raise BackendError(f"IPSW 파일이 없습니다: {ipsw_path}")
        job = self.jobs.start_restore(ipsw_path, ecid=ecid)
        return job.id

    # ----------------------------------------------------------------- demo
    def demo_controls(self):
        return None
