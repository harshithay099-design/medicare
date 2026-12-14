# MediCare 360

A local Flask + SQLite medication management web application designed for senior-care facilities to track residents, clinicians, prescriptions, scheduled doses, inventory, and administration reports.

## Features

- **Authentication & Session Protection**: Admin sign-in/sign-out backed by Werkzeug password hashing.
- **Dashboard Overview**: Live daily summary cards (residents, medicine catalogue, scheduled, administered, pending, missed, low-stock, expiring soon), today's medication schedule, missed-dose alerts, and recent activity feed.
- **Resident & Doctor Directories**: Add, edit, search, and manage resident profiles and assigned clinicians.
- **Medicine Catalogue & Inventory Control**: Maintain medicine details, reorder thresholds, expiry dates, and stock adjustments with movement history.
- **Prescription Management**: Record clinician-authorized prescriptions and generate today's scheduled dose entries.
- **Medication Schedule & Alerts**: Filter schedules by date and time period (`Morning`, `Afternoon`, `Evening`, `Night`), generate daily schedules, record dose outcomes (`Given`, `Refused`, `Missed`, `Acknowledge`), and receive periodic due/missed browser reminders and optional audio alerts (`/api/due`).
- **Reports & CSV Export**: View daily, weekly, and monthly administration summaries, inventory snapshots, and export records to CSV.

## Technologies Used

- **Backend**: Python 3.10+, Flask 3.1.0, SQLite (`sqlite3`), Werkzeug
- **Frontend**: HTML5 (Jinja2 templates), CSS3, Bootstrap 5.3.3 (CDN), Google Fonts (`Inter`), Vanilla JavaScript

## Project Structure

```text
medicare360_project/
├── .gitignore
├── README.md
└── medicare360/
    ├── app.py                 # Flask application, routes, and SQLite schema/seed
    ├── README.md              # App-level quickstart notes
    ├── requirements.txt       # Python dependencies
    ├── static/
    │   ├── css/
    │   │   └── style.css      # Application styles
    │   └── js/
    │       ├── app.js         # Table search & form reset helpers
    │       └── alarms.js      # Due/missed dose polling & browser audio alerts
    └── templates/
        ├── base.html
        ├── dashboard.html
        ├── doctors.html
        ├── inventory.html
        ├── login.html
        ├── medicines.html
        ├── prescriptions.html
        ├── reports.html
        ├── residents.html
        └── schedule.html
```

## Getting Started

### Prerequisites

- Python 3.10 or higher

### Installation & Running Locally

#### Windows (PowerShell / Command Prompt)

```powershell
cd medicare360
python -m venv ..\venv
..\venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

#### macOS / Linux

```bash
cd medicare360
python3 -m venv ../venv
source ../venv/bin/activate
pip install -r requirements.txt
python app.py
```

Once running, open `http://127.0.0.1:5000` in your browser.

### Environment Variables (Optional)

- `MEDICARE_SECRET_KEY`: Flask session secret key (defaults to a local demo placeholder; always set a strong secret key outside local demos).
- `MEDICARE_GRACE_MINUTES`: Minutes after a scheduled time before an unconfirmed dose is marked `Missed` (defaults to `30`).

### Demo Credentials

On first startup, `init_db()` creates `medicare360/medicare360.db` and seeds sample records along with a demo administrator account:

- **Username**: `admin`
- **Password**: `ChangeMe123!`

> **Security & Clinical Notice**: Change the default demo password and configure `MEDICARE_SECRET_KEY` before using this application beyond a local demonstration. This project is a demonstration foundation and not a certified clinical system.
