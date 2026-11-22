"""
AgriTech Disease Monitoring Dashboard
Flask Backend - Store and Forward IoT Architecture
Receives disease detection logs from Raspberry Pi via GSM/GPRS
"""

from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
from datetime import datetime, date, timedelta
import sqlite3
import os
import json

# ─── Configuration ──────────────────────────────────────────────────────────
app = Flask(__name__)
CORS(app)  # Allow cross-origin requests from the Raspberry Pi

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, 'farm_dashboard.db')
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'images', 'uploads')

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max image upload

# ─── Database Helpers ───────────────────────────────────────────────────────

def get_db():
    """Create a database connection with row factory."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize the SQLite database with required tables."""
    conn = get_db()
    cursor = conn.cursor()
    
    # Main disease logs table - stores all incoming alerts from Pi nodes
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS disease_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pi_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            crop_type TEXT NOT NULL,
            disease_label TEXT NOT NULL,
            confidence_score REAL NOT NULL,
            alert_level TEXT GENERATED ALWAYS AS (
                CASE 
                    WHEN disease_label LIKE '%Healthy%' THEN 'low'
                    WHEN disease_label = 'Uncertain' THEN 'medium'
                    WHEN confidence_score > 0.70 THEN 'high'
                    WHEN confidence_score >= 0.30 THEN 'medium'
                    ELSE 'low'
                END
            ) STORED,
            sector TEXT DEFAULT 'Sector 1',
            image_path TEXT DEFAULT NULL,
            image_requested INTEGER DEFAULT 0,
            image_status TEXT DEFAULT NULL,
            notes TEXT DEFAULT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Image requests queue - Pi polls this to know which images to upload
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS image_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            log_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            requested_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            fulfilled_at DATETIME DEFAULT NULL,
            FOREIGN KEY (log_id) REFERENCES disease_logs (id)
        )
    ''')
    
    # System events log - for tracking Pi connectivity, errors, etc.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS system_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            pi_id TEXT DEFAULT NULL,
            message TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()
    print("[DB] Database initialized successfully.")


def seed_demo_data():
    """Seed the database with realistic demo data if empty."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM disease_logs")
    count = cursor.fetchone()[0]
    
    if count == 0:
        print("[DB] Seeding demo data...")
        demo_logs = [
            ('NODE_01', '2026-06-11T06:30:00Z', 'Potato', 'Potato_Late_Blight', 0.85, 'Sector 4'),
            ('NODE_01', '2026-06-11T07:15:00Z', 'Tomato', 'Tomato_Early_Blight', 0.62, 'Sector 2'),
            ('NODE_02', '2026-06-11T08:00:00Z', 'Potato', 'Healthy', 0.08, 'Sector 1'),
            ('NODE_01', '2026-06-11T09:30:00Z', 'Potato', 'Potato_Late_Blight', 0.91, 'Sector 4'),
            ('NODE_02', '2026-06-11T10:00:00Z', 'Tomato', 'Tomato_Leaf_Mold', 0.45, 'Sector 3'),
            ('NODE_01', '2026-06-11T10:45:00Z', 'Potato', 'Potato_Early_Blight', 0.73, 'Sector 4'),
            ('NODE_02', '2026-06-11T11:20:00Z', 'Potato', 'Healthy', 0.15, 'Sector 1'),
            ('NODE_01', '2026-06-11T12:00:00Z', 'Tomato', 'Tomato_Late_Blight', 0.88, 'Sector 2'),
            ('NODE_02', '2026-06-11T12:30:00Z', 'Potato', 'Potato_Late_Blight', 0.95, 'Sector 3'),
            ('NODE_01', '2026-06-11T13:15:00Z', 'Tomato', 'Healthy', 0.22, 'Sector 2'),
        ]
        for log in demo_logs:
            cursor.execute('''
                INSERT INTO disease_logs (pi_id, timestamp, crop_type, disease_label, confidence_score, sector)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', log)
        
        # Add some system events
        events = [
            ('pi_connect', 'NODE_01', 'Node NODE_01 connected via GSM'),
            ('pi_connect', 'NODE_02', 'Node NODE_02 connected via GSM'),
            ('sync_complete', 'NODE_01', 'Batch sync: 5 logs transmitted'),
            ('sync_complete', 'NODE_02', 'Batch sync: 3 logs transmitted'),
        ]
        for evt in events:
            cursor.execute('''
                INSERT INTO system_events (event_type, pi_id, message)
                VALUES (?, ?, ?)
            ''', evt)
        
        conn.commit()
        print("[DB] Demo data seeded successfully.")
    
    conn.close()


