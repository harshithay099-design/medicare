import os
import sqlite3
import csv
import io
from datetime import datetime, date, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, make_response
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "medicare360.db")

app = Flask(__name__)
app.secret_key = os.environ.get("MEDICARE_SECRET_KEY", "change-this-local-demo-secret")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'Admin'
    );
    CREATE TABLE IF NOT EXISTS doctors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        specialization TEXT,
        phone TEXT,
        email TEXT
    );
    CREATE TABLE IF NOT EXISTS residents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        resident_code TEXT UNIQUE,
        full_name TEXT NOT NULL,
        age INTEGER,
        gender TEXT,
        room_number TEXT,
        phone TEXT,
        emergency_contact TEXT,
        conditions TEXT,
        doctor_id INTEGER,
        FOREIGN KEY(doctor_id) REFERENCES doctors(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS medicines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        medicine_type TEXT,
        strength TEXT,
        instructions TEXT,
        quantity INTEGER NOT NULL DEFAULT 0,
        reorder_level INTEGER NOT NULL DEFAULT 10,
        expiry_date TEXT
    );
    CREATE TABLE IF NOT EXISTS prescriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        resident_id INTEGER NOT NULL,
        doctor_id INTEGER NOT NULL,
        medicine_id INTEGER NOT NULL,
        dosage TEXT NOT NULL,
        frequency TEXT,
        instructions TEXT,
        start_date TEXT NOT NULL,
        end_date TEXT,
        active INTEGER NOT NULL DEFAULT 1,
        FOREIGN KEY(resident_id) REFERENCES residents(id) ON DELETE CASCADE,
        FOREIGN KEY(doctor_id) REFERENCES doctors(id),
        FOREIGN KEY(medicine_id) REFERENCES medicines(id)
    );
    CREATE TABLE IF NOT EXISTS schedules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        prescription_id INTEGER NOT NULL,
        scheduled_date TEXT NOT NULL,
        scheduled_time TEXT NOT NULL,
        caregiver TEXT,
        status TEXT NOT NULL DEFAULT 'Upcoming',
        administered_at TEXT,
        administered_by TEXT,
        outcome_reason TEXT,
        alert_acknowledged INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY(prescription_id) REFERENCES prescriptions(id) ON DELETE CASCADE,
        UNIQUE(prescription_id, scheduled_date, scheduled_time)
    );
    CREATE TABLE IF NOT EXISTS stock_movements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        medicine_id INTEGER NOT NULL,
        change_qty INTEGER NOT NULL,
        reason TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(medicine_id) REFERENCES medicines(id)
    );
    CREATE TABLE IF NOT EXISTS activities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """)
    user = conn.execute("SELECT id FROM users WHERE username='admin'").fetchone()
    if not user:
        conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                     ("admin", generate_password_hash("ChangeMe123!"), "Admin"))

    if conn.execute("SELECT COUNT(*) FROM doctors").fetchone()[0] == 0:
        conn.execute("INSERT INTO doctors(name,specialization,phone,email) VALUES"
                     "('Dr. Ananya Rao','Geriatric Medicine','9876501001','ananya@medicare.local'),"
                     "('Dr. Vikram Shah','Cardiology','9876501002','vikram@medicare.local')")
        conn.execute("INSERT INTO residents(resident_code,full_name,age,gender,room_number,phone,emergency_contact,conditions,doctor_id) VALUES"
                     "('MC-1001','Lakshmi Devi',78,'Female','A-102','9876502001','Ravi - 9876503001','Hypertension; Type 2 diabetes',1),"
                     "('MC-1002','Raghavendra Rao',82,'Male','B-204','9876502002','Meena - 9876503002','Cardiac follow-up',2),"
                     "('MC-1003','Mary Joseph',74,'Female','A-108','9876502003','Peter - 9876503003','Arthritis',1)")
        conn.execute("INSERT INTO medicines(name,medicine_type,strength,instructions,quantity,reorder_level,expiry_date) VALUES"
                     "('Amlodipine','Tablet','5 mg','As prescribed',120,20,'2027-06-30'),"
                     "('Metformin','Tablet','500 mg','Take with food if prescribed',75,25,'2027-03-31'),"
                     "('Vitamin D3','Capsule','1000 IU','As prescribed',8,15,'2027-01-31'),"
                     "('Atorvastatin','Tablet','10 mg','As prescribed',60,15,'2027-08-31')")
        conn.execute("INSERT INTO prescriptions(resident_id,doctor_id,medicine_id,dosage,frequency,instructions,start_date,end_date) VALUES"
                     "(1,1,1,'1 tablet','Once daily','Follow prescriber instructions',date('now'),date('now','+90 day')),"
                     "(1,1,2,'1 tablet','Twice daily','Follow prescriber instructions',date('now'),date('now','+90 day')),"
                     "(2,2,4,'1 tablet','Once daily','Follow prescriber instructions',date('now'),date('now','+90 day')),"
                     "(3,1,3,'1 capsule','Once daily','Follow prescriber instructions',date('now'),date('now','+30 day'))")
        today = date.today().isoformat()
        times = ["08:00", "13:00", "20:00"]
        for p in conn.execute("SELECT id,frequency FROM prescriptions").fetchall():
            selected = times[:1]
            if p["frequency"] == "Twice daily":
                selected = ["08:00", "20:00"]
            for t in selected:
                conn.execute("INSERT OR IGNORE INTO schedules(prescription_id,scheduled_date,scheduled_time,caregiver,status) VALUES(?,?,?,?,?)",
                             (p["id"], today, t, "Care Team", "Upcoming"))
        conn.execute("INSERT INTO activities(message,created_at) VALUES(?,?)",
                     ("Demo data initialized", datetime.now().isoformat(timespec="seconds")))
    conn.commit()
    conn.close()


def log_activity(message):
    conn = db()
    conn.execute("INSERT INTO activities(message,created_at) VALUES(?,?)",
                 (message, datetime.now().isoformat(timespec="seconds")))
    conn.commit()
    conn.close()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def refresh_statuses():
    """Mark overdue unconfirmed doses as Missed after the configured grace period."""
    grace = int(os.environ.get("MEDICARE_GRACE_MINUTES", "30"))
    now = datetime.now()
    conn = db()
    rows = conn.execute("""
        SELECT s.id, s.scheduled_date, s.scheduled_time, r.full_name, m.name AS medicine
        FROM schedules s
        JOIN prescriptions p ON p.id=s.prescription_id
        JOIN residents r ON r.id=p.resident_id
        JOIN medicines m ON m.id=p.medicine_id
        WHERE s.status IN ('Upcoming','Due')
    """).fetchall()
    for row in rows:
        try:
            due = datetime.strptime(row["scheduled_date"] + " " + row["scheduled_time"], "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if due <= now:
            conn.execute("UPDATE schedules SET status='Due' WHERE id=? AND status='Upcoming'", (row["id"],))
            if now >= due + timedelta(minutes=grace):
                conn.execute("UPDATE schedules SET status='Missed' WHERE id=? AND status IN ('Upcoming','Due')", (row["id"],))
                conn.execute("INSERT INTO activities(message,created_at) VALUES(?,?)",
                             (f"Missed dose alert: {row['medicine']} for {row['full_name']}",
                              now.isoformat(timespec="seconds")))
    conn.commit()
    conn.close()


@app.context_processor
def inject_globals():
    return {"current_user": session.get("username"), "today": date.today().isoformat()}


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = db()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            log_activity(f"{username} signed in")
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    if session.get("username"):
        log_activity(f"{session['username']} signed out")
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    refresh_statuses()
    conn = db()
    stats = {
        "residents": conn.execute("SELECT COUNT(*) FROM residents").fetchone()[0],
        "medicines": conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0],
        "scheduled": conn.execute("SELECT COUNT(*) FROM schedules WHERE scheduled_date=?", (date.today().isoformat(),)).fetchone()[0],
        "given": conn.execute("SELECT COUNT(*) FROM schedules WHERE scheduled_date=? AND status='Given'", (date.today().isoformat(),)).fetchone()[0],
        "pending": conn.execute("SELECT COUNT(*) FROM schedules WHERE scheduled_date=? AND status IN ('Upcoming','Due')", (date.today().isoformat(),)).fetchone()[0],
        "missed": conn.execute("SELECT COUNT(*) FROM schedules WHERE scheduled_date=? AND status='Missed'", (date.today().isoformat(),)).fetchone()[0],
        "low_stock": conn.execute("SELECT COUNT(*) FROM medicines WHERE quantity<=reorder_level").fetchone()[0],
        "expiring": conn.execute("SELECT COUNT(*) FROM medicines WHERE expiry_date IS NOT NULL AND expiry_date<=date('now','+60 day')").fetchone()[0]
    }
    schedule = conn.execute("""
      SELECT s.*,r.full_name,m.name AS medicine,p.dosage
      FROM schedules s JOIN prescriptions p ON p.id=s.prescription_id
      JOIN residents r ON r.id=p.resident_id JOIN medicines m ON m.id=p.medicine_id
      WHERE s.scheduled_date=? ORDER BY s.scheduled_time LIMIT 12
    """, (date.today().isoformat(),)).fetchall()
    alerts = conn.execute("""
      SELECT s.id,s.scheduled_time,r.full_name,m.name AS medicine,s.status,s.outcome_reason
      FROM schedules s JOIN prescriptions p ON p.id=s.prescription_id
      JOIN residents r ON r.id=p.resident_id JOIN medicines m ON m.id=p.medicine_id
      WHERE s.status='Missed' ORDER BY s.scheduled_date DESC,s.scheduled_time DESC LIMIT 6
    """).fetchall()
    activities = conn.execute("SELECT * FROM activities ORDER BY id DESC LIMIT 6").fetchall()
    conn.close()
    return render_template("dashboard.html", stats=stats, schedule=schedule, alerts=alerts, activities=activities)


def list_page(table, title, rows, fields, background):
    return render_template("records.html", title=title, rows=rows, fields=fields, background=background)



@app.route("/residents")
@login_required
def residents():
    conn = db()

    rows = conn.execute("""
        SELECT r.*, d.name AS doctor_name
        FROM residents r
        LEFT JOIN doctors d ON d.id = r.doctor_id
        ORDER BY r.full_name
    """).fetchall()

    # Convert database rows into dictionaries
    rows = [dict(row) for row in rows]

    doctors = conn.execute(
        "SELECT * FROM doctors ORDER BY name"
    ).fetchall()

    conn.close()

    return render_template(
        "residents.html",
        rows=rows,
        doctors=doctors
    )



@app.route("/residents/save", methods=["POST"])
@login_required
def save_resident():
    f = request.form
    conn = db()
    values = (f.get("resident_code") or None, f["full_name"], f.get("age") or None, f.get("gender"),
              f.get("room_number"), f.get("phone"), f.get("emergency_contact"), f.get("conditions"),
              f.get("doctor_id") or None)
    rid = f.get("id")
    try:
        if rid:
            conn.execute("""UPDATE residents SET resident_code=?,full_name=?,age=?,gender=?,room_number=?,phone=?,emergency_contact=?,conditions=?,doctor_id=? WHERE id=?""", values + (rid,))
            msg = f"Resident {f['full_name']} updated"
        else:
            conn.execute("""INSERT INTO residents(resident_code,full_name,age,gender,room_number,phone,emergency_contact,conditions,doctor_id) VALUES(?,?,?,?,?,?,?,?,?)""", values)
            msg = f"Resident {f['full_name']} added"
        conn.commit()
        flash(msg, "success")
        log_activity(msg)
    except sqlite3.IntegrityError:
        flash("Resident ID must be unique.", "danger")
    finally:
        conn.close()
    return redirect(url_for("residents"))



@app.route("/doctors")
@login_required
def doctors():
    conn = db()

    rows = conn.execute("""
        SELECT
            d.*,
            COUNT(r.id) AS patient_count
        FROM doctors d
        LEFT JOIN residents r ON r.doctor_id = d.id
        GROUP BY d.id
        ORDER BY d.name
    """).fetchall()

    # Convert database rows into dictionaries
    rows = [dict(row) for row in rows]

    conn.close()

    return render_template("doctors.html", rows=rows)


@app.route("/doctors/save", methods=["POST"])
@login_required
def save_doctor():
    f=request.form; conn=db(); did=f.get("id")
    vals=(f["name"],f.get("specialization"),f.get("phone"),f.get("email"))
    if did:
        conn.execute("UPDATE doctors SET name=?,specialization=?,phone=?,email=? WHERE id=?", vals+(did,))
        msg=f"Doctor {f['name']} updated"
    else:
        conn.execute("INSERT INTO doctors(name,specialization,phone,email) VALUES(?,?,?,?)",vals)
        msg=f"Doctor {f['name']} added"
    conn.commit(); conn.close(); log_activity(msg); flash(msg,"success")
    return redirect(url_for("doctors"))



@app.route("/medicines")
@login_required
def medicines():
    conn = db()

    rows = conn.execute("""
        SELECT *
        FROM medicines
        ORDER BY name
    """).fetchall()

    # Convert database rows into dictionaries
    rows = [dict(row) for row in rows]

    conn.close()

    return render_template(
        "medicines.html",
        rows=rows
    )


@app.route("/medicines/save", methods=["POST"])
@login_required
def save_medicine():
    f=request.form; mid=f.get("id")
    vals=(f["name"],f.get("medicine_type"),f.get("strength"),f.get("instructions"),
          int(f.get("quantity") or 0),int(f.get("reorder_level") or 10),f.get("expiry_date") or None)
    conn=db()
    if mid:
        conn.execute("UPDATE medicines SET name=?,medicine_type=?,strength=?,instructions=?,quantity=?,reorder_level=?,expiry_date=? WHERE id=?",vals+(mid,))
        msg=f"Medicine {f['name']} updated"
    else:
        conn.execute("INSERT INTO medicines(name,medicine_type,strength,instructions,quantity,reorder_level,expiry_date) VALUES(?,?,?,?,?,?,?)",vals)
        msg=f"Medicine {f['name']} added"
    conn.commit(); conn.close(); log_activity(msg); flash(msg,"success")
    return redirect(url_for("medicines"))


@app.route("/prescriptions")
@login_required
def prescriptions():
    conn=db()
    rows=conn.execute("""SELECT p.*,r.full_name,d.name AS doctor_name,m.name AS medicine,m.strength
       FROM prescriptions p JOIN residents r ON r.id=p.resident_id
       JOIN doctors d ON d.id=p.doctor_id JOIN medicines m ON m.id=p.medicine_id ORDER BY p.id DESC""").fetchall()
    residents=conn.execute("SELECT * FROM residents ORDER BY full_name").fetchall()
    doctors=conn.execute("SELECT * FROM doctors ORDER BY name").fetchall()
    medicines=conn.execute("SELECT * FROM medicines ORDER BY name").fetchall()
    conn.close()
    return render_template("prescriptions.html",rows=rows,residents=residents,doctors=doctors,medicines=medicines)


@app.route("/prescriptions/save", methods=["POST"])
@login_required
def save_prescription():
    f=request.form
    conn=db()
    conn.execute("""INSERT INTO prescriptions(resident_id,doctor_id,medicine_id,dosage,frequency,instructions,start_date,end_date,active)
       VALUES(?,?,?,?,?,?,?,?,1)""",(f["resident_id"],f["doctor_id"],f["medicine_id"],f["dosage"],f.get("frequency"),
       f.get("instructions"),f["start_date"],f.get("end_date") or None))
    pid=conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    # Create today's dose entries from selected schedule times only for the authorized prescription.
    times=f.getlist("times")
    for t in times:
        conn.execute("INSERT OR IGNORE INTO schedules(prescription_id,scheduled_date,scheduled_time,caregiver,status) VALUES(?,?,?,?,?)",
                     (pid,date.today().isoformat(),t,"Unassigned","Upcoming"))
    conn.commit(); conn.close()
    log_activity("New clinician-authorized prescription recorded")
    flash("Prescription saved and today's selected schedule created.","success")
    return redirect(url_for("prescriptions"))


@app.route("/schedule")
@login_required
def schedule():
    refresh_statuses()
    day=request.args.get("date",date.today().isoformat())
    period=request.args.get("period","All")
    conn=db()
    query="""SELECT s.*,r.full_name,r.room_number,m.name AS medicine,p.dosage,d.name AS doctor_name
      FROM schedules s JOIN prescriptions p ON p.id=s.prescription_id
      JOIN residents r ON r.id=p.resident_id JOIN medicines m ON m.id=p.medicine_id
      JOIN doctors d ON d.id=p.doctor_id WHERE s.scheduled_date=?"""
    args=[day]
    if period!="All":
        bounds={"Morning":("05:00","11:59"),"Afternoon":("12:00","16:59"),"Evening":("17:00","19:59"),"Night":("20:00","23:59")}
        if period in bounds:
            query+=" AND s.scheduled_time BETWEEN ? AND ?"; args.extend(bounds[period])
    query+=" ORDER BY s.scheduled_time,r.full_name"
    rows=conn.execute(query,args).fetchall()
    conn.close()
    return render_template("schedule.html",rows=rows,day=day,period=period)


@app.route("/schedule/generate", methods=["POST"])
@login_required
def generate_schedule():
    day=request.form.get("date") or date.today().isoformat()
    conn=db()
    prescriptions=conn.execute("SELECT id,frequency FROM prescriptions WHERE active=1 AND start_date<=? AND (end_date IS NULL OR end_date>=?)",(day,day)).fetchall()
    count=0
    for p in prescriptions:
        times={"Once daily":["08:00"],"Twice daily":["08:00","20:00"],"Three times daily":["08:00","13:00","20:00"]}.get(p["frequency"],[])
        for t in times:
            cur=conn.execute("INSERT OR IGNORE INTO schedules(prescription_id,scheduled_date,scheduled_time,caregiver,status) VALUES(?,?,?,?,?)",(p["id"],day,t,"Unassigned","Upcoming"))
            count+=cur.rowcount
    conn.commit(); conn.close(); flash(f"Generated {count} new schedule entries for {day}.","success")
    return redirect(url_for("schedule",date=day))


@app.route("/schedule/<int:sid>/action", methods=["POST"])
@login_required
def schedule_action(sid):
    action=request.form.get("action")
    reason=request.form.get("reason","").strip()
    caregiver=request.form.get("caregiver") or session.get("username","Caregiver")
    conn=db()
    row=conn.execute("SELECT s.*,m.name AS medicine,r.full_name FROM schedules s JOIN prescriptions p ON p.id=s.prescription_id JOIN medicines m ON m.id=p.medicine_id JOIN residents r ON r.id=p.resident_id WHERE s.id=?",(sid,)).fetchone()
    if not row:
        conn.close(); flash("Schedule entry not found.","danger"); return redirect(url_for("schedule"))
    if action=="given":
        conn.execute("UPDATE schedules SET status='Given',administered_at=?,administered_by=?,caregiver=?,outcome_reason=NULL WHERE id=?",
                     (datetime.now().isoformat(timespec="seconds"),caregiver,caregiver,sid))
        msg=f"{row['medicine']} recorded as given to {row['full_name']} by {caregiver}"
    elif action in ("missed","refused","hold"):
        status={"missed":"Missed","refused":"Refused","hold":"On Hold"}[action]
        conn.execute("UPDATE schedules SET status=?,outcome_reason=?,caregiver=? WHERE id=?",(status,reason,caregiver,sid))
        msg=f"{row['medicine']} for {row['full_name']} marked {status}"
    elif action=="ack":
        conn.execute("UPDATE schedules SET alert_acknowledged=1 WHERE id=?",(sid,))
        msg=f"Alert acknowledged for {row['medicine']} / {row['full_name']}"
    else:
        conn.close(); flash("Unsupported action.","danger"); return redirect(url_for("schedule"))
    conn.commit(); conn.close(); log_activity(msg); flash(msg,"success")
    return redirect(request.referrer or url_for("schedule"))


@app.route("/api/due")
@login_required
def api_due():
    refresh_statuses()
    conn=db()
    rows=conn.execute("""SELECT s.id,s.scheduled_time,s.status,r.full_name,m.name AS medicine
      FROM schedules s JOIN prescriptions p ON p.id=s.prescription_id
      JOIN residents r ON r.id=p.resident_id JOIN medicines m ON m.id=p.medicine_id
      WHERE s.scheduled_date=? AND s.status IN ('Due','Missed')
      ORDER BY s.scheduled_time""",(date.today().isoformat(),)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/inventory", methods=["GET","POST"])
@login_required
def inventory():
    if request.method=="POST":
        mid=int(request.form["medicine_id"]); qty=int(request.form["change_qty"]); reason=request.form.get("reason","Stock adjustment")
        conn=db(); conn.execute("UPDATE medicines SET quantity=MAX(0,quantity+?) WHERE id=?",(qty,mid))
        conn.execute("INSERT INTO stock_movements(medicine_id,change_qty,reason,created_at) VALUES(?,?,?,?)",(mid,qty,reason,datetime.now().isoformat(timespec="seconds")))
        conn.commit(); conn.close(); log_activity(f"Inventory adjusted by {qty} for medicine ID {mid}"); flash("Inventory updated.","success")
        return redirect(url_for("inventory"))
    conn=db()
    rows=conn.execute("SELECT * FROM medicines ORDER BY name").fetchall()
    movements=conn.execute("SELECT sm.*,m.name FROM stock_movements sm JOIN medicines m ON m.id=sm.medicine_id ORDER BY sm.id DESC LIMIT 8").fetchall()
    conn.close()
    return render_template("inventory.html",rows=rows,movements=movements)


@app.route("/reports")
@login_required
def reports():
    period=request.args.get("period","daily")
    today=date.today()
    if period=="weekly": start=(today-timedelta(days=6)).isoformat()
    elif period=="monthly": start=(today.replace(day=1)).isoformat()
    else: start=today.isoformat()
    conn=db()
    summary=conn.execute("""SELECT status,COUNT(*) AS total FROM schedules WHERE scheduled_date BETWEEN ? AND ? GROUP BY status""",(start,today.isoformat())).fetchall()
    history=conn.execute("""SELECT s.scheduled_date,s.scheduled_time,r.full_name,m.name AS medicine,p.dosage,s.status,s.administered_by,s.administered_at,s.outcome_reason
       FROM schedules s JOIN prescriptions p ON p.id=s.prescription_id JOIN residents r ON r.id=p.resident_id
       JOIN medicines m ON m.id=p.medicine_id WHERE s.scheduled_date BETWEEN ? AND ? ORDER BY s.scheduled_date DESC,s.scheduled_time DESC""",(start,today.isoformat())).fetchall()
    stock=conn.execute("SELECT * FROM medicines ORDER BY quantity ASC").fetchall()
    conn.close()
    return render_template("reports.html",period=period,summary=summary,history=history,stock=stock)


@app.route("/reports/export")
@login_required
def export_report():
    start=request.args.get("start",date.today().isoformat())
    end=request.args.get("end",date.today().isoformat())
    conn=db()
    rows=conn.execute("""SELECT s.scheduled_date,s.scheduled_time,r.full_name,m.name,p.dosage,s.status,s.administered_by,s.administered_at,s.outcome_reason
      FROM schedules s JOIN prescriptions p ON p.id=s.prescription_id JOIN residents r ON r.id=p.resident_id JOIN medicines m ON m.id=p.medicine_id
      WHERE s.scheduled_date BETWEEN ? AND ? ORDER BY s.scheduled_date,s.scheduled_time""",(start,end)).fetchall()
    conn.close()
    output=io.StringIO(); writer=csv.writer(output)
    writer.writerow(["Date","Scheduled time","Resident","Medicine","Dosage","Status","Administered by","Administered at","Reason"])
    for r in rows: writer.writerow(list(r))
    response=make_response(output.getvalue())
    response.headers["Content-Disposition"]="attachment; filename=medicare360-medication-report.csv"
    response.headers["Content-Type"]="text/csv"
    return response


@app.route("/delete/<entity>/<int:item_id>", methods=["POST"])
@login_required
def delete_record(entity,item_id):
    allowed={"resident":"residents","doctor":"doctors","medicine":"medicines"}
    if entity not in allowed:
        flash("Delete action not supported.","danger"); return redirect(url_for("dashboard"))
    conn=db()
    try:
        conn.execute(f"DELETE FROM {allowed[entity]} WHERE id=?",(item_id,))
        conn.commit(); flash(f"{entity.title()} record deleted where no linked records prevent deletion.","success")
        log_activity(f"{entity.title()} record {item_id} deleted")
    except sqlite3.IntegrityError:
        flash("This record is linked to other records and cannot be deleted. Deactivate or update linked records first.","warning")
    finally:
        conn.close()
    return redirect(request.referrer or url_for("dashboard"))


# Initialize database when the application starts on Render
init_db()

if __name__ == "__main__":
    app.run(debug=True)