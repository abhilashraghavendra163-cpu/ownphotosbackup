import os
import json
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'super_secret_private_key_change_me_if_you_want'

# Directories configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_ROOT = os.path.join(BASE_DIR, 'uploads')
USERS_FILE = os.path.join(BASE_DIR, 'users.json')

IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.gif', '.webp')
VIDEO_EXTENSIONS = ('.mp4', '.mov', '.avi', '.mkv', '.webm')

# Ensure base folders exist
if not os.path.exists(UPLOAD_ROOT):
    os.makedirs(UPLOAD_ROOT)

def load_users():
    if not os.path.exists(USERS_FILE):
        return {}
    with open(USERS_FILE, 'r') as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}

def save_users(users):
    with open(USERS_FILE, 'w') as f:
        json.dump(users, f, indent=4)

def ensure_user_dirs(username):
    # Creates uploads/username, uploads/username/images, and uploads/username/videos
    user_root = os.path.join(UPLOAD_ROOT, username)
    os.makedirs(os.path.join(user_root, 'images'), exist_ok=True)
    os.makedirs(os.path.join(user_root, 'videos'), exist_ok=True)

@app.route('/')
def home():
    users = load_users()
    if not users:
        return redirect(url_for('setup'))
    
    if 'username' not in session:
        return redirect(url_for('login'))
    
    return render_template('index.html', username=session['username'])

@app.route('/setup', methods=['GET', 'POST'])
def setup():
    users = load_users()
    if users:
        return redirect(url_for('login'))
        
    if request.method == 'POST':
        h_user = request.form.get('husband_username').strip().lower()
        h_pass = request.form.get('husband_password')
        
        w_user = request.form.get('wife_username').strip().lower()
        w_pass = request.form.get('wife_password')
        
        if not h_user or not h_pass or not w_user or not w_pass:
            return render_template('setup.html', error="All fields are required.")
            
        if h_user == w_user:
            return render_template('setup.html', error="Usernames must be different.")

        new_users = {
            h_user: {
                "password": generate_password_hash(h_pass),
                "role": "husband"
            },
            w_user: {
                "password": generate_password_hash(w_pass),
                "role": "wife"
            }
        }
        
        save_users(new_users)
        ensure_user_dirs(h_user)
        ensure_user_dirs(w_user)
        
        session['username'] = h_user
        return redirect(url_for('home'))
        
    return render_template('setup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    users = load_users()
    if not users:
        return redirect(url_for('setup'))
        
    if request.method == 'POST':
        username = request.form.get('username').strip().lower()
        password = request.form.get('password')
        
        if username in users and check_password_hash(users[username]['password'], password):
            session['username'] = username
            return redirect(url_for('home'))
        else:
            return render_template('login.html', error="Invalid username or password.")
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'username' not in session:
        return jsonify({"error": "Unauthorized"}), 401
        
    username = session['username']
    ensure_user_dirs(username)
    
    if 'files[]' not in request.files:
        return jsonify({"error": "No file part"}), 400
        
    files = request.files.getlist('files[]')
    uploaded_files = []
    
    for file in files:
        if file.filename == '':
            continue
            
        filename = secure_filename(file.filename)
        _, ext = os.path.splitext(filename.lower())
        
        # Decide subfolder based on file extension
        if ext in IMAGE_EXTENSIONS:
            subfolder = 'images'
        elif ext in VIDEO_EXTENSIONS:
            subfolder = 'videos'
        else:
            subfolder = 'images' # Fallback default
            
        dest_dir = os.path.join(UPLOAD_ROOT, username, subfolder)
        
        # Avoid duplicate names by appending index if file exists
        name, file_ext = os.path.splitext(filename)
        counter = 1
        unique_filename = filename
        while os.path.exists(os.path.join(dest_dir, unique_filename)):
            unique_filename = f"{name}_{counter}{file_ext}"
            counter += 1
            
        file_path = os.path.join(dest_dir, unique_filename)
        file.save(file_path)
        uploaded_files.append(os.path.join(subfolder, unique_filename))
        
    return jsonify({
        "message": "Successfully uploaded files",
        "files": uploaded_files
    })

@app.route('/api/photos')
def get_photos():
    if 'username' not in session:
        return jsonify({"error": "Unauthorized"}), 401
        
    username = session['username']
    ensure_user_dirs(username)
    
    files = []
    
    # Scan images subfolder
    images_dir = os.path.join(UPLOAD_ROOT, username, 'images')
    for f in os.listdir(images_dir):
        if f.lower().endswith(IMAGE_EXTENSIONS):
            file_path = os.path.join(images_dir, f)
            files.append({
                "filename": f,
                "type": "image",
                "url": url_for('serve_file', folder='images', filename=f),
                "mtime": os.path.getmtime(file_path)
            })
            
    # Scan videos subfolder
    videos_dir = os.path.join(UPLOAD_ROOT, username, 'videos')
    for f in os.listdir(videos_dir):
        if f.lower().endswith(VIDEO_EXTENSIONS):
            file_path = os.path.join(videos_dir, f)
            files.append({
                "filename": f,
                "type": "video",
                "url": url_for('serve_file', folder='videos', filename=f),
                "mtime": os.path.getmtime(file_path)
            })
            
    # Sort files by newest first
    files.sort(key=lambda x: x['mtime'], reverse=True)
    return jsonify(files)

@app.route('/uploads/<folder>/<filename>')
def serve_file(folder, filename):
    if 'username' not in session:
        return redirect(url_for('login'))
        
    if folder not in ['images', 'videos']:
        return "Not Found", 404
        
    user_dir = os.path.join(UPLOAD_ROOT, session['username'], folder)
    return send_from_directory(user_dir, filename)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
