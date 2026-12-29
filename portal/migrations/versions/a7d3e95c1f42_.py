"""Soft delete obsolete staff and clinician accounts

Revision ID: a7d3e95c1f42
Revises: dc51f183bbd7
Create Date: 2026-12-21 16:21:00.000000

"""
from datetime import datetime
from hashlib import sha256
import logging
import re
import time

from alembic import op
from sqlalchemy import text

from portal.models.audit import lookup_version

# revision identifiers, used by Alembic.
revision = 'a7d3e95c1f42'
down_revision = 'dc51f183bbd7'

logger = logging.getLogger("alembic")

# Accounts to delete: {users.id: sha256(lowercase, unmasked email)}
#
# IDs aren't consistent between deployments, so an account is only deleted if
# both the id and email match.  Emails are hashed to keep them out of this
# public repository.  To generate a value for comparison:
#   sha256(email.lower().encode()).hexdigest()
ACCOUNTS = {
    4530: '9de0234adb98a415fa1508275c66fd45bf367e528cad12509ea400b781db5afa',
    4901: 'fa7a2e4701e38da792151d327725523738810f630b8b981839d8463314e583fe',
    5199: '5a8dc67a92e7a2bc0eacd7c673836ac29bed7ee1c59c5b7d81ce4b5162729c3c',
    5230: '6e9f66b5b4699a59cf02519251ef958a26f0f5c14766f1364076541132e97bdb',
    5495: '09a1fdd83e4d87df3910cbdc0072111730be48846f1cfaa1abf512747bef3aae',
    5866: '93e786cf2b763bc16a8bcf04e3cb3ee3f0c3cb2f1dd34e028129c7dd1d826338',
    5868: 'f22a5adb3242b144aa8d0d0f7f9cab910db40c3a33325513f51e02e964f59e97',
    6170: 'a00ad2446fd9164b5e92b3733781ab99e9f34becc8167b62c7c2ac82e5cc2da2',
    6179: '9b20dd4ee2e17a02434bd46e97ff2c648883f861117a0381f1241f4cf4ccdda6',
    6228: 'e02ac42d5d20d57b298bc46d05e739657e0ae99a12ac6abbe30d7cafb6219f87',
    6261: 'b37359e3422dfea6bc044745c8f7fe5449021232c14277d948365ce986368a5f',
    6262: 'a596797dfeee3905ff0d68a53d733b205cd0ec067e3ed2592fcdebc07afc5aa3',
    6263: '0f442ee1962697cc8f27a5c0516495029de71f75e6e40ba4bfd5a92c03222cc9',
    6264: 'd599942d15d8560725bff98fed1622efc06e71cab1cc0dcaac877196f7a2ca2c',
    6265: 'c3a9147c9b8028a6b4e0564dbb36a6d7b2884e9798cb7773afc6fee22db4dfeb',
    6266: '07d7111fe8861635b2cf1d125b568786f7d001599ce6e95e936bae42e1b49af1',
    6358: 'a25c896f855f05a0ab084c6615c22b07e6c2e1b769a10c4380367c95ec86e23c',
    6526: 'd267b4dbbf03a1714af10b9cb32af4f8f7c13de50cfde1b4c39e4ac017beda47',
    6580: '34bffbe07f3dc264ad65e45a122b6e4b5211cb1ea8da3ced458c1d759b7088c8',
    6581: 'd018c382d6f38458633e81a28eb3375cc0ebc2b05a1a041c695267de023c6170',
    6583: 'c1247975669e437d9a5d5525bf6cb670a3084ea9809dff5550664dabb0166b67',
    6585: '7ea8aabcd1023b98163cc22c0f92e3211387ec24f9fc8fcc32f80ee327a61b77',
    6635: '9dea327f7654803a114a6d7443533c62f61bd9e187478b78f2447c5968915561',
    6692: '1a3b86dca9a03ae798bac2e444664780e16efb4d0aa472ba08908113228c449f',
    6724: '3976549127ca92c651b705e34ceb19366d46ce9682612e859d30414e03c3c688',
    6938: '408a10e12982034d6c7781dee71f99a48e93bc56dd0c1eba155e383a165597f5',
    7057: '3f512ef6d05370ae66666f4b095a9ccf7f14e88ab1d317f5fcac6bc2de7a1301',
    7209: '7d354cb1b84ce72f18b722b39af85475e58678d3e64ac14e7939ea7131816f5f',
    7597: '6527afff2aa3794657d2f2ca1a1468b765e26c50b7804e2ac3756d6476611474',
    8244: '27590add192edc7eea7f013d3bef03e87037bf03ee0dd0422532459f2b6f6f3b',
    8823: 'bb2755e541b8ee300dd4131c41e588d8c7a861e04bf4756c63b156735f6e2fa8',
    8824: '10f377de3b11567060f6fd8c0f91f0f6f1ea0797d4128b25bbffd9ac922da264',
    8825: '8b1fb340ff18e6c6417a1f4b521027af1be72b7ec61c98e845f00a57643b9976',
    9610: 'f446eab80c9df0618bafd60a191a7f7d58c144b65c4ac4a08d029f4beefbf428',
    5871: '2fe42b1e2837f82715c37a9580b3f5f5209e326a28a68498a61c37ba5b6d8ca4',
    5872: '4a62db14ed62209fba336f1b4366fb1a31a7dc0d1b016919cad056fb7af39b5d',
    5873: '017a245152bf40dea86d01f9fb8a94ad9c7c1926997dfb31128b11a92912b812',
}

