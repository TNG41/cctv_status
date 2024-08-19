import cv2
import logging
from logging.handlers import RotatingFileHandler
import time
import json
import os
import requests
from datetime import datetime, timedelta

LINE_NOTIFY_TOKEN = 'SHVZXJRFSVCyILDWKkJOMcBwRZLYT60MPmPdjPt350B'
# Configure logging
log_handler = RotatingFileHandler(filename='camera_status.log', maxBytes=10 * 1024 * 1024, backupCount=10)
logging.basicConfig(filename='camera_status.log', level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s',encoding='utf-8')

os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "timeout;10000" 

def check_camera_online(rtsp_url, timeout=10):
    try:
        cap = cv2.VideoCapture(rtsp_url)
        
        if not cap.isOpened():
            cap.release()
            
            return False
            
        
        start_time = time.time()
        while True:
            ret, frame = cap.read()
            if ret:
                cap.release()
                return True
            else:
                if time.time() - start_time > timeout:
                    logging.warning(f"Timeout reached while checking camera {rtsp_url}.")
                    cap.release()
                    
                    return False
            
            time.sleep(1)
        cap.release()
        
    except Exception as e:
        logging.error(f"Error checking camera {rtsp_url}: {e}")
        return False
    
def load_config():
    if os.path.exists('camera_config.json'):
        with open('camera_config.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def load_conf():
    if os.path.exists('camera_status.json'):
        with open('camera_status.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            # Ensure each entry has 'status', 'left', and 'top'
            for key, value in data.items():
                if not isinstance(value, dict):
                    data[key] = {'status': value, 'left': '0px', 'top': '0px'}
            return data
    return {}

def send_line_notify(message):
    url = 'https://notify-api.line.me/api/notify'
    headers = {'Authorization': f'Bearer {LINE_NOTIFY_TOKEN}'}
    data = {'message': message}
    response = requests.post(url, headers=headers, data=data)
    if response.status_code != 200:
        logging.error(f"Failed to send Line notification: {response.text}")

def load_dm():
    if os.path.exists('dm.json'):
        with open('dm.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data.get("domain", {})
    return {}

def check_all_cameras():
    config = load_config()
    status = {}
    conf = load_conf()
   
    with open('camera_status.json', 'r', encoding='utf-8') as f:
        line = json.load(f)
    
    for nvr in config:
        nvr_ip = nvr["port"]
        channels = nvr["channel"] if isinstance(nvr["channel"], list) else [nvr["channel"]]
        for channel in channels:
            nvr_n = nvr["name"]
            dm = nvr["dm"]
            rtsp_url = f"rtsp://{dm}:{nvr_ip}/Streaming/channels/{channel}01"
            camera_key = f"Section_{nvr_n}_Channel_{channel}"
            print(rtsp_url)
            if check_camera_online(rtsp_url):
                camera_status = "Online"
                rtsp = rtsp_url
                # Update status to online and remove 'top' if exists
                status[camera_key] = {"status": camera_status}
                if camera_key in conf and 'top' in conf[camera_key]:
                    status[camera_key]['left'] = conf[camera_key]['left'] 
                    status[camera_key]['top'] = conf[camera_key]['top']
                    status[camera_key]['rtsp'] = rtsp
                    
                else:
                    status[camera_key]['left'] = "0px"
                    status[camera_key]['top'] = "-100px"
                    status[camera_key]['rtsp'] = rtsp

            else:
                camera_status = "Offline"
                rtsp = rtsp_url
                logging.warning(f"Camera {channel} on NVR {nvr_n} Port {nvr_ip} is offline")
                # Update status to offline, keep existing 'top' if present in conf
                status[camera_key] = {"status": camera_status}
                if camera_key in conf and 'top' in conf[camera_key]:
                    status[camera_key]['left'] = conf[camera_key]['left'] 
                    status[camera_key]['top'] = conf[camera_key]['top']
                    status[camera_key]['rtsp'] = rtsp
                    
                else:
                    status[camera_key]['left'] = "0px"
                    status[camera_key]['top'] = "-100px"
                    status[camera_key]['rtsp'] = rtsp
                    
                if line.get("notifications_enabled", True):
                    if status[camera_key]['status'] != conf[camera_key]['status']:
                        logging.warning(f"🔥Camera {channel} on NVR {nvr_n} is offline🔥")
                        #send_line_notify(f"🔥Camera {channel} on NVR {nvr_n} is offline🔥")

                    
    return status


def update_status_file():
    status = check_all_cameras()
    with open('camera_status.json', 'w', encoding='utf-8') as f:
        json.dump(status, f, indent=4, ensure_ascii=False)

def main(check_interval):
    while True:
        update_status_file()
        time.sleep(check_interval)

if __name__ == "__main__":
    interval_seconds = 600  # Set the interval time in seconds (e.g., 60 seconds)
    main(interval_seconds)
