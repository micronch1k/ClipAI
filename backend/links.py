"""Import only public direct downloads. Never send credentials or follow redirects."""

import hashlib
import ipaddress
import re
import shutil
import socket
import ssl
import time
from http.client import HTTPException as ProtocolError
from http.client import HTTPSConnection
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import Field

from .core import DATA, db, dump
from .media import Strict, probe
from .queue import enqueue

router = APIRouter(prefix="/api/v1")


class Link(Strict):
    rights: bool
    url: str = Field(min_length=10, max_length=1800)


def parse(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.port not in (None, 443)
        or u.username is not None
        or u.query
        or u.fragment
        or not re.fullmatch(r"[A-Za-z0-9.-]+", u.hostname)
        or not u.path.startswith("/")
        or not url.isascii()
        or "\\" in url
        or any(ord(c) < 33 for c in url)
    ):
        raise ValueError("Use a direct public HTTPS file URL without credentials, query or fragment.")
    return u


def address(host):
    records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(record[4][0]) for record in records]
    if not ips or any(
        not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or getattr(ip, "ipv4_mapped", None)
        or getattr(ip, "sixtofour", None)
        or getattr(ip, "teredo", None)
        for ip in ips
    ):
        raise ValueError("Non-public addresses are blocked.")
    return str(next((i for i in ips if i.version == 4), ips[0]))


class Pinned(HTTPSConnection):
    def connect(self):
        ip = address(self.host)
        raw = socket.create_connection((ip, 443), timeout=15)
        try:
            self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def download(key, url, report):
    u = parse(url)
    folder = DATA / key
    folder.mkdir(exist_ok=True)
    path = folder / "source"
    partial = folder / "download.part"
    con = Pinned(u.hostname, timeout=15)
    try:
        report("Connecting")
        con.request("GET", u.path, headers={"Accept": "video/*, application/octet-stream"})
        r = con.getresponse()
        if r.status != 200 or not r.getheader("Content-Type", "").lower().startswith(
            ("video/", "application/octet-stream")
        ):
            raise ValueError(
                "Expected a direct video response. Redirects and web pages are not accepted."
            )
        raw = r.getheader("Content-Length", "")
        total = int(raw) if raw.isdigit() else 0
        limit = shutil.disk_usage(folder).free - 100_000_000
        if total > limit:
            raise ValueError("Insufficient free space.")
        size = 0
        h = hashlib.sha256()
        with partial.open("wb") as f:
            while chunk := r.read(1024 * 1024):
                size += len(chunk)
                if size > limit or shutil.disk_usage(folder).free < 100_000_000:
                    raise ValueError("Insufficient disk space.")
                h.update(chunk)
                f.write(chunk)
                report("Downloading", size, total)
        if not size or (total and total != size):
            raise ValueError("Incomplete download.")
        report("Checking video")
        media = probe(partial)
        media.update(rights=True, size=size)
        partial.replace(path)
        with db(True) as c:
            c.execute(
                "INSERT OR IGNORE INTO projects VALUES(?,?,?,?,?,NULL,NULL)",
                (key, u.hostname + " · " + key[:6], h.hexdigest(), dump(media), time.time()),
            )
            c.execute("UPDATE jobs SET project=?,payload='{}' WHERE id=?", (key, key))
        return {"source": key}
    except (OSError, ProtocolError):
        raise ValueError("Cannot download public media. Use a permitted local file.") from None
    finally:
        con.close()
        partial.unlink(missing_ok=True)


@router.post("/imports", status_code=202)
def new(link: Link):
    if not link.rights:
        raise HTTPException(403, "Permission required.")
    try:
        parse(link.url)
    except ValueError:
        raise HTTPException(
            422, "Enter a public HTTPS file link without query or credentials."
        ) from None
    with db(True) as c:
        return {"id": enqueue(c, None, "download", link.model_dump())}
