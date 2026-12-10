from flask import Flask, render_template, request, redirect, url_for, flash
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = 'vector_of_health_secret_key'

DB_CONFIG = {
    "dbname": "Vector_of_Health",
    "user": "postgres",
    "password": "12345",
    "host": "127.0.0.1",
    "port": "5433"
}

def get_db():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

def log_and_notify(cur, action, table, rec_id, details, id_patient=None, app_id=None, sms_text=None):
    ip = request.remote_addr or '127.0.0.1'
    cur.execute("INSERT INTO audit_log (audit, table_name, record_id, action_date, details) VALUES (%s, %s, %s, NOW(), %s)",
                (action, table, rec_id, f"[IP: {ip}] {details}"))
    if id_patient and sms_text:
        cur.execute("INSERT INTO notification (id_patient, id_appointment, type, text, status, sent_at) VALUES (%s, %s, 'SMS', %s, 'Ожидает', NOW())",
                    (id_patient, app_id, sms_text))

@app.route('/')
def index():
    conn = get_db()
    cur = conn.cursor()
    spec = request.args.get('specialty', '')

    cur.execute("SELECT DISTINCT specialty FROM doctor ORDER BY specialty")
    specialties = [r['specialty'] for r in cur.fetchall()]

    sql_doc = """
        SELECT d.id_doctor, d.full_name, d.specialty, d.cabinet, d.rating,
               COALESCE((SELECT MIN(price) FROM service s WHERE s.specialty = d.specialty), 2500) AS price
        FROM doctor d
    """
    if spec:
        cur.execute(sql_doc + " WHERE d.specialty = %s ORDER BY d.id_doctor", (spec,))
    else:
        cur.execute(sql_doc + " ORDER BY d.id_doctor")
    doctors = cur.fetchall()

    cur.execute("SELECT * FROM service ORDER BY specialty, name")
    services = cur.fetchall()

    for doc in doctors:
        cur.execute("""
            SELECT id_slot, slot_date, TO_CHAR(start_time, 'HH24:MI') AS time_str
            FROM slot WHERE id_doctor = %s AND status = 'Свободен'
              AND (slot_date > CURRENT_DATE OR (slot_date = CURRENT_DATE AND start_time > CURRENT_TIME))
            ORDER BY slot_date, start_time
        """, (doc['id_doctor'],))
        doc['slots'] = cur.fetchall()

    cur.execute("""
        SELECT a.id_appointment, a.status, a.payment_type, p.full_name AS patient_name, p.policy_number,
               d.full_name AS doctor_name, d.specialty, d.cabinet, s.slot_date, TO_CHAR(s.start_time, 'HH24:MI') AS start_time,
               srv.name AS service_name, srv.duration_min,
               (SELECT details FROM audit_log al WHERE al.table_name = 'appointment' AND al.record_id = a.id_appointment
                AND al.details LIKE '%%Заключение:%%' ORDER BY al.action_date DESC LIMIT 1) AS doctor_notes
        FROM appointment a
        JOIN patient p ON a.id_patient = p.id_patient
        JOIN doctor d ON a.id_doctor = d.id_doctor
        LEFT JOIN slot s ON a.id_slot = s.id_slot
        LEFT JOIN service srv ON a.id_service = srv.id_service
        ORDER BY a.id_appointment DESC
    """)
    appointments = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('index.html', doctors=doctors, services=services, appointments=appointments, specialties=specialties, spec_filter=spec)

