import importlib.util
import json
from pathlib import Path
import zipfile

import pytest


def packager():
    path = Path(__file__).resolve().parents[3] / 'scripts/package_indesign_plugin.py'
    spec = importlib.util.spec_from_file_location('indesign_packager', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_customer_bundle_scopes_permissions_and_includes_only_runtime_files(tmp_path):
    output = tmp_path / 'customer.zip'
    packager().prepare_bundle('https://customer.example.com/api/', output, 'adobe-issued-id')
    with zipfile.ZipFile(output) as archive:
        manifest = json.loads(archive.read('manifest.json'))
        assert manifest['id'] == 'adobe-issued-id' and manifest['host']['minVersion'] == '18.5'
        assert manifest['requiredPermissions']['network']['domains'] == ['https://customer.example.com']
        config = archive.read('config.js').decode()
        assert 'https://customer.example.com/api' in config and 'localhost' not in config
        assert all(name in archive.namelist() for name in ['index.js', 'client.js', 'document.js', 'index.html', 'styles.css', 'icons/icon-24.png'])
        assert not any('test' in name or name.endswith('.env') for name in archive.namelist())


@pytest.mark.parametrize('address', ['http://customer.example.com', 'https://name:password@example.com', 'https://example.com?token=secret'])
def test_customer_bundle_rejects_insecure_addresses_before_writing(tmp_path, address):
    output = tmp_path / 'bad.zip'
    with pytest.raises(ValueError):
        packager().prepare_bundle(address, output)
    assert not output.exists()


def test_bundle_cannot_overwrite_existing_artifacts_or_impersonate_a_ccx(tmp_path):
    output = tmp_path / 'existing.zip'; output.write_bytes(b'keep')
    with pytest.raises(FileExistsError):
        packager().prepare_bundle('http://localhost:9876', output)
    assert output.read_bytes() == b'keep'
    with pytest.raises(ValueError, match='Adobe UDT'):
        packager().prepare_bundle('http://localhost:9876', tmp_path / 'fake.ccx')
