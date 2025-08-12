import requests
import pyodbc
from datetime import datetime
from fastapi import FastAPI


CLIENT_ID = "1000.Z3O5TC87O0WTRRLTS75WPW5O8HRXLF"
CLIENT_SECRET = "9230e8422395b1e1d85e95b9c3c733c1ab90c4c651"
REFRESH_TOKEN = "1000.e9aefd6c93048ebc8a360f419d5b668d.291c15d6e5fa07527e38e3077755c866"

DB_SERVER = "192.168.1.91\\SQLEXPRESS"
DB_NAME = "etimetracklite1"
DB_USER = "sa"
DB_PASS = "P@ssw0rd"
DB_PORT = "1433"

TABLE_NAME = "ZOHO"
EMPLOYEE_IDS = ["68"]


app = FastAPI()


def get_access_token():
    token_url = "https://accounts.zoho.in/oauth/v2/token"
    payload = {
        "refresh_token": REFRESH_TOKEN,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "refresh_token"
    }
    r = requests.post(token_url, data=payload)
    token_data = r.json()
    if "access_token" not in token_data:
        return {"error": "Failed to get access token", "details": token_data}
    return token_data["access_token"]

def fetch_attendance_from_db():
    conn_str = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={DB_SERVER};DATABASE={DB_NAME};UID={DB_USER};PWD={DB_PASS};PORT={DB_PORT}"
    conn = pyodbc.connect(conn_str)
    cursor = conn.cursor()

    today = datetime.now().date()
    query = f"""
        SELECT EmployeeId, eventTime, isCheckin
        FROM {TABLE_NAME}
        WHERE CAST(eventTime AS DATE) = ?
        AND EmployeeId IN ({','.join(['?']*len(EMPLOYEE_IDS))})
        ORDER BY EmployeeId, eventTime
    """
    params = [today] + EMPLOYEE_IDS
    cursor.execute(query, params)

    records = {}
    for emp_id, event_time, is_checkin in cursor.fetchall():
        emp_id = str(emp_id)
        if emp_id not in records:
            records[emp_id] = {"checkIn": None, "checkOut": None}
        if str(is_checkin).strip().upper() in ["1", "TRUE", "IN"]:
            records[emp_id]["checkIn"] = event_time.strftime("%Y-%m-%d %H:%M:%S")
        else:
            records[emp_id]["checkOut"] = event_time.strftime("%Y-%m-%d %H:%M:%S")
    return records

def push_bulk_to_zoho(access_token, attendance_data):
    url = "https://people.zoho.in/people/api/attendance/bulkImport"
    headers = {"Authorization": f"Zoho-oauthtoken {access_token}"}

    payload = []
    for emp_id, times in attendance_data.items():
        if times["checkIn"]:
            payload.append({"empId": emp_id, "checkIn": times["checkIn"]})
        if times["checkOut"]:
            payload.append({"empId": emp_id, "checkOut": times["checkOut"]})

    if not payload:
        return {"warning": "No attendance data to send."}

    data = {
        "dateFormat": "yyyy-MM-dd HH:mm:ss",
        "data": str(payload)
    }

    r = requests.post(url, headers=headers, data=data)
    return {"status_code": r.status_code, "response": r.text}


@app.get("/sync")
def sync_attendance():
    token = get_access_token()
    if isinstance(token, dict) and "error" in token:
        return token

    attendance = fetch_attendance_from_db()
    result = push_bulk_to_zoho(token, attendance)
    return {"status": "done", "zoho_response": result}