DELETED_MASK = re.compile(r'^__deleted_\d+__')

# Used by downgrade to locate only the users deleted by this migration
COMMENT_SUFFIX = f"(migration {revision})"


def unmasked(email):
    """Email without the mask applied to deleted users"""
    return DELETED_MASK.sub('', email)


def accounts_to_delete(conn):
    """Returns {id: email} for active accounts matching id AND email"""
    found = {
        row[0]: (row[1], row[2]) for row in conn.execute(
            text("SELECT id, email, deleted_id FROM users WHERE id IN :ids"),
            ids=tuple(ACCOUNTS))}
    matches = {}
    for user_id, digest in ACCOUNTS.items():
        if user_id not in found:
            logger.info(f"user {user_id} not found, skipping")
            continue
        email, deleted_id = found[user_id]
        if sha256(unmasked(email).lower().encode()).hexdigest() != digest:
            logger.warning(f"user {user_id} has unexpected email, skipping")
        elif deleted_id is not None:
            logger.info(f"user {user_id} already deleted, skipping")
        else:
            matches[user_id] = email
    return matches


def upgrade():
    """Mark accounts deleted, as done by User.delete_user()"""
    conn = op.get_bind()
    accounts = accounts_to_delete(conn)
    if not accounts:
        logger.info("No accounts to delete")
        return

    ids = tuple(accounts)
    system_id = conn.execute(text(
        "SELECT id FROM users WHERE email = '__system__'")).scalar()
    if system_id is None:
        raise RuntimeError("__system__ user not found; can't continue")

    now = datetime.utcnow()
    version = lookup_version()
    prefix = f"__deleted_{int(time.time())}__"
    for user_id, email in accounts.items():
        audit_id = conn.execute(
            text(
                "INSERT INTO audit (user_id, subject_id, context, timestamp,"
                " version, comment) VALUES (:system_id, :user_id,"
                " 'account', :now, :version, :comment) RETURNING id"),
            system_id=system_id, user_id=user_id, now=now, version=version,
            comment=f"marking deleted user {user_id} {COMMENT_SUFFIX}"
        ).scalar()
        conn.execute(
            text(
                "UPDATE users SET is_active = false, email = :email,"
                " deleted_id = :audit_id WHERE id = :user_id"),
            email=prefix + unmasked(email), audit_id=audit_id,
            user_id=user_id)

    # purge any outstanding access tokens
    conn.execute(text("DELETE FROM tokens WHERE user_id IN :ids"), ids=ids)
    logger.info(f"Marked users deleted: {sorted(ids)}")


def downgrade():
    """Reactivate users deleted in upgrade, as User.reactivate_user() does

    Audit rows are retained.  Access tokens aren't restored; users simply
    need to log in again.
    """
    conn = op.get_bind()
    rows = conn.execute(
        text(
            "SELECT users.id, email FROM users"
            " JOIN audit ON audit.id = users.deleted_id"
            " WHERE users.id IN :ids AND audit.comment LIKE :pattern"),
        ids=tuple(ACCOUNTS), pattern=f"%{COMMENT_SUFFIX}").fetchall()
    for user_id, masked in rows:
        email = unmasked(masked)
        if conn.execute(
                text("SELECT 1 FROM users WHERE lower(email) = :email"),
                email=email.lower()).first():
            raise RuntimeError(
                f"Can't reactivate user {user_id}; email in use by another")
        conn.execute(
            text(
                "UPDATE users SET is_active = true, email = :email,"
                " deleted_id = NULL WHERE id = :user_id"),
            email=email, user_id=user_id)
    logger.info(f"Reactivated users: {sorted(r[0] for r in rows)}")
