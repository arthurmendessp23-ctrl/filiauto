"""Read-only verification of the synthetic browser brand after a sandbox restart."""
import json
import re
import sys
from PIL import Image
from server.config import load_profile, data_directory
from server.operations import identifier
from server.platform import Platform


def main():
    profile = load_profile()
    if profile.name != 'development':
        raise RuntimeError('Somente development.')
    fixture = json.load(sys.stdin)
    tid = fixture['tenant_id']
    if not re.fullmatch('[a-f0-9]{64}',tid):
        raise RuntimeError('Identificador de fixture inválido.')
    expected = fixture['brand']
    if not expected['brand'].startswith('Vitrine'):
        raise RuntimeError('A prova exige a marca sintética da jornada visual.')
    platform = Platform(profile)
    try:
        tenant = platform.db.collection('tenants').document(tid)
        assert tenant.collection('settings').document('brand').get().to_dict() == expected
        logo = identifier(expected['logo_asset'])
        with Image.open(data_directory() / 'assets' / tid / (logo+'.png')) as image:
            image.verify()
        expected_count=fixture.get('expected_offer_count',26)
        assert tenant.collection('offers').count().get()[0][0].value == expected_count
        print(f'Persistência OK: identidade visual, PNG da logomarca e {expected_count} ofertas após stop/up.')
    finally:
        platform.db.close()


if __name__ == '__main__':
    main()
