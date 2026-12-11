"""LAN-only DNS-SD publisher. TXT records never contain credentials."""
import ipaddress
import json
import logging
import socket
import threading
from pathlib import Path

SERVICE_TYPE = '_diagnosticlog._tcp.local.'
PROJECT = 'diagnostic-log'
LAN_RANGES = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def is_lan_address(value):
    try:
        address = ipaddress.ip_address(value)
        return any(address in network for network in LAN_RANGES)
    except ValueError:
        return False


def load_identity(home):
    value = json.loads((Path(home) / 'identity.json').read_text(encoding='utf-8'))
    import re
    if not re.fullmatch(r'[0-9a-f]{32}', value.get('receiver_id', '')):
        raise ValueError('invalid receiver identity; run setup_https.py')
    expected = 'diag-' + value['receiver_id'] + '.local'
    if value.get('hostname') != expected or value.get('project') != PROJECT:
        raise ValueError('receiver identity does not match this project')
    return value


def lan_addresses(interface=None):
    import ifaddr
    result = set()
    for adapter in ifaddr.get_adapters():
        names = (str(adapter.name), str(adapter.nice_name))
        if interface and interface not in names:
            continue
        if not interface and any(str(adapter.name).lower().startswith(p) for p in ('utun', 'tun', 'tap', 'docker', 'veth', 'tailscale')):
            continue
        for entry in adapter.ips:
            if entry.is_IPv4 and is_lan_address(entry.ip):
                result.add(entry.ip)
    return tuple(sorted(result))


class DiscoveryPublisher:
    def __init__(self, identity, port, interface=None, address_provider=lan_addresses):
        self.identity, self.port, self.interface = identity, port, interface
        self.address_provider = address_provider
        self.stop = threading.Event()
        self.thread = None
        self.zeroconf = None
        self.info = None
        self.addresses = ()

    def refresh(self):
        from zeroconf import IPVersion, ServiceInfo, Zeroconf
        addresses = self.address_provider(self.interface)
        if addresses == self.addresses:
            return
        if self.zeroconf:
            self.zeroconf.close()  # Withdraw old sockets/records before publishing new addresses.
            self.zeroconf, self.info = None, None
        self.addresses = ()
        if not addresses:
            logging.warning('No private LAN IPv4; discovery waits for Wi-Fi/Ethernet')
            return
        zc = Zeroconf(interfaces=list(addresses), ip_version=IPVersion.V4Only)
        identity = self.identity
        attributes = {'receiver_id': identity['receiver_id'], 'app': PROJECT, 'v': '1'}
        info = ServiceInfo(SERVICE_TYPE, f"{PROJECT}-{identity['receiver_id'][:8]}.{SERVICE_TYPE}",
                           addresses=[socket.inet_aton(a) for a in addresses], port=self.port,
                           server=identity['hostname'] + '.',
                           properties=attributes)
        try:
            zc.register_service(info)
        except BaseException:
            zc.close()
            raise
        self.zeroconf, self.info, self.addresses = zc, info, addresses
        logging.info('LAN discovery registered; interfaces=%d port=%d', len(addresses), self.port)

    def start(self):
        self.refresh()  # Missing dependency/invalid interface fails before claiming readiness.
        def watch():
            while not self.stop.wait(3):
                try:
                    self.refresh()
                except Exception as error:
                    logging.warning('LAN discovery refresh failed: %s', type(error).__name__)
        self.thread = threading.Thread(target=watch, name='diagnostic-discovery', daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=10)
        if self.zeroconf:
            self.zeroconf.close()
            self.zeroconf, self.info = None, None
