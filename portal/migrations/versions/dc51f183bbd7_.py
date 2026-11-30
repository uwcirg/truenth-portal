"""fix physactivity valueCoding

Revision ID: dc51f183bbd7
Revises: 138e7a0feffc
Create Date: 2026-11-30 19:00:52.692

"""
from alembic import op
from copy import deepcopy
from pathlib import Path
import json
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'dc51f183bbd7'
down_revision = '138e7a0feffc'

CODING_SYSTEM = "https://eproms.truenth.org/api/codings/assessment"

QUESTIONNAIRE_JSON = (
    Path(__file__).resolve().parents[2] / "config" / "eproms" / "Questionnaire.json"
)


def _load_physactivity_option_map():
    """Build code->display map from the physactivity Questionnaire."""
    with open(QUESTIONNAIRE_JSON) as f:
        data = json.load(f)

    phys = None
    for entry in data["entry"]:
        questionnaire = entry.get("resource") or entry
        for ident in questionnaire.get("identifier", []):
            if ident.get("value") == "physactivity":
                phys = questionnaire
                break
        if phys:
            break

    if not phys:
        raise RuntimeError(
            "physactivity Questionnaire not found in {}".format(QUESTIONNAIRE_JSON)
        )

    option_map = {}
    for item in phys.get("item", []):
        for opt in item.get("option", []):
            value_coding = opt.get("valueCoding", {})
            code = value_coding.get("code")
            display = value_coding.get("display")
            if code and display:
                option_map[code] = display
    return option_map


PHYSACTIVITY_OPTION_MAP = _load_physactivity_option_map()


def _build_physactivity_lookup():
    lookup = {}
    for code, text in PHYSACTIVITY_OPTION_MAP.items():
        link_id = code.rsplit(".", 1)[0]
        lookup[(link_id, text)] = code
    return lookup


PHYSACTIVITY_LOOKUP = _build_physactivity_lookup()


def lookup_code(link_id, value_string):
    return PHYSACTIVITY_LOOKUP.get((link_id, value_string))


def update_physactivity_codes(document: dict) -> dict:
    """Add missing valueCoding entries for physactivity answers."""
    doc = deepcopy(document)
    for question in doc.get("group", {}).get("question", []):
        link_id = question.get("linkId", "")
        if not link_id.startswith("physactivity"):
            continue
        answers = question.get("answer", [])
        existing_codes = {
            a["valueCoding"]["code"]
            for a in answers
            if a.get("valueCoding", {}).get("code")
        }
        for answer in list(answers):
            value_string = answer.get("valueString")
            if not value_string:
                continue
            code = lookup_code(link_id, value_string)
            if not code or code in existing_codes:
                continue
            answers.append({
                "valueCoding": {
                    "code": code,
                    "system": CODING_SYSTEM,
                    "text": value_string,
                }
            })
            existing_codes.add(code)
    return doc


def upgrade():
    conn = op.get_bind()

    result = conn.execute(sa.text("""
        SELECT id, document
        FROM questionnaire_responses
        WHERE document->'questionnaire'->>'reference' ILIKE '%physactivity'
    """))
    rows = result.fetchall()

    for row in rows:
        doc_id = row["id"]
        document = row["document"]

        if not document:
            continue

        updated_document = update_physactivity_codes(document)

        if updated_document != document:
            conn.execute(
                sa.text(
                    "UPDATE questionnaire_responses SET document = :document WHERE id = :id"
                ),
                {"document": json.dumps(updated_document), "id": doc_id},
            )
            print("Updated QNR: ", doc_id)


def downgrade():
    pass