# ─── Page Routes ────────────────────────────────────────────────────────────

@app.route('/')
def dashboard():
    """Render the main dashboard overview page."""
    return render_template('index.html', page='dashboard')


@app.route('/camera')
def camera_monitor():
    """Render the live camera stream & monitoring page."""
    return render_template('camera.html', page='camera')


@app.route('/logs')
def logs_view():
    """Render the dedicated disease logs page."""
    return render_template('logs.html', page='logs')


@app.route('/images')
def images_gallery():
    """Render the captured leaf inspection gallery page."""
    return render_template('images.html', page='images')


@app.route('/settings')
def settings_view():
    """Render the system settings & edge configuration page."""
    return render_template('settings.html', page='settings')


# ─── API Endpoints ──────────────────────────────────────────────────────────

@app.route('/api/disease-log', methods=['POST'])
def disease_log():
    """
    POST endpoint for Raspberry Pi to submit disease detection logs.
    Supports either JSON payload or multipart/form-data with image upload.
    """
    image_path = None
    if request.is_json:
        data = request.get_json() or {}
        image_path = data.get('image_path', None)
    else:
        data = request.form
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename != '':
                timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]
                clean_name = f"scan_{data.get('pi_id', 'NODE')}_{timestamp_str}.jpg"
                save_dest = os.path.join(app.config['UPLOAD_FOLDER'], clean_name)
                file.save(save_dest)
                image_path = f"images/uploads/{clean_name}"
    
    # Validate required fields
    required_fields = ['pi_id', 'timestamp', 'crop_type', 'disease_label', 'confidence_score']
    missing = [f for f in required_fields if f not in data]
    if missing:
        return jsonify({'error': f'Missing required fields: {", ".join(missing)}'}), 400
    
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO disease_logs (pi_id, timestamp, crop_type, disease_label, confidence_score, sector, image_path, image_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data['pi_id'],
            data['timestamp'],
            data['crop_type'],
            data['disease_label'],
            float(data['confidence_score']),
            data.get('sector', 'Sector 1'),
            image_path,
            'received' if image_path else None
        ))
        log_id = cursor.lastrowid
        
        # Log system event
        img_note = " with image" if image_path else ""
        cursor.execute('''
            INSERT INTO system_events (event_type, pi_id, message)
            VALUES (?, ?, ?)
        ''', ('disease_detected', data['pi_id'], 
              f"{data['disease_label']} detected on {data['crop_type']} (conf: {data['confidence_score']}){img_note}"))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'id': log_id,
            'image_url': f'/static/{image_path}' if image_path else None,
            'synced': True,
            'message': 'Log received and stored successfully'
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/logs', methods=['GET'])
def get_logs():
    """Get disease logs with support for filters (?limit, ?crop, ?alert, ?pi_id)."""
    limit = request.args.get('limit', 100, type=int)
    pi_id = request.args.get('pi_id', None)
    crop = request.args.get('crop', None)
    alert = request.args.get('alert', None)
    
    conn = get_db()
    cursor = conn.cursor()
    
    query = 'SELECT * FROM disease_logs WHERE 1=1'
    params = []
    
    if pi_id:
        query += ' AND pi_id = ?'
        params.append(pi_id)
    if crop:
        query += ' AND LOWER(crop_type) = LOWER(?)'
        params.append(crop)
    if alert:
        query += ' AND alert_level = ?'
        params.append(alert)
        
    query += ' ORDER BY timestamp DESC, id DESC LIMIT ?'
    params.append(limit)
    
    cursor.execute(query, tuple(params))
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(rows)


