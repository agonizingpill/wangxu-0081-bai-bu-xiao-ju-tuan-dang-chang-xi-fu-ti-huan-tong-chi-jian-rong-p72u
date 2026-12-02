"""Versioned fitting-sample batches: corrections, holdout comparison, supervised activation."""
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain import gower_fit
from domain.wardrobe_register import Code

VOTE_THRESHOLD = .60
ENTRY_FEATURES = ("ref", "chest_gap", "height_gap", "stretch", "palette_match",
                  "silhouette_match", "quick_fit", "accepted")


class RevisionInput(BaseModel):
    code: Code
    based_on: Code
    corrections: list[Code] = Field(min_length=1)


def entries(conn, batch):
    return conn.execute(
        "SELECT * FROM fitting_entries WHERE batch=%s ORDER BY ref", (batch,)
    ).fetchall()


def scoring(rows):
    return [{key: row[key] for key in ENTRY_FEATURES} for row in rows if not row["held_out"]]


def evaluate(rows):
    held = [row for row in rows if row["held_out"]]
    vote, _ = gower_fit.fit(scoring(rows))
    misses = sum(1 for row in held if (vote(row)[0] >= VOTE_THRESHOLD) != bool(row["accepted"]))
    return misses, len(held)


def find(conn, code, *, lock=False):
    row = conn.execute(
        "SELECT * FROM fitting_batches WHERE code=%s" + (" FOR UPDATE" if lock else ""),
        (code,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Fitting sample batch not found")
    return row


def active(conn):
    return conn.execute("SELECT * FROM fitting_batches WHERE state='active'").fetchone()


def revise(conn, data, actor):
    base = find(conn, data.based_on)
    if base["state"] != "active":
        raise DomainError(409, "Corrections must revise the sample batch currently in use")
    source = entries(conn, base["code"])
    missing = sorted(set(data.corrections) - {row["ref"] for row in source})
    if missing:
        raise DomainError(409, f"Unknown trial fitting refs: {', '.join(missing)}")
    flips = set(data.corrections)
    conn.execute(
        "INSERT INTO fitting_batches(code,based_on,created_by) VALUES (%s,%s,%s)",
        (data.code, base["code"], actor),
    )
    for row in source:
        conn.execute(
            "INSERT INTO fitting_entries(batch,ref,chest_gap,height_gap,stretch,"
            "palette_match,silhouette_match,quick_fit,accepted,held_out) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (data.code, row["ref"], row["chest_gap"], row["height_gap"], row["stretch"],
             row["palette_match"], row["silhouette_match"], row["quick_fit"],
             not row["accepted"] if row["ref"] in flips else row["accepted"], row["held_out"]),
        )
    misses, size = evaluate(entries(conn, data.code))
    conn.execute(
        "UPDATE fitting_batches SET holdout_size=%s, holdout_misjudgments=%s WHERE code=%s",
        (size, misses, data.code),
    )
    return detail(conn, data.code)


def review(conn, code, actor):
    batch = find(conn, code, lock=True)
    if batch["state"] != "draft":
        raise DomainError(409, "Only a draft sample batch awaits review")
    conn.execute(
        "UPDATE fitting_batches SET state='reviewed', reviewed_by=%s, reviewed_at=now() WHERE code=%s",
        (actor, code),
    )
    return find(conn, code)


def activate(conn, code, actor):
    current = conn.execute("SELECT * FROM fitting_batches WHERE state='active' FOR UPDATE").fetchone()
    batch = find(conn, code, lock=True)
    if batch["state"] != "reviewed":
        raise DomainError(409, "Only a reviewed sample batch can be activated")
    if batch["reviewed_by"] != actor:
        raise DomainError(403, "A supervisor activates only a sample batch they reviewed")
    if batch["based_on"] is None:
        if current is not None:
            raise DomainError(409, "The initial sample batch cannot replace the batch in use")
    elif current is None or current["code"] != batch["based_on"]:
        raise DomainError(409, "The sample batch this revision is based on is no longer in use")
    if current is not None:
        conn.execute("UPDATE fitting_batches SET state='superseded' WHERE code=%s", (current["code"],))
    conn.execute("UPDATE fitting_batches SET state='active', activated_at=now() WHERE code=%s", (code,))
    return find(conn, code)


def listing(conn):
    return conn.execute("SELECT * FROM fitting_batches ORDER BY created_at, code").fetchall()


def detail(conn, code):
    return {**find(conn, code), "entries": entries(conn, code)}
