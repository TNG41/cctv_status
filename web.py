from flask import Flask, request, redirect, url_for, render_template, session, jsonify, flash, Response, stream_with_context, send_file
import json
import os
from werkzeug.security import generate_password_hash, check_password_hash
import time
import requests
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import cv2
import pandas as pd
from io import BytesIO
from PIL import Image as PilImage
from openpyxl import Workbook
from openpyxl.drawing.image import Image as OpenpyxlImage
from openpyxl.styles import Font, Alignment, NamedStyle
from openpyxl.worksheet.page import PageMargins
import qrcode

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
    # if 'username' not in session:
    #     return redirect(url_for('login'))
    boxes = load_config()
    users = load_users()
    config = load_conf()
    dm = load_dm()
    

    with open('line_noti.json', 'r', encoding='utf-8') as f:
        conf = json.load(f)
    return render_template('index.html', boxes=boxes, user=users, config=config, dm=dm, notifications_enabled=conf.get("notifications_enabled", True))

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
        dm = request.form['dm']
        channel = request.form['channel']
        dom = load_dm()
        new_var = None  # Initialize a variable to store the part before '@'

    # Loop through your existing domains and check for a match
        for full_domain in dom['domain']:
            last_at_index = full_domain.rfind('@')  # Find the last '@' in the domain
            if last_at_index != -1:  # Ensure there's at least one '@'
                domain_part = full_domain[last_at_index + 1:]  # Get the part after the last '@'
                if dm == domain_part:
                    new_var = full_domain[:last_at_index]  # Get the part before the last '@'
                    break 
        domain = f'{new_var}@{dm}'  
        config.append({"name": name, "dm": domain, "port": port, "channel": channel})
        print(dm, domain_part, new_var)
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

    return redirect(url_for('index'))

@app.route('/submit_domain', methods=['POST'])
def submit_domain():
    text = request.form.get('text')
    if text:
        config = load_dm()
        
        # Update the domain field while preserving other keys
        if 'domain' in config:
            if isinstance(config['domain'], list):
                config['domain'].append(text)
            else:
                config['domain'] = [config['domain'], text]  # Convert existing value to list and append
        else:
            config['domain'] = [text]
        
        # Save the updated configuration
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
# scheduler.add_job(send_weekly_report, CronTrigger(day_of_week='tue', hour=8, minute=00))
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

@app.route('/toggle_notifications')
def toggle_notifications():
    with open('line_noti.json', 'r', encoding='utf-8') as f:
        conf = json.load(f)

    # Toggle the notifications flag
    conf['notifications_enabled'] = not conf.get("notifications_enabled", True)

    # Save the updated configuration
    with open('line_noti.json', 'w', encoding='utf-8') as f:
        json.dump(conf, f, indent=4, ensure_ascii=False)

    return redirect(url_for('index'))

@app.route('/qrpage')
def qrpage():
    return render_template('qr.html')