@app.route('/book', methods=['POST'])
def book():
    conn = get_db()
    cur = conn.cursor()

    if not request.form.get('consent_agreed'):
        flash('❌ Необходимо дать согласие на обработку персональных данных.')
        return redirect(url_for('index'))

    name = request.form.get('patient_name', '').strip()
    bdate = request.form.get('birth_date')
    phone = request.form.get('patient_phone', '').strip()
    email = request.form.get('patient_email', '').strip() or None
    pol_type = request.form.get('policy_type') or None
    pol_num = request.form.get('policy_number', '').strip() or None
    pay_type = request.form.get('payment_type', 'Платно')
    doc_id = request.form.get('id_doctor')
    srv_id = request.form.get('id_service') or None
    slot_id = request.form.get('id_slot')
    c_date = request.form.get('booking_date')
    c_time = request.form.get('booking_time')

    dur = 30
    if srv_id:
        cur.execute("SELECT duration_min FROM service WHERE id_service = %s", (srv_id,))
        r = cur.fetchone()
        if r and r['duration_min']: dur = r['duration_min']

    if slot_id:
        cur.execute("SELECT slot_date, start_time, status FROM slot WHERE id_slot = %s", (slot_id,))
        sr = cur.fetchone()
        if not sr or sr['status'] != 'Свободен':
            flash('❌ Слот уже занят (Правило Б3).')
            return redirect(url_for('index'))
        t_date, t_start = sr['slot_date'], sr['start_time']
    else:
        if not c_date or not c_time:
            flash('❌ Укажите дату и время.')
            return redirect(url_for('index'))
        t_date = datetime.strptime(c_date, '%Y-%m-%d').date()
        t_start = datetime.strptime(c_time, '%H:%M').time()

    if datetime.combine(t_date, t_start) <= datetime.now():
        flash('❌ Нельзя записаться на прошедшую дату или время (Правило Б1).')
        return redirect(url_for('index'))
    if t_start.hour < 8 or t_start.hour >= 22:
        flash('❌ Клиника работает с 08:00 до 22:00.')
        return redirect(url_for('index'))

    cur.execute("SELECT id_patient FROM patient WHERE phone = %s OR (email IS NOT NULL AND email = %s)", (phone, email))
    pat = cur.fetchone()
    if pat:
        pat_id = pat['id_patient']
        if pol_num:
            cur.execute("UPDATE patient SET policy_number = %s, policy_type = %s WHERE id_patient = %s", (pol_num, pol_type, pat_id))
    else:
        cur.execute("""
            INSERT INTO patient (full_name, birth_date, phone, email, policy_number, policy_type, registration_date)
            VALUES (%s, %s, %s, %s, %s, %s, CURRENT_DATE) RETURNING id_patient
        """, (name, bdate, phone, email, pol_num, pol_type))
        pat_id = cur.fetchone()['id_patient']

    cur.execute("SELECT COUNT(*) AS c FROM appointment a JOIN slot s ON a.id_slot = s.id_slot WHERE a.id_patient = %s AND a.id_doctor = %s AND s.slot_date = %s AND a.status != 'Отмена'", (pat_id, doc_id, t_date))
    if cur.fetchone()['c'] > 0:
        flash('❌ К одному специалисту можно записаться только 1 раз в день.')
        return redirect(url_for('index'))

    cur.execute("SELECT COUNT(*) AS c FROM appointment a JOIN slot s ON a.id_slot = s.id_slot WHERE a.id_patient = %s AND s.slot_date = %s AND s.start_time = %s AND a.status != 'Отмена'", (pat_id, t_date, t_start))
    if cur.fetchone()['c'] > 0:
        flash('❌ У вас уже есть приём на это же время.')
        return redirect(url_for('index'))

    cur.execute("INSERT INTO consent (id_patient, doc_version, signed_at, channel, status) VALUES (%s, 'v1.0', NOW(), 'Веб-сайт', 'Получено')", (pat_id,))
    cur.execute("SELECT full_name, specialty, cabinet FROM doctor WHERE id_doctor = %s", (doc_id,))
    d_info = cur.fetchone()
    cab = d_info['cabinet'] or '101'

    if not slot_id:
        cur.execute("INSERT INTO slot (id_doctor, slot_date, start_time, end_time, status, cabinet) VALUES (%s, %s, %s, (%s::time + (%s || ' minutes')::interval), 'Занят', %s) RETURNING id_slot", (doc_id, t_date, t_start, t_start, dur, cab))
        slot_id = cur.fetchone()['id_slot']
    else:
        cur.execute("UPDATE slot SET status = 'Занят' WHERE id_slot = %s", (slot_id,))

    if not srv_id:
        cur.execute("SELECT id_service FROM service WHERE specialty = %s LIMIT 1", (d_info['specialty'],))
        s_row = cur.fetchone() or (cur.execute("SELECT id_service FROM service LIMIT 1") or cur.fetchone())
        srv_id = s_row['id_service'] if s_row else None

    cur.execute("INSERT INTO appointment (id_patient, id_doctor, id_slot, id_service, payment_type, status, created_at) VALUES (%s, %s, %s, %s, %s, 'Запланирован', NOW()) RETURNING id_appointment", (pat_id, doc_id, slot_id, srv_id, pay_type))
    app_id = cur.fetchone()['id_appointment']

    log_and_notify(cur, 'INSERT', 'appointment', app_id, f"Запись №{app_id}: {name} -> {d_info['full_name']}", pat_id, app_id, f"Запись к {d_info['full_name']} на {t_date} в {str(t_start)[:5]}, каб. {cab}")
    conn.commit()
    cur.close()
    conn.close()
    flash(f'✅ Вы успешно отправили заявку №{app_id}! Пациент {name} записан к врачу ({d_info["full_name"]}).')
    return redirect(url_for('index'))

