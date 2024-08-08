from flask import Flask, request, redirect, url_for, render_template, session, jsonify, flash, Response, stream_with_context
import json
import os
from werkzeug.security import generate_password_hash, check_password_hash
import time
import requests
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import cv2

app = Flask(__name__)
app.secret_key = 'bangyikhanSK'

def load_config():
    if os.path.exists('camera_status.json'):
        with open('camera_status.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            # Ensure each entry has 'status', 'left', and 'top'
            for key, value in data.items():
                if not isinstance(value, dict):
                    data[key] = {'status': value, 'left': '0px', 'top': '-100px'}
            return data
    return {}

def load_users():
    if os.path.exists('users.json'):
        with open('users.json', 'r') as f:
            return json.load(f)
    return []

def load_conf():
    if os.path.exists('camera_config.json'):
        with open('camera_config.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

# Save user data to JSON file
def save_users(users):
    with open('users.json', 'w') as f:
        json.dump(users, f, indent=4)

# Save camera configurations to a JSON file
def save_config(config):
    with open('camera_config.json', 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=4, ensure_ascii=False)

def save_data(data):
    with open('camera_status.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

@app.route('/update', methods=['POST'])
def update():
    if 'username' not in session:
        return redirect(url_for('login'))
    data = request.json
    existing_data = load_config()
    for key, value in data.items():
        if key not in existing_data:
            # Add default position if new
            value.setdefault('left', '0px')
            value.setdefault('top', '0px')
        if key in existing_data:
            # Only update fields other than 'rtsp'
            existing_data[key].update({k: v for k, v in value.items() if k != 'rtsp'})
        else:
            existing_data[key] = value
    save_data(existing_data)
    return jsonify(success=True)

@app.route('/reset', methods=['POST'])
def reset():
    if 'username' not in session:
        return redirect(url_for('login'))
    data = request.get_json()
    existing_data = load_config()
    for key, value in data.items():
        if key in existing_data:
            # Only update fields other than 'rtsp'
            existing_data[key].update({k: v for k, v in value.items() if k != 'rtsp'})
        else:
            existing_data[key] = value
    save_data(existing_data)
    return jsonify(success=True)

@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    boxes = load_config()
    users = load_users()
    config = load_conf()
    return render_template('index.html', boxes=boxes, user=users, config=config)

@app.route('/status')
def status():
    if 'username' not in session:
        return redirect(url_for('login'))
    with open('camera_status.json', 'r') as f:
        status = json.load(f)
    return jsonify(status)

@app.route('/add_camera', methods=['GET', 'POST'])
def add_camera():
    if 'username' not in session:
        return redirect(url_for('login'))
    
    config = load_conf()
    if request.method == 'POST':
        name = request.form['name']
        port = request.form['port']
        channel = request.form['channel']
        
        config.append({"name": name, "port": port, "channel": channel})
        save_config(config)
        return redirect(url_for('index'))
    return render_template('add_camera.html',config=config)

@app.route('/delete_camera', methods=['GET', 'POST'])
def delete_camera():
    if 'username' not in session:
        return redirect(url_for('login'))

    config = load_conf()

    if request.method == 'POST':
        selected_cameras = request.form.getlist('cameras')
        config = [cam for cam in config if f"{cam['name']}_{cam['port']}_{cam['channel']}" not in selected_cameras]
        save_config(config)
        return redirect(url_for('index'))

    return redirect(url_for('add_camera'))

@app.route('/submit_domain', methods=['POST'])
def submit_domain():
    text = request.form.get('text')
    if text:
        config = load_dm()
        config['domain'] = text
        save_dm(config)
        return redirect(url_for('index'))
    return "Please fill", 400

def load_dm():
    if os.path.exists('dm.json'):
        with open('dm.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

# Save configuration to JSON file
def save_dm(config):
    with open('dm.json', 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=4)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['user']
        password = request.form['pass']
        users = load_users()
        for user in users:
            if user['username'] == username :
                if check_password_hash(user['password'], password):
                    session['username'] = username
                    session['expired'] = False
                    return redirect(url_for('index'))
                else:
                    return redirect(url_for('login', _external=True, alert='Password is wrong.'))
            return redirect(url_for('login', _external=True, alert='Username is wrong.'))
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'username' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        new_username = request.form['new_username']
        new_password = request.form['new_password']
        users = load_users()
        hashed_password = generate_password_hash(new_password)

        # Update the username and password in the list
        for user in users:
            if user['username'] == session['username']:
                user['username'] = new_username
                user['password'] = hashed_password
                break
        save_users(users)

        # Update session and redirect to status page
        session['username'] = new_username
        return redirect(url_for('index'))
    
    return render_template('profile.html')

LINE_NOTIFY_TOKEN = 'SHVZXJRFSVCyILDWKkJOMcBwRZLYT60MPmPdjPt350B'

def send_line_notify(message):
    url = 'https://notify-api.line.me/api/notify'
    headers = {'Authorization': f'Bearer {LINE_NOTIFY_TOKEN}'}
    data = {'message': message}
    response = requests.post(url, headers=headers, data=data)
    if response.status_code != 200:
        print(f"Failed to send Line notification: {response.text}")


def send_weekly_report():
    print("Preparing report...")
    status = load_config()
    current_time = datetime.now().strftime('%Y-%m-%d')
    
    # Initialize variables
    chunk_size = 32
    message_chunks = []
    
    # Split status into chunks of 34 items
    items = list(status.items())
    for i in range(0, len(items), chunk_size):
        chunk = items[i:i + chunk_size]
        message = f"{current_time}\nWeekly Camera Status Report (Set {i // chunk_size + 1}):\n"
        
        for index, (key, value) in enumerate(chunk, start=i + 1):
            formatted_key = key.replace('Section', '').replace('_', ' ').replace('Channel', 'Ch')
            status_value = value['status']
            if status_value == 'Offline':
                status_value = f"🔥{status_value}"
            message += f"{index}.{formatted_key}: {status_value}\n"
        
        message_chunks.append(message)
    
    # Send each message chunk
    for message in message_chunks:
        send_line_notify(message)


def scheduled_task():
    session.pop('username', None)

scheduler = BackgroundScheduler()
# Trigger the job every Monday at midnight
scheduler.add_job(send_weekly_report, CronTrigger(day_of_week='tue', hour=16, minute=21))
scheduler.add_job(scheduled_task, CronTrigger(hour=17, minute=10))
scheduler.start()

output_files = {}

@app.route('/stream/<box_id>')
def stream(box_id):
    config = load_config()
    hls_url = config[box_id]['rtsp']
    return render_template('stream.html', hls_url=hls_url, box_id=box_id)

def generate_frames(hls_url):
    camera = cv2.VideoCapture(hls_url)
    # Desired frame interval (in seconds)
    frame_rate = 20
    frame_time = 1.0 / frame_rate

    # Desired resolution (width, height)
    desired_width = 720
    desired_height = 480

    last_frame_time = time.time()

    def generate():
        nonlocal last_frame_time
        while True:
            current_time = time.time()
            elapsed_time = current_time - last_frame_time
            
            # Capture frame only if enough time has passed
            if elapsed_time >= frame_time:
                success, frame = camera.read()
                if not success:
                    break
                
                # Resize the frame to the desired resolution
                frame = cv2.resize(frame, (desired_width, desired_height))

                ret, buffer = cv2.imencode('.jpg', frame)
                frame = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
                
                last_frame_time = current_time
            else:
                time.sleep(frame_time - elapsed_time)

    return generate()

@app.route('/video_feed/<box_id>')
def video_feed(box_id):
    config = load_config()  # Assuming this function loads your configuration
    hls_url = config.get(box_id, {}).get('rtsp', None)
    if hls_url is None:
        return "No configuration found for this box_id", 404
    return Response(generate_frames(hls_url),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == "__main__":
    from waitress import serve
    try:
        #app.run(debug=True, host='0.0.0.0', port=8088)
        serve(app, host='0.0.0.0', port=8088)  # Set use_reloader=False to avoid scheduler restart
    except ():
        scheduler.shutdown()  # Shut down the scheduler gracefully on exit
   