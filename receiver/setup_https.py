#!/usr/bin/env python3
"""Configure one persistent receiver identity; never bind the APK to a LAN IP."""
import argparse
import json
import secrets
import shutil
import subprocess
import uuid
from pathlib import Path
from discovery import PROJECT, load_identity

DEFAULT_HOME = Path.home() / '.diagnostic-log' / 'diagnostic_receiver'


def run(*args):
    subprocess.run(['openssl', *map(str, args)], check=True, timeout=45,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--home', type=Path, default=DEFAULT_HOME)
    p.add_argument('--port', type=int, default=18777)
    args = p.parse_args()
    if not 1024 <= args.port <= 65535:
        p.error('port must be in [1024, 65535]')
    if not shutil.which('openssl'):
        p.error('OpenSSL 3+ required on PATH')
    version = subprocess.check_output(['openssl', 'version'], text=True, timeout=10).split()
    if len(version) < 2 or version[0] != 'OpenSSL' or int(version[1].split('.')[0]) < 3:
        p.error('OpenSSL 3+ required (not older LibreSSL)')
    home = args.home
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    home.chmod(0o700)
    tls = home / 'tls'
    tls.mkdir(mode=0o700, exist_ok=True)
    identity_file = home / 'identity.json'
    if identity_file.exists():
        identity = load_identity(home)
    else:
        receiver_id = uuid.uuid4().hex
        identity = {'receiver_id': receiver_id, 'hostname': 'diag-' + receiver_id + '.local', 'project': PROJECT}
    identity['port'] = args.port
    identity_file.write_text(json.dumps(identity, indent=2) + '\n', encoding='utf-8')
    token_file = home / 'token'
    if not token_file.exists():
        token_file.write_text(secrets.token_urlsafe(32) + '\n', encoding='ascii')
    token_file.chmod(0o600)
    token = token_file.read_text(encoding='ascii').strip()
    ca_key, ca_cert = tls / 'ca.key', tls / 'ca.crt'
    if not ca_key.exists() or not ca_cert.exists():
        if ca_key.exists() or ca_cert.exists():
            raise RuntimeError('CA key/certificate pair incomplete; refusing rotation')
        run('req', '-x509', '-newkey', 'rsa:3072', '-noenc', '-sha256', '-days', '3650',
            '-subj', '/CN=Diagnostic Log Local Diagnostic CA',
            '-addext', 'basicConstraints=critical,CA:TRUE,pathlen:0', '-addext', 'keyUsage=critical,keyCertSign,cRLSign',
            '-keyout', ca_key, '-out', ca_cert)
        ca_key.chmod(0o600)
    request, extensions = tls / 'server.csr', tls / 'server.ext'
    extensions.write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n'
                          'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:' + identity['hostname'] + '\n', encoding='ascii')
    try:
        run('req', '-newkey', 'rsa:3072', '-noenc', '-subj', '/CN=Diagnostic Log Diagnostic Receiver',
            '-keyout', tls / 'server.key', '-out', request)
        (tls / 'server.key').chmod(0o600)
        run('x509', '-req', '-in', request, '-CA', ca_cert, '-CAkey', ca_key, '-CAcreateserial',
            '-out', tls / 'server.crt', '-days', '825', '-sha256', '-extfile', extensions)
    finally:
        request.unlink(missing_ok=True)
        extensions.unlink(missing_ok=True)
    print('LAN discovery identity configured; CA and token retained; no IP is embedded in the APK.')


if __name__ == '__main__':
    main()
