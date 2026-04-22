import sqlite3
import os
import uuid
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

def get_db():
    conn = sqlite3.connect("platform.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT UNIQUE, password TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS institutions (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, name TEXT, invite_code TEXT UNIQUE)")
        conn.execute("CREATE TABLE IF NOT EXISTS members (inst_id INTEGER, user_id INTEGER, role TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS subjects (id INTEGER PRIMARY KEY AUTOINCREMENT, inst_id INTEGER, name TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id INTEGER, name TEXT, path TEXT, uploader_name TEXT)")
    print("Database Initialized!")

init_db()

# --- АВТОРИЗАЦІЯ ---
@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    db = get_db()
    try:
        cur = db.execute("INSERT INTO users (login, password) VALUES (?, ?)", (data['login'], data['password']))
        db.commit()
        user = db.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(dict(user))
    except sqlite3.IntegrityError:
        return jsonify({"error": "Цей логін вже зайнятий"}), 400

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE login = ?", (data['login'],)).fetchone()
    if user and user['password'] == data['password']:
        return jsonify(dict(user))
    return jsonify({"error": "Невірний логін або пароль"}), 401

# --- ІНСТИТУЦІЇ ---
@app.route('/api/institutions', methods=['GET', 'POST', 'DELETE'])
def institutions():
    db = get_db()
    if request.method == 'POST':
        data = request.json
        code = str(uuid.uuid4())[:6].upper()
        cur = db.execute("INSERT INTO institutions (owner_id, name, invite_code) VALUES (?, ?, ?)", (data['user_id'], data['name'], code))
        db.execute("INSERT INTO members (inst_id, user_id, role) VALUES (?, ?, 'owner')", (cur.lastrowid, data['user_id']))
        db.commit()
        return jsonify({"status": "ok"})
    
    if request.method == 'DELETE':
        inst_id = request.args.get("id")
        db.execute("DELETE FROM institutions WHERE id = ?", (inst_id,))
        db.execute("DELETE FROM members WHERE inst_id = ?", (inst_id,))
        db.commit()
        return jsonify({"status": "deleted"})

    uid = request.args.get('user_id')
    res = db.execute("SELECT i.*, m.role FROM institutions i JOIN members m ON i.id = m.inst_id WHERE m.user_id = ?", (uid,)).fetchall()
    return jsonify([dict(r) for r in res])

@app.route('/api/join', methods=['POST'])
def join():
    data = request.json
    db = get_db()
    inst = db.execute("SELECT id FROM institutions WHERE invite_code = ?", (data['code'],)).fetchone()
    if inst:
        exists = db.execute("SELECT 1 FROM members WHERE inst_id = ? AND user_id = ?", (inst['id'], data['user_id'])).fetchone()
        if not exists:
            db.execute("INSERT INTO members (inst_id, user_id, role) VALUES (?, ?, 'student')", (inst['id'], data['user_id']))
            db.commit()
        return jsonify({"status": "ok"})
    return jsonify({"error": "Код не знайдено"}), 404

# --- ПРЕДМЕТИ ---
@app.route('/api/subjects', methods=['GET', 'POST', 'DELETE'])
def subjects():
    db = get_db()
    if request.method == 'POST':
        data = request.json
        db.execute("INSERT INTO subjects (inst_id, name) VALUES (?, ?)", (data['inst_id'], data['name']))
        db.commit()
        return jsonify({"status": "ok"})
    
    if request.method == 'DELETE':
        sid = request.args.get("id")
        db.execute("DELETE FROM subjects WHERE id = ?", (sid,))
        db.execute("DELETE FROM files WHERE sub_id = ?", (sid,))
        db.commit()
        return jsonify({"status": "deleted"})

    res = db.execute("SELECT * FROM subjects WHERE inst_id = ?", (request.args.get('inst_id'),)).fetchall()
    return jsonify([dict(r) for r in res])

# --- ФАЙЛИ ---
@app.route('/api/upload', methods=['POST'])
def upload():
    sub_id = request.form.get('sub_id')
    user_name = request.form.get('user_name')
    file = request.files.get('file')
    if file:
        filename = secure_filename(file.filename)
        path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(path)
        db = get_db()
        db.execute("INSERT INTO files (sub_id, name, path, uploader_name) VALUES (?, ?, ?, ?)", (sub_id, filename, filename, user_name))
        db.commit()
        return jsonify({"status": "ok"})
    return jsonify({"error": "File missing"}), 400

@app.route('/api/download/<filename>')
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

@app.route('/api/files', methods=['GET', 'DELETE'])
def files():
    db = get_db()
    if request.method == 'DELETE':
        fid = request.args.get("id")
        f = db.execute("SELECT path FROM files WHERE id = ?", (fid,)).fetchone()
        if f:
            full_path = os.path.join(app.config['UPLOAD_FOLDER'], f['path'])
            if os.path.exists(full_path):
                os.remove(full_path)
        db.execute("DELETE FROM files WHERE id = ?", (fid,))
        db.commit()
        return jsonify({"status": "deleted"})
    
    res = db.execute("SELECT * FROM files WHERE sub_id = ?", (request.args.get('sub_id'),)).fetchall()
    return jsonify([dict(r) for r in res])

if __name__ == '__main__':
    app.run(debug=True, port=5000)