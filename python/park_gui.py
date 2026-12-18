"""Оконный интерфейс к существующим операциям парка."""
import argparse
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from park import admit, change_status, connect, initialize, summarize

SAMPLE_TIME = "1750000000"
STATUSES = {
    "Открыт": "OPEN",
    "Закрыт": "CLOSED",
    "На обслуживании": "MAINTENANCE",
}
DECISIONS = {
    "ADMITTED": "Допуск разрешён",
    "HEIGHT_TOO_LOW": "Отказ: рост ниже порога",
    "INVALID_TICKET": "Отказ: билет недействителен",
    "NOT_OPEN": "Отказ: аттракцион закрыт или на обслуживании",
    "NOT_QUALIFIED": "Отказ: у оператора нет действующей квалификации",
}


def open_database(path):
    try:
        path.touch(exist_ok=False)
    except FileExistsError:
        return connect(path)
    try:
        db = connect(path)
        try:
            initialize(db)
        except Exception:
            db.close()
            raise
        return db
    except Exception:
        path.unlink()
        raise


def build_window(window, db, path):
    window.title("Парк развлечений")
    window.geometry("760x530")
    window.minsize(630, 490)
    style = ttk.Style(window)
    style.configure("Title.TLabel", font=("TkDefaultFont", 20, "bold"))
    style.configure("Result.TLabel", font=("TkDefaultFont", 12, "bold"))

    outer = ttk.Frame(window, padding=22)
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text="Парк развлечений", style="Title.TLabel").pack(anchor="w")
    ttk.Label(outer, text=f"База SQLite: {path.name}").pack(anchor="w", pady=(3, 14))

    tabs = ttk.Notebook(outer)
    tabs.pack(fill="both", expand=True)
    attractions = {
        f"{name} · № {ride_id}": ride_id
        for ride_id, name in db.execute("SELECT id, name FROM attraction ORDER BY id")
    }
    operators = {
        f"{name} · № {operator_id}": operator_id
        for operator_id, name in db.execute("SELECT id, name FROM operator ORDER BY id")
    }
    status_labels = {code: name for name, code in STATUSES.items()}

    def form(title):
        pane = ttk.Frame(tabs, padding=18)
        tabs.add(pane, text=title)
        pane.columnconfigure(1, weight=1)
        return pane

    def field(pane, row, name, default="", choices=None):
        value = tk.StringVar(pane, value=default)
        ttk.Label(pane, text=name).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=4)
        if choices is None:
            widget = ttk.Entry(pane, textvariable=value)
        else:
            widget = ttk.Combobox(pane, textvariable=value, values=list(choices), state="readonly")
        widget.grid(row=row, column=1, sticky="ew", pady=4)
        return value

    def select(pane, row, label, options):
        return field(pane, row, label, next(iter(options), ""), options)

    def action(pane, row, label, operation):
        result = tk.StringVar(pane)

        def run():
            try:
                result.set(operation())
            except (ValueError, KeyError, sqlite3.Error, RuntimeError) as error:
                result.set(f"Ошибка: {error}")

        ttk.Button(pane, text=label, command=run).grid(row=row, column=0, columnspan=2, sticky="w", pady=(12, 8))
        ttk.Label(pane, textvariable=result, style="Result.TLabel", wraplength=540).grid(
            row=row + 1, column=0, columnspan=2, sticky="w"
        )

    next_request = db.execute("SELECT COALESCE(MAX(rowid), 0) + 1 FROM admission_log").fetchone()[0]
    admission = form("Проверка допуска")
    request = field(admission, 0, "Номер обращения", f"gui-{next_request}")
    admission_ride = select(admission, 1, "Аттракцион", attractions)
    operator = select(admission, 2, "Оператор", operators)
    ticket = field(admission, 3, "Код билета", "OK")
    height = field(admission, 4, "Рост, см", "120")
    admission_time = field(admission, 5, "Время обращения, Unix", SAMPLE_TIME)

    def check_admission():
        nonlocal next_request
        decision = admit(
            db, request.get().strip(), attractions[admission_ride.get()],
            operators[operator.get()], ticket.get().strip(), int(height.get()), int(admission_time.get()),
        )
        number = request.get()
        next_request += 1
        request.set(f"gui-{next_request}")
        return f"{number} · {DECISIONS[decision]} ({decision})"

    action(admission, 6, "Проверить допуск", check_admission)

    status = form("Статус аттракциона")
    status_ride = select(status, 0, "Аттракцион", attractions)
    current = tk.StringVar(status)
    ttk.Label(status, textvariable=current).grid(row=1, column=1, sticky="w", pady=4)
    new_status = field(status, 2, "Новый статус", "На обслуживании", STATUSES)
    status_time = field(status, 3, "Время изменения, Unix", SAMPLE_TIME)

    def refresh_status(*_):
        if not status_ride.get():
            return
        ride = attractions[status_ride.get()]
        code = db.execute("SELECT status FROM attraction WHERE id=?", (ride,)).fetchone()[0]
        current.set(f"Текущий статус: {status_labels[code]}")

    status_ride.trace_add("write", refresh_status)
    refresh_status()

    def update_status():
        changed = change_status(db, attractions[status_ride.get()], STATUSES[new_status.get()], int(status_time.get()))
        refresh_status()
        return "Статус сохранён" if changed else "Этот статус уже установлен"

    action(status, 4, "Сохранить статус", update_status)

    report = form("Сводка")
    report_ride = select(report, 0, "Аттракцион", attractions)
    start = field(report, 1, "Начало периода, Unix", "1749999999")
    end = field(report, 2, "Конец периода, Unix", "1750000003")

    def get_summary():
        totals = summarize(db, attractions[report_ride.get()], int(start.get()), int(end.get()))
        return f"Допуски: {totals['ADMITTED']}    Отказы: {totals['REFUSED']}"

    action(report, 3, "Показать сводку", get_summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?", type=Path, default=Path("park-gui.db"))
    args = parser.parse_args()
    window = tk.Tk()
    db = None
    try:
        db = open_database(args.database)
        build_window(window, db, args.database)
        window.mainloop()
    except (OSError, sqlite3.Error) as error:
        messagebox.showerror("Ошибка базы данных", str(error), parent=window)
    finally:
        if db is not None:
            db.close()


if __name__ == "__main__":
    main()