@app.route('/qrgen', methods=['POST'])
def qrgen():
    file = request.files['file']
    if not file:
        return 'No file uploaded', 400

    # Read the Excel file from the specific sheet "data"
    df_data = pd.read_excel(file, sheet_name='data')

    # Create a new Excel file to save the QR codes and labels
    output = BytesIO()
    writer = pd.ExcelWriter(output, engine='openpyxl')

    df_data.to_excel(writer, index=False, sheet_name='data')
    # Initialize a new worksheet for the stickers
    wb = writer.book
    data_sheet = wb['data']

    ws = wb.create_sheet(title="Stickers")

    # Set up the layout
    for index in df_data.index:
        row_number = index + 2  # Adjust for zero-based index and header row
        data_sheet.row_dimensions[row_number].height = 60
    data_sheet.column_dimensions['A'].width = 20  # Set column F width to 20 units
    data_sheet.column_dimensions['B'].width = 10
    data_sheet.column_dimensions['C'].width = 20

    for index, row in df_data.iterrows():
        value = row[0]  # Assuming the data is in the first column (index 0)
        
        # Define the target cell positions
        target_row = index + 2  # Adjusting for header and starting from row 2
        target_value_cell = f'D{target_row}'
        target_qr_cell = f'F{target_row}'

        qr_data = str(row[0])  # C2 in data

        # Target cells in "print" sheet
       
        

        # Create and add QR code to the data sheet
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=0,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        img = qr.make_image(fill='black', back_color='white')

        # Resize image to 2x2 cm
        cm_to_pixels = lambda cm: int(cm * 37.7952755906)  # Convert cm to pixels (approx)
        qr_width_height = cm_to_pixels(2)  # 2 cm to pixels
        img = img.resize((qr_width_height, qr_width_height), PilImage.LANCZOS)

        # Save the image in a BytesIO object
        img_io = BytesIO()
        img.save(img_io, 'PNG')
        img_io.seek(0)

        # Create an image object for openpyxl
        qr_img = OpenpyxlImage(img_io)
        qr_img.width = qr_width_height
        qr_img.height = qr_width_height

        # Add the image to the data sheet
        qr_cell = f'F{index + 2}'  # Adjust for zero-based index and header row
        data_sheet.add_image(qr_img, qr_cell)


    
    cm_to_pixels = lambda cm: int(cm * 37.7952755906)  # Convert cm to pixels (approx)
    qr_width_height = cm_to_pixels(1.2)  
    # Define a function to create and insert QR codes
    def create_qr_code(data, position):
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=0,
        )
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill='black', back_color='white')
        img = img.resize((qr_width_height, qr_width_height), PilImage.LANCZOS)

        # Save the image to a BytesIO object
        img_io = BytesIO()
        img.save(img_io, 'PNG')
        img_io.seek(0)

        # Create an image object for openpyxl
        qr_img = OpenpyxlImage(img_io)
        qr_img.width = qr_width_height
        qr_img.height = qr_width_height
        ws.add_image(qr_img, position)

    # Set column widths and row heights
    column_widths = {
        'A': 0.85,  # 0.23 + 0.62
        'B': 1.62,  # 1 + 0.62
        'C': 5.19,  # 5.38 + 0.62
        'D': 4.6 + 0.62,  # 4.38 + 0.62
        'E': 7.5 + 0.62,  # 8.75 + 0.62
        'F': 3, #3.23,  # 1.13 + 0.62
        'G': 3.23, #1.62,  # 1 + 0.62
        'H': 1.62, #5.19,  # 5.38 + 0.62
        'I': 5.19, #7.05,  # 4.38 + 0.62
        'J':  4.6 + 0.62, #9.37,  # 8.75 + 0.62
        'K': 7.5 + 0.62,
        'L': 3,
    }

    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width

    margins = PageMargins(left=0.1, right=0, top=0, bottom=0, header=0, footer=0)
    ws.page_margins = margins
    # Adjust row heights based on the expected layout of stickers
 
    # Height for QR code and text

    calibri_font_bold_8 = Font(name='Calibri', size=6, bold=True)
    center_align = Alignment(horizontal='left', vertical='center')
    calibri_font_bold_10 = Font(name='Calibri', size=8, bold=True)
    number_format = NamedStyle(name='number_format', number_format = '0.00')
    p_style = NamedStyle(name="comma_style", number_format= "#,##0.00")

    # Add static text and QR codes for each data row
    for index, row in df_data.iterrows():
        
        row_offset = 1 + (index // 2) * 5  # Adjust row offset for every 2 stickers
        col_offset = 2 if index % 2 == 0 else 8  # Alternate between left and right
        for row_idx in range(1, ws.max_row + 1, 5):  # Start at the 2nd row and step by 5 rows for each new set of stickers
            ws.row_dimensions[row_idx].height = 20  # 1st row of the set
            ws.row_dimensions[row_idx + 1].height = 10  # 2nd row of the set
            ws.row_dimensions[row_idx + 2].height = 10  # 3rd row of the set
            ws.row_dimensions[row_idx + 3].height = 10  # 4th row of the set
            ws.row_dimensions[row_idx + 4].height = 12  # 5th row of the set

        # Extract data for each sticker
        product_name = row['รายการ']  # Replace with your actual column names
        product_code = row['เลขที่ทรัพย์สิน']
        price = row['จำนวนเงิน']
        manufacture_date = row['วันที่ซื้อ']
        qr_data = row['เลขที่ทรัพย์สิน']
        company = row['company']

        if len(product_name) > 28:
            product_name= product_name[:28] + '...'



        # Static labels and QR code placement
        ws.cell(row=row_offset, column=col_offset).value = product_name
        ws.cell(row=row_offset + 2, column=col_offset + 2).value = 'ราคาที่ซื้อ'
        ws.cell(row=row_offset + 3, column=col_offset + 2).value = 'วันที่ซื้อ'
        ws.cell(row=row_offset + 4, column=col_offset + 2).value = company
        ws.cell(row=row_offset + 2, column=col_offset + 4).value = 'บาท'
        
        # Data fields
        ws.cell(row=row_offset + 1, column=col_offset + 2).value = product_code
        ws.cell(row=row_offset + 2, column=col_offset + 3).value = price
        ws.cell(row=row_offset + 2, column=col_offset + 3).style = p_style
        ws.cell(row=row_offset + 3, column=col_offset + 3).style = p_style
        ws.cell(row=row_offset + 3, column=col_offset + 3).value = manufacture_date
        
        # Set fonts and alignments
        for cell in [
            ws.cell(row=row_offset + 1, column=col_offset + 2),
            ws.cell(row=row_offset + 2, column=col_offset + 2),
            ws.cell(row=row_offset + 2, column=col_offset + 3),
            ws.cell(row=row_offset + 3, column=col_offset + 2),
            ws.cell(row=row_offset + 3, column=col_offset + 3),
            ws.cell(row=row_offset + 4, column=col_offset + 2),
            ws.cell(row=row_offset + 2, column=col_offset + 4)
        ]:
            cell.font = calibri_font_bold_8
            cell.alignment = center_align
        for cell in [
            ws.cell(row=row_offset, column=col_offset),
            ws.cell(row=row_offset + 1, column=col_offset + 2)

        ]:
            cell.font = calibri_font_bold_10
            cell.alignment = Alignment(horizontal='left',vertical='center')
        for cell in [
            ws.cell(row=row_offset + 2, column=col_offset + 2),
            ws.cell(row=row_offset + 3, column=col_offset + 2),
            ws.cell(row=row_offset + 4, column=col_offset + 2)
        ]:
            cell.alignment = Alignment(horizontal='left')
            
        for cell in [
            ws.cell(row=row_offset + 2, column=col_offset + 2),
            ws.cell(row=row_offset + 3, column=col_offset + 2),
            ws.cell(row=row_offset + 4, column=col_offset + 2),
            ws.cell(row=row_offset + 2, column=col_offset + 3),
            ws.cell(row=row_offset + 3, column=col_offset + 3),
            ws.cell(row=row_offset + 2, column=col_offset + 4)
        ]:
            cell.alignment = Alignment(vertical='top')
        # Create QR code and add to the worksheet
        qr_cell_position = ws.cell(row=row_offset + 1, column=col_offset)
        create_qr_code(qr_data, qr_cell_position.coordinate)

    # Save the file to the in-memory output
    writer._save()
    output.seek(0)
    

    response = send_file(output, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', as_attachment=True, download_name='stickers.xlsx')
    response.headers['X-Success'] = 'true'
    return response

if __name__ == "__main__":
    from waitress import serve
    try:
        app.run(debug=True, host='0.0.0.0', port=8088)
        #serve(app, host='0.0.0.0', port=8088)  # Set use_reloader=False to avoid scheduler restart
    except ():
        scheduler.shutdown()  # Shut down the scheduler gracefully on exit
   