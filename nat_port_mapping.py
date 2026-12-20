#!/usr/bin/env python3
"""Bounded UPnP IGD port mapping for Gatorrent's pool listener.

This is deliberately a small, dependency-free client rather than a
general UPnP stack.  It discovers only WANIPConnection/WANPPPConnection
services, refuses non-local description/control URLs (an SSDP response
must not turn the app into a request proxy for the public internet),
caps every response, and creates one TCP mapping for the pool's own
listening port.  Failure is ordinary: many routers disable UPnP, use
CGNAT, or reject mappings, and the pool then keeps its honest
direct-only behaviour.
"""
from __future__ import annotations

import ipaddress
import secrets
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.sax.saxutils import escape

_SSDP_ADDR = ("239.255.255.250", 1900)
_SERVICE_TYPES = (
    "urn:schemas-upnp-org:service:WANIPConnection:1",
    "urn:schemas-upnp-org:service:WANPPPConnection:1",
)
_MAX_XML = 256 * 1024
_CONFLICT_CODES = {718, 724, 725}
_LEASE_REJECT_CODES = {725, 726}


class UPnPError(RuntimeError):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class PortMapping:
    external_port: int
    internal_port: int
    internal_client: str
    protocol: str
    lease_seconds: int
    gateway: str
    control_url: str
    service_type: str
    external_ip: str | None = None
    mapped_at: float = 0.0


def _local_url_allowed(url: str) -> bool:
    """Only a LAN gateway may be contacted from an SSDP response."""
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "http" or not parsed.hostname:
            return False
        host = parsed.hostname.strip("[]")
        ip = ipaddress.ip_address(host)
    except (ValueError, TypeError):
        return False
    return bool(ip.is_private or ip.is_loopback or ip.is_link_local)