@app.route('/cancel/<int:app_id>', methods=['POST'])
def cancel(app_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT a.id_slot, a.id_patient, s.slot_date, s.start_time FROM appointment a LEFT JOIN slot s ON a.id_slot = s.id_slot WHERE a.id_appointment = %s", (app_id,))
    row = cur.fetchone()
    is_admin = 'admin' in (request.referrer or '')
    if not is_admin and row and row['slot_date'] and row['start_time']:
        if datetime.combine(row['slot_date'], row['start_time']) - datetime.now() < timedelta(hours=2):
            flash('❌ Отмена пациентом возможна не позднее чем за 2 часа до приёма.')
            return redirect(url_for('index'))
    cur.execute("UPDATE appointment SET status = 'Отмена', cancelled_at = NOW() WHERE id_appointment = %s", (app_id,))
    if row and row['id_slot']:
        cur.execute("UPDATE slot SET status = 'Свободен' WHERE id_slot = %s", (row['id_slot'],))
    log_and_notify(cur, 'UPDATE', 'appointment', app_id, f"Запись №{app_id} отменена", row['id_patient'] if row else None, app_id, f"Ваша запись №{app_id} отменена.")
    conn.commit()
    cur.close()
    conn.close()
    flash(f'Запись №{app_id} отменена.')
    return redirect(request.referrer or url_for('index'))

@app.route('/admin')
def admin():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM doctor ORDER BY id_doctor")
    doctors = cur.fetchall()
    cur.execute("SELECT d.specialty, COUNT(a.id_appointment) AS total_count FROM doctor d LEFT JOIN appointment a ON d.id_doctor = a.id_doctor GROUP BY d.specialty ORDER BY total_count DESC")
    stats = cur.fetchall()
    cur.execute("""
        SELECT a.id_appointment, a.status, a.payment_type, p.full_name AS patient_name, p.phone, p.policy_number,
               d.full_name AS doctor_name, d.specialty, s.slot_date, TO_CHAR(s.start_time, 'HH24:MI') AS start_time
        FROM appointment a JOIN patient p ON a.id_patient = p.id_patient JOIN doctor d ON a.id_doctor = d.id_doctor
        LEFT JOIN slot s ON a.id_slot = s.id_slot ORDER BY a.id_appointment DESC
    """)
    appointments = cur.fetchall()
    cur.execute("SELECT s.id_slot, s.slot_date, s.status, s.cabinet, TO_CHAR(s.start_time, 'HH24:MI') AS start_time, TO_CHAR(s.end_time, 'HH24:MI') AS end_time, d.full_name AS doctor_name FROM slot s JOIN doctor d ON s.id_doctor = d.id_doctor WHERE s.slot_date >= CURRENT_DATE ORDER BY s.slot_date, s.start_time LIMIT 20")
    slots = cur.fetchall()
    cur.execute("SELECT * FROM audit_log ORDER BY action_date DESC LIMIT 10")
    logs = cur.fetchall()
    cur.execute("SELECT n.id_notification, n.type, n.text, n.status, p.full_name AS patient_name FROM notification n JOIN patient p ON n.id_patient = p.id_patient ORDER BY n.sent_at DESC LIMIT 10")
    notifications = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('admin.html', doctors=doctors, appointments=appointments, stats=stats, slots=slots, logs=logs, notifications=notifications)

@app.route('/admin/noshow/<int:app_id>', methods=['POST'])
def noshow(app_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE appointment SET status = 'Не пришел' WHERE id_appointment = %s", (app_id,))
    log_and_notify(cur, 'UPDATE', 'appointment', app_id, f"Отмечена неявка по записи №{app_id}")
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('admin'))

@app.route('/admin/add_slot', methods=['POST'])
def add_slot():
    conn = get_db()
    cur = conn.cursor()
    doc_id, s_date, s_time, dur = request.form.get('id_doctor'), request.form.get('slot_date'), request.form.get('start_time'), int(request.form.get('duration', 30))
    if datetime.strptime(s_time, '%H:%M').hour < 8 or datetime.strptime(s_time, '%H:%M').hour >= 22:
        flash('❌ Часы работы клиники: 08:00 - 22:00.')
        return redirect(url_for('admin'))
    cur.execute("SELECT cabinet FROM doctor WHERE id_doctor = %s", (doc_id,))
    cab = cur.fetchone()['cabinet'] or '101'
    cur.execute("INSERT INTO slot (id_doctor, slot_date, start_time, end_time, status, cabinet) VALUES (%s, %s, %s, (%s::time + (%s || ' minutes')::interval), 'Свободен', %s) RETURNING id_slot", (doc_id, s_date, s_time, s_time, dur, cab))
    log_and_notify(cur, 'INSERT', 'slot', cur.fetchone()['id_slot'], f"Добавлен слот {s_date} {s_time}")
    conn.commit()
    cur.close()
    conn.close()
    flash('Слот добавлен.')
    return redirect(url_for('admin'))

@app.route('/admin/delete_slot/<int:slot_id>', methods=['POST'])
def delete_slot(slot_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT status FROM slot WHERE id_slot = %s", (slot_id,))
    s = cur.fetchone()
    if s and s['status'] != 'Свободен':
        flash('❌ Нельзя удалить занятый слот!')
    else:
        cur.execute("DELETE FROM slot WHERE id_slot = %s", (slot_id,))
        log_and_notify(cur, 'DELETE', 'slot', slot_id, f"Удалён слот №{slot_id}")
        flash('Слот удалён.')
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('admin'))

@app.route('/admin/send_notif/<int:notif_id>', methods=['POST'])
def send_notif(notif_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE notification SET status = 'Отправлено', sent_at = NOW() WHERE id_notification = %s", (notif_id,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('admin'))

@app.route('/doctor')
def doctor():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM doctor ORDER BY id_doctor")
    doctors = cur.fetchall()
    sel_id = request.args.get('doc_id', type=int) or (doctors[0]['id_doctor'] if doctors else None)
    cur.execute("""
        SELECT a.id_appointment, a.status, a.payment_type, p.full_name AS patient_name, p.birth_date, p.phone, p.policy_number,
               s.slot_date, TO_CHAR(s.start_time, 'HH24:MI') AS start_time, srv.name AS service_name,
               (SELECT details FROM audit_log al WHERE al.table_name = 'appointment' AND al.record_id = a.id_appointment
                AND al.details LIKE '%%Заключение:%%' ORDER BY al.action_date DESC LIMIT 1) AS doctor_notes
        FROM appointment a JOIN patient p ON a.id_patient = p.id_patient
        LEFT JOIN slot s ON a.id_slot = s.id_slot LEFT JOIN service srv ON a.id_service = srv.id_service
        WHERE a.id_doctor = %s ORDER BY s.slot_date DESC, s.start_time
    """, (sel_id,))
    appointments = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('doctor.html', doctors=doctors, selected_id=sel_id, appointments=appointments)

@app.route('/doctor/complete/<int:app_id>', methods=['POST'])
def complete(app_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE appointment SET status = 'Пришел' WHERE id_appointment = %s", (app_id,))
    log_and_notify(cur, 'UPDATE', 'appointment', app_id, f"Приём завершён. Заключение: {request.form.get('notes', '')}")
    conn.commit()
    cur.close()
    conn.close()
    flash(f'Приём №{app_id} завершён.')
    return redirect(request.referrer or url_for('doctor'))

if __name__ == '__main__':
    app.run(debug=True, port=5001)
