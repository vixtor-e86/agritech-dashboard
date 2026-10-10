# AgriTech Disease Monitoring Dashboard

> **Store & Forward IoT Architecture** for real-time crop disease detection using Raspberry Pi 4, MobileViT, and GSM/GPRS communication.

---

## Project Overview

This is the **Command Center** (Web Dashboard) component of an agricultural IoT system that detects crop diseases using AI at the edge and transmits alerts over low-bandwidth GSM networks.

### The "Store and Forward" Story

1. **The Edge (Raspberry Pi)** scans crops using a camera, runs MobileViT inference locally, and stores detections in a local SQLite database with `synced = 0`.
2. **The GSM Bridge** periodically checks for unsynced logs and transmits lightweight JSON metadata packets over GPRS/HTTP.
3. **The Dashboard (this app)** receives the data via Flask API, stores it in the master database, and displays real-time alerts to the farmer.
4. **Smart Image Upload** - High-res images stay local until explicitly requested by the farmer, saving bandwidth on 2G/3G networks.

---

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | Python 3.8+ / Flask |
| Database | SQLite3 (single `.db` file, no server needed) |
| Frontend | HTML5 / CSS3 / JavaScript with Bootstrap 5 |
| Charts | Chart.js (CDN) |
| Icons | Font Awesome 6 (CDN) |
| Hosting | localhost (`127.0.0.1:5000`) |

---

## Project Structure

```
agritech-dashboard/
│
├── app.py                          # Flask backend - API endpoints, database
├── requirements.txt                # Python dependencies
├── farm_dashboard.db               # SQLite database (auto-created)
│
├── start.bat                       # Windows: Double-click to launch
├── start.sh                        # Mac/Linux: Run in terminal
│
├── README.md                       # This file
│
├── static/
│   ├── css/
│   │   └── style.css              # Custom agricultural theme
│   ├── js/
│   │   └── dashboard.js           # Frontend logic, AJAX polling
│   └── images/
│       └── uploads/               # Received images from Pi nodes
│
└── templates/
    └── index.html                 # Main dashboard page
```

---

## Quick Start

### Prerequisites

- Python 3.8 or higher installed
- `pip` package manager

### Step 1: Install Dependencies

Open a terminal/command prompt in this folder and run:

```bash
pip install -r requirements.txt
```

This installs:
- **Flask** - Web framework
- **flask-cors** - Cross-origin support (so the Pi can send data)

### Step 2: Start the Dashboard

#### Windows:
Double-click `start.bat`

#### Mac / Linux:
```bash
./start.sh
```

Or manually:
```bash
python app.py
```

### Step 3: Open Dashboard

The script will automatically open your browser. If not, navigate to:

```
http://localhost:5000
```

---

## API Endpoints

### 1. Submit Disease Log (from Raspberry Pi)

**Endpoint:** `POST /api/disease-log`

**Content-Type:** `application/json`

**Request Body:**
```json
{
  "pi_id": "NODE_01",
  "timestamp": "2026-06-10T14:30:00Z",
  "crop_type": "Potato",
  "disease_label": "Potato_Late_Blight",
  "confidence_score": 0.85,
  "sector": "Sector 4"
}
```

**Response:**
```json
{
  "success": true,
  "id": 105,
  "synced": true,
  "message": "Log received and stored successfully"
}
```

**Python example (how your Pi sends data):**
```python
import requests
import json

data = {
    "pi_id": "NODE_01",
    "timestamp": "2026-06-10T14:30:00Z",
    "crop_type": "Potato",
    "disease_label": "Potato_Late_Blight",
    "confidence_score": 0.85,
    "sector": "Sector 4"
}

response = requests.post(
    "http://YOUR_PC_IP:5000/api/disease-log",
    json=data,
    timeout=10
)
print(response.json())
```

### 2. Get All Logs

**Endpoint:** `GET /api/logs`

**Query Parameters:**
- `limit` - Number of logs to return (default: 100)
- `pi_id` - Filter by specific Pi node (optional)

### 3. Get Dashboard Statistics

**Endpoint:** `GET /api/stats`

Returns: total scans today, alert breakdowns, active nodes, latest alert, etc.

### 4. Request Image (from Dashboard)

**Endpoint:** `POST /api/request-image`

**Body:** `{"log_id": 105}`

### 5. Check Pending Image Requests (Pi polls this)

**Endpoint:** `GET /api/pending-image-requests`