@app.route('/api/gallery', methods=['GET'])
def get_gallery():
    """Get all logs that have associated leaf inspection photographs."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM disease_logs 
        WHERE image_path IS NOT NULL AND image_path != '' 
        ORDER BY timestamp DESC, id DESC
    ''')
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(rows)


@app.route('/api/export-logs', methods=['GET'])
def export_logs_csv():
    """Export disease logs as a downloadable CSV report."""
    import csv
    import io
    from flask import Response
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM disease_logs ORDER BY timestamp DESC')
    rows = cursor.fetchall()
    conn.close()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Node ID', 'Timestamp', 'Crop', 'Disease Detected', 'Confidence', 'Alert Level', 'Sector', 'Image Path', 'Created At'])
    
    for r in rows:
        writer.writerow([
            r['id'], r['pi_id'], r['timestamp'], r['crop_type'],
            r['disease_label'], r['confidence_score'], r['alert_level'],
            r['sector'], r['image_path'], r['created_at']
        ])
        
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=disease_logs_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'}
    )


@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get dashboard statistics: total scans today, alert counts, latest alert, etc."""
    conn = get_db()
    cursor = conn.cursor()
    
    today = date.today().isoformat()
    
    # Total scans today
    cursor.execute("SELECT COUNT(*) FROM disease_logs WHERE date(timestamp) = ?", (today,))
    total_scans = cursor.fetchone()[0]
    
    # Latest alert
    cursor.execute('''
        SELECT id, crop_type, disease_label, timestamp, confidence_score, pi_id, sector, alert_level, image_path
        FROM disease_logs 
        ORDER BY timestamp DESC, id DESC 
        LIMIT 1
    ''')
    latest = cursor.fetchone()
    
    # Alert breakdown today
    cursor.execute('''
        SELECT alert_level, COUNT(*) as count 
        FROM disease_logs 
        WHERE date(timestamp) = ? 
        GROUP BY alert_level
    ''', (today,))
    alert_breakdown = {row['alert_level']: row['count'] for row in cursor.fetchall()}
    
    # Scans per crop type today
    cursor.execute('''
        SELECT crop_type, COUNT(*) as count 
        FROM disease_logs 
        WHERE date(timestamp) = ? 
        GROUP BY crop_type
    ''', (today,))
    crop_breakdown = {row['crop_type']: row['count'] for row in cursor.fetchall()}
    
    # Active nodes (seen in last 24 hours)
    yesterday = (datetime.now() - timedelta(hours=24)).isoformat()
    cursor.execute('''
        SELECT COUNT(DISTINCT pi_id) 
        FROM disease_logs 
        WHERE timestamp > ?
    ''', (yesterday,))
    active_nodes = cursor.fetchone()[0]
    
    # Pending image requests
    cursor.execute("SELECT COUNT(*) FROM image_requests WHERE status = 'pending'")
    pending_images = cursor.fetchone()[0]
    
    conn.close()
    
    return jsonify({
        'total_scans_today': total_scans,
        'latest_alert': dict(latest) if latest else None,
        'alert_breakdown': alert_breakdown,
        'crop_breakdown': crop_breakdown,
        'active_nodes': active_nodes,
        'pending_image_requests': pending_images,
        'server_time': datetime.now().isoformat()
    })


@app.route('/api/hourly-trend', methods=['GET'])
def hourly_trend():
    """Get hourly scan counts for the last 24 hours - for the chart."""
    conn = get_db()
    cursor = conn.cursor()
    
    # Get hourly counts for today
    cursor.execute('''
        SELECT strftime('%H', timestamp) as hour, COUNT(*) as count
        FROM disease_logs
        WHERE date(timestamp) = date('now')
        GROUP BY hour
        ORDER BY hour
    ''')
    rows = cursor.fetchall()
    conn.close()
    
    # Fill in missing hours with 0
    hourly_data = {str(i).zfill(2): 0 for i in range(24)}
    for row in rows:
        hourly_data[row['hour']] = row['count']
    
    return jsonify({
        'labels': [f"{h}:00" for h in hourly_data.keys()],
        'data': list(hourly_data.values())
    })


