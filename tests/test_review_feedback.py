"""Regression coverage for the bundled Office tooling review feedback."""

import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".github" / "skills" / "xlsx" / "scripts"
SCHEMAS = SCRIPTS / "office" / "schemas"
sys.path.insert(0, str(SCRIPTS))

from office.helpers.pptx_slide import stranded_animation_targets
from office.helpers.pptx_theme import (
    _notes_master_share_is_inert,
    find_shared_master_themes,
)


PML = "http://schemas.openxmlformats.org/presentationml/2006/main"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
THEME_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme"


@pytest.mark.parametrize("build_kind", ["bldDgm", "bldOleChart"])
def test_stranded_animation_targets_include_all_shape_build_kinds(build_kind):
    root = ElementTree.fromstring(
        f"""<p:sld xmlns:p="{PML}">
          <p:spTree><p:cNvPr id="1"/></p:spTree>
          <p:timing><p:{build_kind} spid="99"/></p:timing>
        </p:sld>"""
    )

    messages = stranded_animation_targets(root)

    assert len(messages) == 1
    assert "shape id 99" in messages[0]


@pytest.mark.parametrize(
    "presentation",
    [
        f'<p:presentation xmlns:p="{PML}"><p:sldIdLst/><p:notesMasterIdLst/></p:presentation>',
        f'<presentation xmlns="{PML}"><sldIdLst/><notesMasterIdLst/></presentation>',
    ],
)
def test_inert_notes_master_detection_uses_namespaces_not_prefixes(presentation):
    assert _notes_master_share_is_inert({"ppt/presentation.xml": presentation.encode()})


def test_inert_notes_master_detection_requires_directly_following_sld_list():
    presentation = f"""<p:presentation xmlns:p="{PML}">
      <p:sldIdLst/><p:extLst/><p:notesMasterIdLst/>
    </p:presentation>"""

    assert not _notes_master_share_is_inert({"ppt/presentation.xml": presentation.encode()})


def test_theme_relationship_detection_is_prefix_and_quote_independent():
    master = "ppt/slideMasters/slideMaster1.xml"
    second_master = "ppt/slideMasters/slideMaster2.xml"
    theme_path = "ppt/theme/theme1.xml"
    files = {
        master: b"<p:sldMaster/>",
        second_master: b"<p:sldMaster/>",
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": (
            f"<Relationships xmlns='{REL}'>"
            f"<Relationship Type='{THEME_REL_TYPE}' Target='../theme/theme1.xml'/>"
            "</Relationships>"
        ).encode(),
        "ppt/slideMasters/_rels/slideMaster2.xml.rels": (
            f"<pkg:Relationships xmlns:pkg='{REL}'>"
            f"<pkg:Relationship Type='{THEME_REL_TYPE}' Target='../theme/theme1.xml'/>"
            "</pkg:Relationships>"
        ).encode(),
        theme_path: b"<a:theme/>",
    }

    assert find_shared_master_themes(files) == [
        "ppt/slideMasters/slideMaster2.xml shares ppt/theme/theme1.xml "
        "with ppt/slideMasters/slideMaster1.xml"
    ]


def test_word_extension_schemas_use_builtin_string_type():
    for relative_path in (
        "microsoft/wml-sdtdatahash-2020.xsd",
        "microsoft/wml-symex-2015.xsd",
    ):
        schema = (SCHEMAS / relative_path).read_text()

        assert "w12:ST_String" not in schema
        assert "type=\"xsd:string\"" in schema


def test_core_properties_schema_imports_are_local_and_not_silently_ignored():
    schema_path = SCHEMAS / "ecma" / "fouth-edition" / "opc-coreProperties.xsd"
    schema = ElementTree.parse(schema_path).getroot()
    schema_dir = schema_path.parent
    namespace = "{http://www.w3.org/2001/XMLSchema}"
    imports = schema.findall(f"{namespace}import")

    assert imports
    for imported in imports:
        location = imported.get("schemaLocation")
        assert location and "://" not in location
        assert (schema_dir / location).is_file()

    validator = (SCRIPTS / "office" / "validators" / "base.py").read_text()
    assert '"purl.org/dc/terms"' not in validator