### 6. Upload Image (Pi responds to request)

**Endpoint:** `POST /api/image-upload/<request_id>`

**Content-Type:** `multipart/form-data`

**Field:** `image` (the image file)

---

## Raspberry Pi Integration Guide

### Sync Loop (runs on Pi every 2-5 minutes)

```python
import sqlite3
import requests
import json

def sync_logs():
    # Connect to local Pi database
    conn = sqlite3.connect('farm_logs.db')
    cursor = conn.cursor()
    
    # Find unsynced logs
    cursor.execute("SELECT * FROM logs WHERE synced = 0")
    unsynced = cursor.fetchall()
    
    for log in unsynced:
        payload = {
            "pi_id": log['pi_id'],
            "timestamp": log['timestamp'],
            "crop_type": log['crop_type'],
            "disease_label": log['disease_label'],
            "confidence_score": log['confidence'],
            "sector": log.get('sector', 'Sector 1')
        }
        
        try:
            response = requests.post(
                "http://YOUR_PC_IP:5000/api/disease-log",
                json=payload,
                timeout=30
            )
            if response.json().get('synced'):
                # Mark as synced locally
                cursor.execute(
                    "UPDATE logs SET synced = 1 WHERE id = ?",
                    (log['id'],)
                )
                conn.commit()
        except Exception as e:
            print(f"Sync failed: {e}")
    
    conn.close()
```

### Image Request Handler (runs on Pi)

```python
def check_image_requests():
    """Poll for image requests from the dashboard."""
    try:
        response = requests.get(
            "http://YOUR_PC_IP:5000/api/pending-image-requests",
            timeout=10
        )
        data = response.json()
        
        for request in data['pending_requests']:
            # Compress and upload the image
            image_path = f"/path/to/images/{request['capture_time']}.jpg"
            with open(image_path, 'rb') as img:
                requests.post(
                    f"http://YOUR_PC_IP:5000/api/image-upload/{request['request_id']}",
                    files={'image': img},
                    timeout=60
                )
    except Exception as e:
        print(f"Image request check failed: {e}")
```

---

## Dashboard Features

### Real-Time Monitoring
- **Auto-refresh** every 3 seconds via AJAX polling
- **Color-coded alerts:**
  - Red badge: Confidence > 70% (High risk)
  - Yellow badge: Confidence 30-69% (Needs review)
  - Green badge: Confidence < 30% (Healthy)

### Statistics Cards
- Total scans today
- High risk alerts count
- Medium risk alerts count
- Active Pi nodes

### Visualizations
- Hourly scan activity line chart
- Disease vs. Healthy distribution doughnut chart

### Data Table
- Sortable, filterable logs table
- Confidence progress bars
- One-click image request button

### System Events Feed
- Pi connection/disconnection events
- Sync completion notifications
- Disease detection alerts

### Test Mode
- Click **"Send Test Data"** to simulate Pi data without hardware

---

## Configuration

The dashboard runs on `0.0.0.0:5000`, making it accessible from any device on your local network. To allow the Raspberry Pi to connect:

1. Find your PC's local IP: `ipconfig` (Windows) or `ifconfig` (Mac/Linux)
2. Use that IP in your Pi's HTTP requests: `http://192.168.1.xxx:5000`
3. Ensure both devices are on the same network (or configure port forwarding)

---

## Troubleshooting

### Port already in use
```bash
# Find process using port 5000
# Windows:
netstat -ano | findstr :5000
taskkill /PID <PID> /F

# Mac/Linux:
lsof -i :5000
kill -9 <PID>
```

### Database issues
Delete `farm_dashboard.db` and restart - it will be recreated automatically with demo data.

### Pi can't connect to PC
1. Check firewall settings - allow Python/Flask through
2. Verify both devices are on the same network
3. Test with `curl http://YOUR_PC_IP:5000/api/stats` from the Pi

---

## For Your Project Report

> "The system utilizes an asynchronous communication pipeline. The Raspberry Pi 4 acts as an autonomous edge node, performing real-time inference and local data persistence. To overcome the bandwidth limitations of rural farming environments, a GSM-based Metadata-Sync protocol is used. This ensures that critical disease alerts are transmitted instantly as lightweight JSON packets, while heavy visual data is stored locally and transmitted only upon user request, ensuring the system remains responsive even on 2G/3G networks."

---

## License

This project is built for educational purposes.