@app.route('/api/request-image', methods=['POST'])
def request_image():
    """
    Farmer requests an image for a specific log entry.
    The Pi will poll /api/pending-image-requests to see this.
    """
    data = request.get_json()
    log_id = data.get('log_id')
    
    if not log_id:
        return jsonify({'error': 'log_id is required'}), 400
    
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        # Check if log exists
        cursor.execute("SELECT id FROM disease_logs WHERE id = ?", (log_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Log entry not found'}), 404
        
        # Update log status
        cursor.execute('''
            UPDATE disease_logs 
            SET image_requested = 1, image_status = 'pending' 
            WHERE id = ?
        ''', (log_id,))
        
        # Create image request
        cursor.execute('''
            INSERT INTO image_requests (log_id, status)
            VALUES (?, 'pending')
        ''', (log_id,))
        request_id = cursor.lastrowid
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'request_id': request_id,
            'message': 'Image request queued. The Pi will upload it on next sync.'
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/pending-image-requests', methods=['GET'])
def pending_image_requests():
    """
    Endpoint for the Raspberry Pi to poll.
    Returns a list of image requests that need to be fulfilled.
    """
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT ir.id as request_id, ir.log_id, dl.pi_id, dl.timestamp as capture_time, 
               dl.crop_type, dl.disease_label, dl.image_status
        FROM image_requests ir
        JOIN disease_logs dl ON ir.log_id = dl.id
        WHERE ir.status = 'pending'
        ORDER BY ir.requested_at ASC
    ''')
    
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify({
        'pending_requests': rows,
        'count': len(rows)
    })


@app.route('/api/image-upload/<int:request_id>', methods=['POST'])
def upload_image(request_id):
    """
    Endpoint for the Raspberry Pi to upload a compressed image
    in response to an image request.
    
    Send as multipart/form-data with 'image' field containing the file.
    """
    if 'image' not in request.files:
        return jsonify({'error': 'No image file provided. Send as multipart/form-data with "image" field.'}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'Empty filename'}), 400
    
    try:
        # Generate filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"img_req{request_id}_{timestamp}.jpg"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Update database
        conn = get_db()
        cursor = conn.cursor()
        
        cursor.execute("SELECT log_id FROM image_requests WHERE id = ?", (request_id,))
        result = cursor.fetchone()
        
        if not result:
            conn.close()
            return jsonify({'error': 'Image request not found'}), 404
        
        log_id = result['log_id']
        relative_path = f"images/uploads/{filename}"
        
        cursor.execute('''
            UPDATE disease_logs 
            SET image_path = ?, image_status = 'received' 
            WHERE id = ?
        ''', (relative_path, log_id))
        
        cursor.execute('''
            UPDATE image_requests 
            SET status = 'fulfilled', fulfilled_at = ? 
            WHERE id = ?
        ''', (datetime.now().isoformat(), request_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Image uploaded successfully',
            'image_url': f'/static/{relative_path}',
            'log_id': log_id
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/trigger-scan', methods=['POST'])
def trigger_pi_scan():
    """
    Triggers an immediate real camera capture and MobileViT-XXS diagnosis on the Raspberry Pi
    (http://<pi_ip>:8001/scan), which stores the image on the Pi and uploads it to /api/disease-log.
    """
    import urllib.request
    import urllib.error

    pi_ip = resolve_pi_ip('192.168.137.233')
    try:
        req = urllib.request.Request(f'http://{pi_ip}:8001/scan', data=b'', method='POST')
        with urllib.request.urlopen(req, timeout=8) as resp:
            _ = json.loads(resp.read().decode('utf-8'))

        # Fetch the newly inserted log entry (with image_path) from SQLite
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM disease_logs ORDER BY id DESC LIMIT 1')
        row = cursor.fetchone()
        conn.close()
        if row:
            return jsonify({
                'success': True,
                'message': 'Real Raspberry Pi camera scan completed',
                'data': dict(row),
                'id': row['id']
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Could not reach Raspberry Pi inference service at {pi_ip}:8001 ({e})'
        }), 503

    return jsonify({'success': False, 'error': 'Scan returned no database entry'}), 500


@app.route('/api/test-data', methods=['POST'])
def generate_test_data():
    """Generate a random test log entry for dashboard demonstration."""
    import random
    
    crops = ['Potato', 'Tomato', 'Corn', 'Wheat']
    diseases = {
        'Potato': ['Potato_Late_Blight', 'Potato_Early_Blight', 'Healthy'],
        'Tomato': ['Tomato_Late_Blight', 'Tomato_Early_Blight', 'Tomato_Leaf_Mold', 'Healthy'],
        'Corn': ['Corn_Common_Rust', 'Corn_Northern_Leaf_Blight', 'Healthy'],
        'Wheat': ['Wheat_Brown_Rust', 'Wheat_Yellow_Rust', 'Healthy']
    }
    nodes = ['NODE_01', 'NODE_02', 'NODE_03']
    sectors = ['Sector 1', 'Sector 2', 'Sector 3', 'Sector 4']
    
    crop = random.choice(crops)
    disease = random.choice(diseases[crop])
    confidence = round(random.uniform(0.05, 0.98), 2) if disease != 'Healthy' else round(random.uniform(0.02, 0.25), 2)
    
    # Override confidence for healthy
    if disease == 'Healthy':
        confidence = round(random.uniform(0.02, 0.20), 2)
    
    test_log = {
        'pi_id': random.choice(nodes),
        'timestamp': datetime.now().isoformat(),
        'crop_type': crop,
        'disease_label': disease,
        'confidence_score': confidence,
        'sector': random.choice(sectors)
    }
    
    # Insert directly
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO disease_logs (pi_id, timestamp, crop_type, disease_label, confidence_score, sector)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        test_log['pi_id'], test_log['timestamp'], test_log['crop_type'],
        test_log['disease_label'], test_log['confidence_score'], test_log['sector']
    ))
    log_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    return jsonify({
        'success': True,
        'message': 'Test data generated',
        'data': test_log,
        'id': log_id
    })


@app.route('/api/system-events', methods=['GET'])
def system_events():
    """Get recent system events (Pi connections, syncs, errors)."""
    limit = request.args.get('limit', 20, type=int)
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM system_events 
        ORDER BY timestamp DESC 
        LIMIT ?
    ''', (limit,))
    
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(rows)


def resolve_pi_ip(requested_ip='192.168.137.233'):
    """Automatically resolve the Raspberry Pi IP via mDNS (agrictech.local) if DHCP changed it."""
    import socket
    try:
        mdns_ip = socket.gethostbyname('agrictech.local')
        if mdns_ip and not mdns_ip.startswith('127.'):
            return mdns_ip
    except Exception:
        pass
    return (requested_ip or '192.168.137.233').strip()


@app.route('/api/pi-status', methods=['GET'])
def pi_status():
    """Probe the Raspberry Pi camera server (port 8000) and AI client (port 8001)."""
    import urllib.request
    pi_ip = resolve_pi_ip(request.args.get('ip', '192.168.137.233'))
    result = {
        'pi_ip': pi_ip,
        'camera_online': False,
        'camera_backend': 'offline',
        'ai_online': False,
        'storage': {'pi_images_count': 0, 'pi_images_kb': 0.0, 'unsynced_count': 0},
        'config': {'confidence_threshold': 0.55, 'auto_delete_after_push': False, 'pi_id': 'NODE_01', 'sector': 'Sector 1'}
    }
    try:
        with urllib.request.urlopen(f'http://{pi_ip}:8000/status', timeout=2.5) as r1:
            c_data = json.loads(r1.read().decode('utf-8'))
            result['camera_online'] = True
            result['camera_backend'] = c_data.get('backend', 'online')
    except Exception:
        pass

    try:
        with urllib.request.urlopen(f'http://{pi_ip}:8001/status', timeout=2.5) as r2:
            a_data = json.loads(r2.read().decode('utf-8'))
            result['ai_online'] = True
            result['auto_scan'] = bool(a_data.get('auto_scan', False))
            if 'storage' in a_data:
                result['storage'] = a_data['storage']
            if 'config' in a_data:
                result['config'] = a_data['config']
            result['latest'] = a_data.get('latest', {})
    except Exception:
        pass

    return jsonify(result)


@app.route('/api/pi-auto-scan', methods=['POST'])
def pi_auto_scan_toggle():
    """Toggles 1 FPS Automatic Multi-Spectrum Leaf Detection (Green/Yellow/Brown) on the Pi."""
    import urllib.request
    body_in = request.get_json(silent=True) or {}
    pi_ip = resolve_pi_ip(body_in.get('pi_ip', '192.168.137.233'))
    payload = json.dumps(body_in).encode('utf-8')
    try:
        req = urllib.request.Request(
            f'http://{pi_ip}:8001/auto-scan',
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        return jsonify(data)
    except Exception as e:
        return jsonify({'success': False, 'error': f'Could not reach Pi auto-scan service at {pi_ip}:8001 ({e})'}), 503


@app.route('/api/pi-clear-images', methods=['POST'])
def pi_clear_images():
    """
    Instructs the Raspberry Pi to push any unsynced logs/images to this PC server
    and then delete all synced images & logs from the Pi board.
    """
    import urllib.request
    body_in = request.get_json(silent=True) or {}
    pi_ip = resolve_pi_ip(body_in.get('pi_ip', '192.168.137.233'))
    try:
        req = urllib.request.Request(f'http://{pi_ip}:8001/sync-and-clear', data=b'{}', method='POST')
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        return jsonify(data)
    except Exception as e:
        return jsonify({'success': False, 'error': f'Could not reach Raspberry Pi at {pi_ip}:8001 ({e})'}), 503


@app.route('/api/pi-config', methods=['POST'])
def pi_config_update():
    """Updates edge AI parameters & node settings directly on the Raspberry Pi."""
    import urllib.request
    body_in = request.get_json(silent=True) or {}
    pi_ip = resolve_pi_ip(body_in.get('pi_ip', '192.168.137.233'))
    payload = json.dumps(body_in).encode('utf-8')
    try:
        req = urllib.request.Request(
            f'http://{pi_ip}:8001/config',
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        return jsonify(data)
    except Exception as e:
        return jsonify({'success': False, 'error': f'Could not update Pi config at {pi_ip}:8001 ({e})'}), 503


@app.route('/api/pi-servo', methods=['POST'])
def pi_servo_control():
    """Forwards 360-degree camera servo commands (toggle, step_left, step_right, stop, config) to the Pi."""
    import urllib.request
    body_in = request.get_json(silent=True) or {}
    pi_ip = resolve_pi_ip(body_in.get('pi_ip', '192.168.137.233'))
    payload = json.dumps(body_in).encode('utf-8')
    try:
        req = urllib.request.Request(
            f'http://{pi_ip}:8001/servo',
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        return jsonify(data)
    except Exception as e:
        return jsonify({'success': False, 'error': f'Could not reach Pi servo service at {pi_ip}:8001 ({e})'}), 503


@app.route('/api/clear-all', methods=['POST'])
def clear_all():
    """Clear all server database records and uploaded images."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM disease_logs")
    cursor.execute("DELETE FROM image_requests")
    cursor.execute("DELETE FROM system_events")
    conn.commit()
    conn.close()

    deleted_files = 0
    if os.path.isdir(app.config['UPLOAD_FOLDER']):
        for fname in os.listdir(app.config['UPLOAD_FOLDER']):
            if fname.lower().endswith(('.jpg', '.jpeg', '.png')):
                try:
                    os.remove(os.path.join(app.config['UPLOAD_FOLDER'], fname))
                    deleted_files += 1
                except Exception:
                    pass

    return jsonify({'success': True, 'deleted_files': deleted_files, 'message': 'All server data and gallery images cleared'})


# ─── Static File Serving ────────────────────────────────────────────────────

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Serve uploaded images."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# ─── Main Entry Point ───────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    seed_demo_data()
    print("=" * 60)
    print("  AgriTech Disease Monitoring Dashboard")
    print("  Store & Forward IoT Architecture")
    print("=" * 60)
    print(f"  Database: {DB_FILE}")
    print(f"  Uploads:  {UPLOAD_FOLDER}")
    print("  API Endpoint: POST http://localhost:5000/api/disease-log")
    print("  Dashboard:    http://localhost:5000")
    print("=" * 60)
    app.run(host='0.0.0.0', port=5000, debug=True)
