#!/usr/bin/env python3
"""Prepare a scoped UXP source bundle for loading/packaging in Adobe UDT.

This creates a ZIP, not an Adobe-verified CCX installer. Supply the Adobe-issued
plugin ID before packaging a customer installer with UDT.
"""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'packages/indesign-plugin'
RUNTIME_FILES = ['manifest.json', 'index.html', 'styles.css', 'index.js', 'client.js', 'document.js', 'README.md']


def prepare_bundle(server_url: str, destination: Path, plugin_id: str | None = None):
    address = server_url.strip().rstrip('/')
    parsed = urlsplit(address)
    if (parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or re.search(r'[\\\s]', address)):
        raise ValueError('Supply a plain HTTP(S) Studio URL without credentials, query or fragment')
    if parsed.scheme != 'https' and parsed.hostname not in {'localhost', '127.0.0.1', '::1'}:
        raise ValueError('Remote Studio URLs must use HTTPS')
    if any(part in {'.', '..'} for part in unquote(parsed.path).split('/')):
        raise ValueError('The Studio URL cannot contain path traversal')
    port = parsed.port
    host = f'[{parsed.hostname}]' if ':' in parsed.hostname else parsed.hostname
    origin = f'{parsed.scheme}://{host}' + (f':{port}' if port and not (parsed.scheme == 'https' and port == 443) else '')
    address = origin + parsed.path.rstrip('/')
    if plugin_id is not None and not re.fullmatch(r'[A-Za-z0-9_.-]+', plugin_id):
        raise ValueError('The Adobe plugin ID contains invalid characters')
    if destination.suffix.lower() != '.zip':
        raise ValueError('Use a .zip source bundle; create the .ccx installer using Adobe UDT')
    manifest = json.loads((SOURCE / 'manifest.json').read_text())
    manifest['requiredPermissions']['network']['domains'] = [origin]
    if plugin_id:
        manifest['id'] = plugin_id
    config = {'defaultServerUrl': address, 'allowedOrigins': [origin]}
    # Validate all inputs/resources before creating the archive.
    contents = {name: (SOURCE / name).read_bytes() for name in RUNTIME_FILES}
    for icon in (SOURCE / 'icons').glob('*.png'):
        contents[f'icons/{icon.name}'] = icon.read_bytes()
    contents['manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    contents['config.js'] = ('module.exports = ' + json.dumps(config, indent=2) + ';\n').encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in contents.items():
            archive.writestr(name, data)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server-url', default='http://localhost:9876')
    parser.add_argument('--plugin-id', help='Adobe-issued plugin ID for subsequent CCX packaging')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist/brandstack-indesign-development.zip')
    args = parser.parse_args()
    try:
        path = prepare_bundle(args.server_url, args.output, args.plugin_id)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f'Prepared {path}. Extract, load manifest.json in Adobe UDT, then test in InDesign 18.5+.')


if __name__ == '__main__':
    main()
