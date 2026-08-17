"""ipsw.me 공개 API 클라이언트 — 서명된(설치 가능한) 최신 펌웨어 조회.

순수 stdlib(urllib)만 사용해 사용자 PC에서 별도 의존성 없이 동작한다.
응답은 짧게 디스크 캐시한다.
"""
import json
import time
import urllib.request
from pathlib import Path

from .config import CACHE_DIR, IPSW_ME_DEVICE_API

_CACHE_TTL = 600  # 10분


class IpswApiError(RuntimeError):
    pass


def _cache_path(identifier: str) -> Path:
    return CACHE_DIR / f"ipsw_{identifier.replace(',', '_')}.json"


def fetch_device_info(identifier: str, timeout: int = 30, use_cache: bool = True) -> dict:
    """api.ipsw.me 응답 전체(dict) 반환. 실패 시 IpswApiError."""
    cp = _cache_path(identifier)
    if use_cache and cp.exists() and time.time() - cp.stat().st_mtime < _CACHE_TTL:
        try:
            return json.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            pass

    url = IPSW_ME_DEVICE_API.format(identifier=identifier)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "iRescue/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # 네트워크/파싱 오류 일괄 처리
        raise IpswApiError(f"펌웨어 정보 조회 실패: {e}") from e

    if "firmwares" not in data:
        raise IpswApiError(f"알 수 없는 기기 식별자이거나 응답 형식이 다릅니다: {identifier}")
    try:
        cp.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass
    return data


def signed_firmwares(device_info: dict) -> list:
    """현재 Apple이 서명 중인(설치 가능) 펌웨어만 최신순으로 반환."""
    out = []
    for fw in device_info.get("firmwares", []):
        if not fw.get("signed"):
            continue
        out.append({
            "version": fw.get("version", "?"),
            "buildid": fw.get("buildid", "?"),
            "url": fw.get("url"),
            "filesize": fw.get("filesize") or 0,
            "sha1": fw.get("sha1sum"),
        })
    return out


def latest_signed(device_info: dict) -> dict | None:
    fws = signed_firmwares(device_info)
    return fws[0] if fws else None


def ipsw_filename(entry: dict, identifier: str) -> str:
    """다운로드 파일명 생성."""
    url = entry.get("url") or ""
    name = url.rsplit("/", 1)[-1] if "/" in url else ""
    if not name.endswith(".ipsw"):
        name = f"{identifier}_{entry.get('version','x')}_{entry.get('buildid','x')}_Restore.ipsw"
    return name