def _local_ip_towards(host: str) -> str:
    """Source address the OS would use towards ``host`` (no packet sent)."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_DGRAM)
    try:
        sock.connect((host, 9))
        return str(sock.getsockname()[0])
    finally:
        sock.close()


class UPnPPortMapper:
    def __init__(self, timeout: float = 2.0, lease_seconds: int = 3600):
        self.timeout = max(0.1, min(float(timeout), 10.0))
        self.lease_seconds = max(0, min(int(lease_seconds), 86400))

    # -- discovery -----------------------------------------------------
    def _ssdp_locations(self) -> list[str]:
        locations: list[str] = []
        for service_type in _SERVICE_TYPES:
            request = (
                "M-SEARCH * HTTP/1.1\r\n"
                f"HOST: {_SSDP_ADDR[0]}:{_SSDP_ADDR[1]}\r\n"
                'MAN: "ssdp:discover"\r\n'
                "MX: 1\r\n"
                f"ST: {service_type}\r\n"
                "\r\n"
            ).encode("ascii")
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.settimeout(self.timeout)
                sock.sendto(request, _SSDP_ADDR)
                deadline = time.monotonic() + self.timeout
                while time.monotonic() < deadline:
                    try:
                        raw, _addr = sock.recvfrom(8192)
                    except socket.timeout:
                        break
                    for line in raw.decode("iso-8859-1", "replace").splitlines():
                        if line.lower().startswith("location:"):
                            location = line.split(":", 1)[1].strip()
                            if (_local_url_allowed(location)
                                    and location not in locations):
                                locations.append(location)
                            break
                    if len(locations) >= 8:
                        return locations
            except OSError:
                continue
            finally:
                sock.close()
        return locations

    def _fetch_xml(self, url: str) -> ET.Element:
        if not _local_url_allowed(url):
            raise UPnPError("refused non-local UPnP URL")
        req = urllib.request.Request(
            url, headers={"User-Agent": "Gatorrent-UPnP/1"})
        # A gateway must not redirect discovery/control to another host.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(req, timeout=self.timeout) as resp:
            raw = resp.read(_MAX_XML + 1)
        if len(raw) > _MAX_XML:
            raise UPnPError("UPnP description too large")
        if b"<!DOCTYPE" in raw.upper():
            raise UPnPError("UPnP description contains a DOCTYPE")
        return ET.fromstring(raw)

    @staticmethod
    def _local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def _services_from_description(self, location: str):
        root = self._fetch_xml(location)
        services = []
        for service in root.iter():
            if self._local_name(service.tag) != "service":
                continue
            fields = {}
            for child in service:
                fields[self._local_name(child.tag)] = (child.text or "").strip()
            service_type = fields.get("serviceType", "")
            control = fields.get("controlURL", "")
            if service_type not in _SERVICE_TYPES or not control:
                continue
            control_url = urllib.parse.urljoin(location, control)
            if _local_url_allowed(control_url):
                services.append((control_url, service_type))
        return services

    def discover_services(self) -> list[tuple[str, str]]:
        services: list[tuple[str, str]] = []
        for location in self._ssdp_locations():
            try:
                for service in self._services_from_description(location):
                    if service not in services:
                        services.append(service)
            except Exception:
                continue
        return services[:8]

    # -- SOAP ----------------------------------------------------------
    def _soap(self, control_url: str, service_type: str, action: str,
              arguments: dict[str, object]) -> dict[str, str]:
        if not _local_url_allowed(control_url):
            raise UPnPError("refused non-local UPnP control URL")
        args = "".join(
            f"<{name}>{escape(str(value))}</{name}>"
            for name, value in arguments.items())
        body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{action} xmlns:u="{escape(service_type)}">'
            f"{args}</u:{action}></s:Body></s:Envelope>"
        ).encode("utf-8")
        req = urllib.request.Request(
            control_url, data=body, method="POST",
            headers={
                "Content-Type": 'text/xml; charset="utf-8"',
                "SOAPAction": f'"{service_type}#{action}"',
                "User-Agent": "Gatorrent-UPnP/1",
            })
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read(_MAX_XML + 1)
        except urllib.error.HTTPError as exc:
            raw = exc.read(_MAX_XML + 1)
            if not raw:
                raise UPnPError(f"UPnP {action} HTTP {exc.code}") from exc
        if len(raw) > _MAX_XML or b"<!DOCTYPE" in raw.upper():
            raise UPnPError("unsafe UPnP SOAP response")
        root = ET.fromstring(raw)
        values: dict[str, str] = {}
        error_code = None
        error_description = ""
        for elem in root.iter():
            name = self._local_name(elem.tag)
            text = (elem.text or "").strip()
            if name == "errorCode":
                try:
                    error_code = int(text)
                except ValueError:
                    pass
            elif name == "errorDescription":
                error_description = text
            elif text:
                values[name] = text
        if error_code is not None:
            raise UPnPError(
                f"UPnP {action} failed {error_code}: {error_description}",
                code=error_code)
        return values

    def _external_ip(self, control_url: str, service_type: str) -> str | None:
        try:
            values = self._soap(control_url, service_type,
                                "GetExternalIPAddress", {})
        except Exception:
            return None
        value = values.get("NewExternalIPAddress")
        try:
            ip = ipaddress.ip_address(value or "")
        except ValueError:
            return None
        return str(ip) if ip.is_global else None

    def map_tcp(self, internal_port: int,
                internal_client: str | None = None,
                preferred_external_port: int | None = None,
                services: list[tuple[str, str]] | None = None
                ) -> PortMapping:
        """Create one TCP mapping, trying a few external ports on conflict."""
        internal_port = int(internal_port)
        if not 1 <= internal_port <= 65535:
            raise ValueError("internal_port out of range")
        candidates = services if services is not None else self.discover_services()
        if not candidates:
            raise UPnPError("no UPnP internet gateway found")
        last_error: Exception | None = None
        for control_url, service_type in candidates:
            gateway = urllib.parse.urlparse(control_url).hostname or ""
            client = internal_client or _local_ip_towards(gateway)
            try:
                client_ip = ipaddress.ip_address(client)
            except ValueError as exc:
                raise UPnPError("invalid internal client address") from exc
            if not (client_ip.is_private or client_ip.is_loopback
                    or client_ip.is_link_local):
                raise UPnPError("internal client is not a LAN address")
            first = int(preferred_external_port or internal_port)
            ports = [first]
            while len(ports) < 8:
                candidate = 20000 + secrets.randbelow(40000)
                if candidate not in ports:
                    ports.append(candidate)
            for external_port in ports:
                lease = self.lease_seconds
                while True:
                    try:
                        self._soap(
                            control_url, service_type, "AddPortMapping", {
                                "NewRemoteHost": "",
                                "NewExternalPort": external_port,
                                "NewProtocol": "TCP",
                                "NewInternalPort": internal_port,
                                "NewInternalClient": client,
                                "NewEnabled": 1,
                                "NewPortMappingDescription": "Gatorrent pool",
                                "NewLeaseDuration": lease,
                            })
                    except UPnPError as exc:
                        last_error = exc
                        if lease and exc.code in _LEASE_REJECT_CODES:
                            # Some IGDs only accept permanent mappings.
                            lease = 0
                            continue
                        break
                    return PortMapping(
                        external_port=external_port,
                        internal_port=internal_port,
                        internal_client=client,
                        protocol="TCP",
                        lease_seconds=lease,
                        gateway=gateway,
                        control_url=control_url,
                        service_type=service_type,
                        external_ip=self._external_ip(
                            control_url, service_type),
                        mapped_at=time.time())
                if not (isinstance(last_error, UPnPError)
                        and last_error.code in _CONFLICT_CODES):
                    break
        raise UPnPError(str(last_error or "UPnP mapping failed"),
                        code=getattr(last_error, "code", None))

    def renew(self, mapping: PortMapping) -> PortMapping:
        return self.map_tcp(
            mapping.internal_port,
            internal_client=mapping.internal_client,
            preferred_external_port=mapping.external_port,
            services=[(mapping.control_url, mapping.service_type)])

    def delete(self, mapping: PortMapping) -> bool:
        try:
            self._soap(mapping.control_url, mapping.service_type,
                       "DeletePortMapping", {
                           "NewRemoteHost": "",
                           "NewExternalPort": mapping.external_port,
                           "NewProtocol": mapping.protocol,
                       })
            return True
        except Exception:
            return False
