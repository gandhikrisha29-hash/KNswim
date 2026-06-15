from flask import Flask, render_template, request, redirect, url_for, session, flash, Response, jsonify
import os
import uuid
from datetime import datetime
from werkzeug.utils import secure_filename
from modules.analyzer import SwimAnalyzer
from modules.drills_data import DRILLS


app = Flask(__name__)
app.secret_key = 'supersecretkey'

# Configuration
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'mp4', 'avi', 'mov'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Global analyzer instance (for simplicity in this demo)
# In a real app, you'd use a more robust way to handle sessions
analyzer_instances = {}

def _require_json_unauthorized():
    return jsonify({'error': 'Authentication required', 'success': False}), 401


@app.before_request
def require_login():
    """Everything except login/signup and static files requires an authenticated session."""
    if request.endpoint == 'static':
        return
    if request.endpoint in ('index', 'login', 'signup'):
        return
    if session.get('logged_in'):
        return
    path = request.path or ''
    if path.startswith('/api/') or path.startswith('/video_feed/'):
        return _require_json_unauthorized()
    if path == '/upload' and request.method == 'POST':
        return _require_json_unauthorized()
    return redirect(url_for('index'))


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    if session.get('logged_in'):
        return redirect(url_for('home'))
    return render_template('login.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if username == 'admin' and password == '1234':
            session['logged_in'] = True
            flash('Login successful!', 'success')
            return redirect(url_for('home'))
        else:
            flash('Invalid username or password', 'error')
            
    return render_template('login.html')

@app.route('/signup', methods=['POST'])
def signup():
    # Mock signup logic
    username = request.form.get('username')
    session['logged_in'] = True
    flash(f'Account created for {username}! Please complete your profile.', 'success')
    return redirect(url_for('profile'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if not session.get('logged_in'):
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        session['user_profile'] = {
            'name': request.form.get('name'),
            'age': request.form.get('age'),
            'gender': request.form.get('gender'),
            'dob': request.form.get('dob'),
            'styles': request.form.getlist('styles'),
            'pool_size': request.form.get('pool_size'),
            'equipment': request.form.getlist('equipment')
        }
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('home'))
        
    profile_data = session.get('user_profile', {})
    return render_template('profile.html', profile=profile_data)

@app.route('/home')
def home():
    if not session.get('logged_in'):
        return redirect(url_for('index'))
    return render_template('home.html')

@app.route('/training')
def training():
    if not session.get('logged_in'):
        return redirect(url_for('index'))
    return render_template('training.html')

@app.route('/drills')
def drills():
    if not session.get('logged_in'):
        return redirect(url_for('index'))
    
    query = request.args.get('q', '').lower()
    if query:
        filtered_drills = [d for d in DRILLS if query in d['title'].lower() or query in d['issue'].lower() or query in d['stroke'].lower()]
    else:
        filtered_drills = DRILLS
        
    return render_template('drills.html', drills=filtered_drills, query=query)


@app.route('/analysis')
def analysis():
    if not session.get('logged_in'):
        return redirect(url_for('index'))
    return render_template('analysis.html')

def generate_unique_filename(original_filename):
    """Generate unique filename with timestamp and UUID."""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    unique_id = str(uuid.uuid4())[:8]
    ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else 'mp4'
    return f"user_{timestamp}_{unique_id}.{ext}"

@app.route('/upload', methods=['POST'])
def upload_video():
    if request.method == 'POST':
        file = request.files.get('video')
        if not file:
            return jsonify({'error': 'No video file uploaded'}), 400
        if file.filename == '':
            return jsonify({'error': 'No selected file'}), 400
        if file and allowed_file(file.filename):
            # Generate unique filename
            filename = generate_unique_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            session['last_video'] = filename
            session['last_video_path'] = filepath
            
            # Capture selected stroke from form data
            selected_stroke = request.form.get('stroke', 'Freestyle')
            session['selected_stroke'] = selected_stroke
            
            return jsonify({'success': True, 'filename': filename, 'stroke': selected_stroke})
        return jsonify({'error': 'Invalid file type'}), 400

@app.route('/video_feed/<filename>')
def video_feed(filename):
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.exists(filepath):
        return jsonify({'error': 'Video file not found'}), 404
    
    analyzer = SwimAnalyzer()
    session_id = session.get('_id') or str(uuid.uuid4())
    session['_id'] = session_id
    analyzer_instances[session_id] = analyzer
    
    return Response(analyzer.process_video(filepath),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/results')
def get_results():
    """
    API endpoint to get analysis results.
    Returns comprehensive analysis with score, feedback, stats, and drills.
    """
    session_id = session.get('_id', 'default')
    analyzer = analyzer_instances.get(session_id)
    
    if not analyzer:
        return jsonify({
            'error': 'No analysis session found',
            'message': 'Please upload and analyze a video first'
        }), 404
    
    # Get stroke type from session
    stroke_type = session.get('selected_stroke', 'Freestyle')
    
    # Generate summary - drills are now included from analyzer
    summary = analyzer.generate_summary(stroke_type)
    
    return jsonify(summary)

@app.route('/story')
def story():
    """Route for the KN SwimSense story page."""
    return render_template('story.html')

if __name__ == '__main__':
    if not os.path.exists(UPLOAD_FOLDER):
        os.makedirs(UPLOAD_FOLDER)
    app.run(debug=True)