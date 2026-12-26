"""Google Sheets storage, with a local JSON fallback for development.

Production: set GOOGLE_CREDS_JSON (service-account JSON) and data lives in
the Google Sheet below, one worksheet per table.

Local / Visual Studio: with no GOOGLE_CREDS_JSON set, the same functions
read/write instance/local_store.json so the app runs end to end on your
machine with no Google setup. Nothing local is committed (see .gitignore).
"""
import os
import json

# Your Google Sheet ID
SHEET_ID = os.environ.get(
    "GOOGLE_SHEET_ID", "11t9eYNmZ1mQRudTtVvrSaubzhzbH2adyLzVmbgAsELY")

HEADERS = {
    "Runners": ["id", "name", "phone", "referral", "avatar", "shoe",
                "waiver_signed"],
    "Attendance": ["id", "date", "verified", "reward_date"],
    "StravaSubmissions": ["submission_id", "runner_id", "runner_name",
                          "activity_date", "activity_time", "miles",
                          "status", "reasons", "image_hash", "image_file",
                          "uploaded_at", "ocr_text"],
}

_LOCAL_PATH = os.path.join(os.path.dirname(__file__), "instance",
                           "local_store.json")


def _use_local():
    return not os.environ.get("GOOGLE_CREDS_JSON")


def _load_local():
    if os.path.exists(_LOCAL_PATH):
        with open(_LOCAL_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {name: [headers] for name, headers in HEADERS.items()}


def _save_local(store):
    os.makedirs(os.path.dirname(_LOCAL_PATH), exist_ok=True)
    with open(_LOCAL_PATH, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2)


class _LocalSheet:
    """Minimal stand-in for a gspread worksheet backed by local JSON."""

    def __init__(self, name):
        self.name = name

    def get_all_values(self):
        store = _load_local()
        return store.get(self.name, [HEADERS.get(self.name, [])])

    def append_row(self, row_data):
        store = _load_local()
        store.setdefault(self.name, [HEADERS.get(self.name, [])])
        store[self.name].append([str(v) for v in row_data])
        _save_local(store)

    def update_cell(self, row, col, value):
        store = _load_local()
        rows = store.setdefault(self.name, [HEADERS.get(self.name, [])])
        while len(rows) < row:
            rows.append([])
        while len(rows[row - 1]) < col:
            rows[row - 1].append("")
        rows[row - 1][col - 1] = str(value)
        _save_local(store)

    def clear(self):
        store = _load_local()
        store[self.name] = []
        _save_local(store)

    def update(self, _range, rows):
        store = _load_local()
        store[self.name] = [[str(v) for v in row] for row in rows]
        _save_local(store)


def _get_client():
    import gspread
    from google.oauth2.service_account import Credentials

    creds_dict = json.loads(os.environ["GOOGLE_CREDS_JSON"])
    creds = Credentials.from_service_account_info(
        creds_dict,
        scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return gspread.authorize(creds)


def get_sheet(worksheet_name):
    """Opens a worksheet/tab, creating it (with headers) if missing."""
    if _use_local():
        return _LocalSheet(worksheet_name)
    spreadsheet = _get_client().open_by_key(SHEET_ID)
    try:
        return spreadsheet.worksheet(worksheet_name)
    except Exception:
        sheet = spreadsheet.add_worksheet(
            title=worksheet_name, rows=1000,
            cols=max(10, len(HEADERS.get(worksheet_name, []))))
        if worksheet_name in HEADERS:
            sheet.append_row(HEADERS[worksheet_name])
        return sheet


def get_all_rows(worksheet_name):
    """Returns all rows from a worksheet as a list of lists."""
    return get_sheet(worksheet_name).get_all_values()


def append_row(worksheet_name, row_data):
    """Appends a row to a worksheet."""
    get_sheet(worksheet_name).append_row(row_data)


def update_cell(worksheet_name, row, col, value):
    """Updates a single cell in a worksheet."""
    get_sheet(worksheet_name).update_cell(row, col, value)
