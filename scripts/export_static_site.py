"""Export GlowBook Uganda's public pages as a static site for Netlify.

Netlify cannot run a Python/Django server, so this script renders the
public, read-only pages with Django at build time and writes them, together
with the collected static assets, to a folder Netlify publishes.

Pages that need a running server (login, registration, booking, dashboards,
admin and form submissions) are not exported.

Usage: python scripts/export_static_site.py [output_dir]
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else BASE_DIR / 'dist').resolve()

# Public pages rendered into the static site: URL path -> output file.
PAGES = {
    '/': 'index.html',
    '/services/': 'services/index.html',
    '/about/': 'about/index.html',
    '/contact/': 'contact/index.html',
    '/robots.txt': 'robots.txt',
    '/sitemap.xml': 'sitemap.xml',
    '/googledeed6e53a34f4187.html': 'googledeed6e53a34f4187.html',
}

# Netlify sets URL to the site's main address during builds.
HOST = urlparse(os.environ.get('URL', '')).hostname or 'glowbook-uganda.netlify.app'

# Build-only settings. The database is a throwaway SQLite file so the build
# never touches a real database, even if DATABASE_URL is set on the site.
build_db = Path(tempfile.mkdtemp()) / 'build.sqlite3'
os.environ['DATABASE_URL'] = f'sqlite:///{build_db}'
os.environ['DEBUG'] = 'False'
os.environ.setdefault('DJANGO_SECRET_KEY', 'static-export-build-only')
os.environ['ALLOWED_HOSTS'] = ','.join(
    filter(None, [os.environ.get('ALLOWED_HOSTS', ''), HOST])
)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'shamse.settings')

sys.path.insert(0, str(BASE_DIR))

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.test import Client  # noqa: E402


def main():
    call_command('collectstatic', interactive=False, verbosity=0)
    call_command('migrate', interactive=False, verbosity=0)

    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True)

    client = Client(HTTP_HOST=HOST)
    for path, filename in PAGES.items():
        response = client.get(path, secure=True)
        if response.status_code != 200:
            raise SystemExit(f'Export failed: {path} returned HTTP {response.status_code}')
        target = OUTPUT_DIR / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        print(f'Exported {path} -> {filename}')

    # Only the site's own assets are needed; Django admin assets are not used
    # by the exported pages. WhiteNoise's pre-compressed .gz copies are skipped
    # because Netlify compresses responses itself.
    static_prefix = settings.STATIC_URL.strip('/')
    shutil.copytree(
        Path(settings.STATIC_ROOT) / 'core',
        OUTPUT_DIR / static_prefix / 'core',
        ignore=shutil.ignore_patterns('*.gz', '*.br'),
    )
    print(f'Copied static assets -> {static_prefix}/core/')
    print(f'Static site written to {OUTPUT_DIR}')


if __name__ == '__main__':
    main()
