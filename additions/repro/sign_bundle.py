#!/usr/bin/env python3
"""Sign a v1 bundle with Ed25519; keys are PEM encoded (cryptography package)."""
import argparse
import hashlib
from pathlib import Path
import struct
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def sign(payload, key):
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError('expected an Ed25519 private key')
    if len(payload) < 56 or payload[:8] != b'A64PKG1\0':
        raise ValueError('expected a v1 bundle')
    manifest = struct.pack('<8sIIQ32s', b'A64SIG2\0', 2, 120, len(payload), hashlib.sha256(payload).digest())
    return manifest + key.sign(manifest) + payload


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('sign'); s.add_argument('key'); s.add_argument('input'); s.add_argument('output')
    h = sub.add_parser('public-header'); h.add_argument('key'); h.add_argument('output')
    a = p.parse_args()
    if a.cmd == 'sign':
        key = serialization.load_pem_private_key(Path(a.key).read_bytes(), password=None)
        Path(a.output).write_bytes(sign(Path(a.input).read_bytes(), key))
    else:
        key = serialization.load_pem_public_key(Path(a.key).read_bytes())
        if not isinstance(key, Ed25519PublicKey): raise ValueError('expected an Ed25519 public key')
        raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        Path(a.output).write_text('#include <stdint.h>\nstatic const uint8_t boot_public_key[32] = {' +
                                  ','.join(f'0x{x:02x}' for x in raw) + '};\n')

if __name__ == '__main__': main()
