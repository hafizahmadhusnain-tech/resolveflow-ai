import json
from pathlib import Path

from backend import __version__
from backend.contract import schema
from backend.invoicing.demo import EXAMPLE, references
from backend.invoicing.extract import extract, parse
from backend.support.api import DEMO
from backend.support.mail import parse as parse_mail

DEMO_DIR = Path("docs/demo")


def test_contract_and_client_version() -> None:
    api = json.loads(Path("docs/openapi.json").read_text(encoding="utf-8"))
    package = json.loads(Path("frontend/package.json").read_text(encoding="utf-8"))
    assert api == schema()
    assert api["info"]["version"] == package["version"] == __version__
    assert api["paths"]["/workflows/{key}/decision"]["post"]["security"]


def test_demo_files_match_bootstrap() -> None:
    assert parse_mail((DEMO_DIR / "request.eml").read_bytes()) == parse_mail(DEMO)
    assert json.loads(
        (DEMO_DIR / "purchasing.json").read_text()
    ) == references().model_dump(mode="json")
    assert extract((DEMO_DIR / "invoice.pdf").read_bytes()).document == parse(EXAMPLE)
