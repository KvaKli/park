"""Процедурный прототип учёта работы парка."""
import argparse
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SQL = Path(__file__).resolve().parents[1] / "sql"
STATUSES = {"CLOSED", "OPEN", "MAINTENANCE"}


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(db):
    db.executescript((SQL / "schema.sql").read_text(encoding="utf-8"))
    db.executescript((SQL / "seed.sql").read_text(encoding="utf-8"))


@contextmanager
def write_transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def change_status(db, ride, new, at):
    if new not in STATUSES or at <= 0:
        raise ValueError("Некорректный статус или время")
    with write_transaction(db):
        record = db.execute("SELECT status FROM attraction WHERE id=?", (ride,)).fetchone()
        if record is None:
            raise ValueError("Неизвестный аттракцион")
        old, = record
        if old == new:
            return False
        db.execute("UPDATE attraction SET status=? WHERE id=?", (new, ride))
        db.execute(
            "INSERT INTO status_event(attraction_id,changed_at,old_status,new_status)"
            " VALUES (?,?,?,?)", (ride, at, old, new),
        )
        return True


def evaluate(db, ride, operator, code, height, at, rules):
    status, minimum = rules
    if status != "OPEN":
        return "NOT_OPEN"
    qualification = db.execute(
        "SELECT valid_until FROM qualification WHERE operator_id=? AND attraction_id=?",
        (operator, ride),
    ).fetchone()
    if qualification is None or at >= qualification[0]:
        return "NOT_QUALIFIED"
    ticket = db.execute(
        "SELECT attraction_id, valid_until, status FROM ticket WHERE code=?", (code,),
    ).fetchone()
    if ticket is None or ticket[0] != ride or at >= ticket[1] or ticket[2] != "PAID":
        return "INVALID_TICKET"
    if height < minimum:
        return "HEIGHT_TOO_LOW"
    return "ADMITTED"


def admit(db, request, ride, operator, code, height, at):
    if not request.strip() or not code.strip() or not 1 <= height <= 250 or at <= 0:
        raise ValueError("Некорректные данные обращения")
    data = (ride, operator, code, height, at)
    with write_transaction(db):
        saved = db.execute(
            "SELECT attraction_id,operator_id,ticket_input,height_cm,requested_at,result"
            " FROM admission_log WHERE request_id=?", (request,),
        ).fetchone()
        if saved is not None:
            if saved[:-1] != data:
                raise ValueError("Идентификатор уже принадлежит другому обращению")
            return saved[-1]
        rules = db.execute(
            "SELECT status,min_height_cm FROM attraction WHERE id=?", (ride,),
        ).fetchone()
        person = db.execute("SELECT id FROM operator WHERE id=?", (operator,)).fetchone()
        if rules is None or person is None:
            raise ValueError("Неизвестный аттракцион или оператор")
        result = evaluate(db, *data, rules)
        accepted = None
        if result == "ADMITTED":
            updated = db.execute(
                "UPDATE ticket SET status='USED' WHERE code=? AND status='PAID'", (code,),
            )
            if updated.rowcount != 1:
                raise RuntimeError("Статус билета изменён")
            accepted = code
        db.execute(
            "INSERT INTO admission_log(request_id,attraction_id,operator_id,ticket_input,"
            "height_cm,requested_at,result,accepted_ticket) VALUES (?,?,?,?,?,?,?,?)",
            (request, *data, result, accepted),
        )
        return result


def summarize(db, ride, start, end):
    if not 0 < start < end:
        raise ValueError("Некорректный интервал")
    summary = {"ADMITTED": 0, "REFUSED": 0}
    for result, count in db.execute(
        "SELECT result,count(*) FROM admission_log"
        " WHERE attraction_id=? AND requested_at>=? AND requested_at<? GROUP BY result",
        (ride, start, end),
    ):
        summary["ADMITTED" if result == "ADMITTED" else "REFUSED"] += count
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("operation", choices=("init", "status", "admit", "summary"))
    parser.add_argument("values", nargs="*")
    args = parser.parse_args()
    db = connect(args.database)
    try:
        match args.operation:
            case "init":
                initialize(db)
            case "status":
                ride, status, at = args.values
                print(change_status(db, int(ride), status, int(at)))
            case "admit":
                request, ride, operator, code, height, at = args.values
                print(admit(db, request, int(ride), int(operator), code, int(height), int(at)))
            case "summary":
                print(summarize(db, *map(int, args.values)))
    except (ValueError, sqlite3.Error) as error:
        parser.exit(2, f"{error}\n")
    finally:
        db.close()


if __name__ == "__main__":
    main()
