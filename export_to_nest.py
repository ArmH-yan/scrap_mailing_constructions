"""
Copy the outreach email into NEST, so mailings started in NEST's manager web send it.

NEST doesn't run Jinja: it keeps its own copy of the email as its default campaign body
(apps/api/app/modules/outreach/email_template.html, with {{ company_name }}-style fill-ins
and {% if %} blocks) plus the images next to it (email_images/<cid>.png|jpg). This
renders templates/email_template.html once with markers in place of the per-company
values, turns the markers into NEST's fill-ins, and replaces both.

usage: python export_to_nest.py [path to nest-apps]   (default F:/nest-apps)

Afterwards commit and deploy NEST. Only campaigns created after the deploy start with
the new body; existing ones keep the body they were saved with (paste the new one in).
"""

import re
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from main import load_email_template  # noqa: E402
from src.email_assets import all_images, load_email_images, template_images  # noqa: E402

FILL_INS = ["company_name", "sender_email", "website_url", "phone_url", "unsubscribe_url"]


def marker(name: str) -> str:
    return f"@@{name}@@"


def export(nest_dir: Path) -> None:
    outreach = nest_dir / "apps" / "api" / "app" / "modules" / "outreach"
    if not outreach.is_dir():
        sys.exit(f"Not a nest-apps checkout: {outreach} is missing")

    images = load_email_images()
    body = load_email_template().render(
        **{name: marker(name) for name in FILL_INS},
        **template_images(images),
    )
    # the template builds the contact link as website_url + "?to=/contact"; NEST has its own
    body = body.replace(marker("website_url") + "?to=/contact", "{{ contact_url }}")
    # the unsubscribe link only shows when NEST has a tracked link for it
    body, n = re.subn(r'(<a [^>]*href="@@unsubscribe_url@@".*?</a> կամ)',
                      r"{% if unsubscribe_url %}\1{% endif %}", body, flags=re.S)
    if n != 1:
        sys.exit("Couldn't find the unsubscribe link in the rendered template")
    body = re.sub(r"@@(\w+)@@", r"{{ \1 }}", body)
    (outreach / "email_template.html").write_text(body, encoding="utf-8", newline="\n")

    folder = outreach / "email_images"
    folder.mkdir(exist_ok=True)
    for old in folder.iterdir():
        if old.suffix in (".png", ".jpg"):
            old.unlink()
    for img in all_images(images):
        (folder / img.filename).write_bytes(img.data)
    print(f"Template ({len(body) // 1024} KB) and {len(all_images(images))} images written to {outreach}")


if __name__ == "__main__":
    export(Path(sys.argv[1] if len(sys.argv) > 1 else "F:/nest-apps"))
