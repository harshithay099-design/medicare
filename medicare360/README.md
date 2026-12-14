# MediCare 360

A local Flask + SQLite medication-management application for senior-care facilities.

## Requirements
- Python 3.10+
- VS Code (recommended)

## Run on Windows
1. Extract the project ZIP.
2. Open the `medicare360` folder in VS Code.
3. Open Terminal and run:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

4. Open http://127.0.0.1:5000

## Run on macOS / Linux
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000

## Demo login
- Username: `admin`
- Password: `ChangeMe123!`

Change the demo password before using this beyond a local demonstration.

## Included modules
- Admin login/logout
- Dashboard and daily medication overview
- Resident, doctor and medicine management (add/edit/delete)
- Prescription management
- Medication schedule and dose administration
- Due reminders, audible browser alarm and missed-dose detection
- Missed-dose acknowledgement with reason
- Inventory and low-stock / expiry monitoring
- Daily, weekly and monthly reports with CSV export

## Important safety notes
This is a demonstration foundation, not a certified clinical system. Use only clinician-authorized prescriptions. The system does not recommend doses or tell staff to repeat missed doses. Staff must follow the prescriber's instructions and facility policy. Browser alarms require the schedule page to remain open and the browser to permit audio; click **Enable sound** once after opening the schedule. For production, add HTTPS, backups, stronger deployment secrets, audit review, privacy controls, and clinical/security validation.
