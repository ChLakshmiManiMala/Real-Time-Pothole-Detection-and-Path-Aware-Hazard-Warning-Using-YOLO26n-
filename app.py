

import os
import io
import time
import uuid
import base64
import struct
import subprocess
import threading
import math
import json
from datetime import datetime
from typing import Dict, Any, Optional
from werkzeug.utils import secure_filename
from flask import (
    Flask,
    request,
    jsonify,
    render_template,
    send_file,
    Response,
)
import cv2
import numpy as np

from src.pipeline import PotholePipeline
from src.video_source import VideoSource

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "pothole-monitor-secret-key-2026")
app.config["UPLOAD_FOLDER"] = os.path.abspath("uploads")
app.config["OUTPUT_FOLDER"] = os.path.abspath("outputs")
app.config["MAX_CONTENT_LENGTH"] = 150 * 1024 * 1024  # 150 MB max upload
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
CONTACT_LOG_PATH = os.path.abspath("data/contact_messages.json")

ALLOWED_IMAGE_EXTS = {"jpg", "jpeg", "png", "bmp", "webp"}
ALLOWED_VIDEO_EXTS = {"mp4", "avi", "mov", "mkv", "webm"}

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
os.makedirs(app.config["OUTPUT_FOLDER"], exist_ok=True)
os.makedirs("data", exist_ok=True)

# Global pipeline instance
pipeline = PotholePipeline(config_path="configs/app.yaml", risk_rules_path="configs/risk_rules.yaml")

# Video processing task registry
video_tasks: Dict[str, Dict[str, Any]] = {}
video_tasks_lock = threading.Lock()


def is_allowed_file(filename: str, allowed_extensions: set) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions


@app.route("/")
def page_home():
    status = pipeline.detector.get_status()
    return render_template("home.html", active_page="home", detector_status=status)


@app.route("/detection")
@app.route("/live")
@app.route("/test-media")
@app.route("/image")
@app.route("/video")
@app.route("/settings")
def page_detection():
    status = pipeline.detector.get_status()
    return render_template("detection.html", active_page="detection", detector_status=status)


@app.route("/results")
@app.route("/events")
def page_results():
    status = pipeline.detector.get_status()
    return render_template("results.html", active_page="results", detector_status=status)


@app.route("/model")
@app.route("/architecture")
@app.route("/viva")
def page_model():
    status = pipeline.detector.get_status()
    return render_template("model.html", active_page="model", detector_status=status)


@app.route("/about")
@app.route("/applications")
def page_about():
    status = pipeline.detector.get_status()
    return render_template("about.html", active_page="about", detector_status=status)


@app.route("/contact")
def page_contact():
    status = pipeline.detector.get_status()
    return render_template("contact.html", active_page="contact", detector_status=status)


@app.route("/privacy")
def page_privacy():
    status = pipeline.detector.get_status()
    return render_template("privacy.html", active_page="privacy", detector_status=status)


@app.route("/terms")
def page_terms():
    status = pipeline.detector.get_status()
    return render_template("terms.html", active_page="terms", detector_status=status)


@app.route("/api/contact", methods=["POST"])
def submit_contact_form():
    """Validates and persists genuine user inquiries."""
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip()
    subject = str(data.get("subject", "")).strip()
    message = str(data.get("message", "")).strip()

    if not name or len(name) < 2:
        return jsonify({"success": False, "error": "Please provide your full name (at least 2 characters)."}), 400
    if not email or "@" not in email or "." not in email:
        return jsonify({"success": False, "error": "Please provide a valid email address."}), 400
    if not message or len(message) < 10:
        return jsonify({"success": False, "error": "Message must be at least 10 characters long."}), 400

    entry = {
        "id": uuid.uuid4().hex[:10],
        "timestamp": datetime.now().isoformat(),
        "name": name,
        "email": email,
        "subject": subject or "General Pothole Detector Inquiry",
        "message": message,
    }

    try:
        messages = []
        if os.path.exists(CONTACT_LOG_PATH):
            try:
                with open(CONTACT_LOG_PATH, "r", encoding="utf-8") as f:
                    messages = json.load(f)
            except Exception:
                messages = []
        messages.append(entry)
        with open(CONTACT_LOG_PATH, "w", encoding="utf-8") as f:
            json.dump(messages, f, indent=2)
    except Exception as e:
        return jsonify({"success": False, "error": f"Failed to record message: {str(e)}"}), 500

    return jsonify({
        "success": True,
        "message": "Thank you. Your message has been received by our engineering team.",
        "entry_id": entry["id"]
    })



@app.route("/api/status", methods=["GET"])
def get_status():
    """Returns runtime model metadata, compute device, and configuration."""
    status = pipeline.detector.get_status()
    status["roi_enabled"] = pipeline.roi.enabled
    status["roi_polygon"] = pipeline.roi.normalized_polygon
    status["tracking_enabled"] = pipeline.tracking_enabled
    status["audio_enabled"] = pipeline.alert_manager.audio_enabled
    status["cooldown_seconds"] = pipeline.alert_manager.cooldown_seconds
    return jsonify({"success": True, "status": status})


@app.route("/api/process_frame", methods=["POST"])
def process_frame():
    """
    Receives base64 encoded frame from browser webcam, processes it,
    and returns annotated image (base64) along with structured detections and alerts.
    """
    data = request.get_json(silent=True)
    if not data or "image" not in data:
        return jsonify({"success": False, "error": "Missing 'image' in payload"}), 400

    img_b64 = data["image"]
    if "," in img_b64:
        img_b64 = img_b64.split(",", 1)[1]

    try:
        img_bytes = base64.b64decode(img_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            return jsonify({"success": False, "error": "Failed to decode image frame"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": f"Image decode exception: {str(e)}"}), 400

    # Process frame through full modular pipeline
    source_id = data.get("source_id", "webcam")
    annotated_frame, summary = pipeline.process_frame(frame, source_id=source_id, draw_annotations=True)

    # Encode annotated frame back to JPEG base64
    _, buffer = cv2.imencode(".jpg", annotated_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    annotated_b64 = "data:image/jpeg;base64," + base64.b64encode(buffer).decode("utf-8")

    summary["annotated_image"] = annotated_b64
    return jsonify({"success": True, "data": summary})


@app.route("/api/reset_stream", methods=["POST"])
def reset_stream():
    """Resets tracking state and frame counters."""
    pipeline.reset_stream()
    return jsonify({"success": True, "message": "Stream tracking state reset."})


@app.route("/api/detect_image", methods=["POST"])
def detect_image():
    """Handles static image file upload and returns annotated image and detections."""
    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file or file.filename == "":
        return jsonify({"success": False, "error": "No file selected"}), 400

    if not is_allowed_file(file.filename, ALLOWED_IMAGE_EXTS):
        return jsonify({"success": False, "error": f"Unsupported format. Allowed: {ALLOWED_IMAGE_EXTS}"}), 400

    try:
        file_bytes = file.read()
        nparr = np.frombuffer(file_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            return jsonify({"success": False, "error": "Corrupt or unreadable image file"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": f"Error reading image: {str(e)}"}), 400

    custom_conf = None
    if "confidence" in request.form:
        try:
            custom_conf = float(request.form["confidence"])
        except (ValueError, TypeError):
            custom_conf = None
    elif "confidence" in request.args:
        try:
            custom_conf = float(request.args["confidence"])
        except (ValueError, TypeError):
            custom_conf = None

    if custom_conf is None or custom_conf <= 0:
        custom_conf = 0.12

    # For a static single image, evaluate pipeline with full confirmation
    # and comprehensive multi-scale scan across full road width and shoulders
    annotated_frame, summary = pipeline.process_frame(
        frame,
        source_id=f"upload_{secure_filename(file.filename)}",
        custom_frame_idx=1,
        draw_annotations=True,
        force_confirm=True,
        is_static_image=True,
        custom_confidence=custom_conf,
    )

    # Generate unique output filename
    unique_id = uuid.uuid4().hex[:8]
    safe_name = f"annotated_{unique_id}_{secure_filename(file.filename)}"
    out_path = os.path.join(app.config["OUTPUT_FOLDER"], safe_name)
    cv2.imwrite(out_path, annotated_frame)

    _, buffer = cv2.imencode(".jpg", annotated_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    img_b64 = "data:image/jpeg;base64," + base64.b64encode(buffer).decode("utf-8")

    _, orig_buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    orig_b64 = "data:image/jpeg;base64," + base64.b64encode(orig_buf).decode("utf-8")

    return jsonify({
        "success": True,
        "annotated_image": img_b64,
        "original_image": orig_b64,
        "download_url": f"/api/download_file/{safe_name}",
        "summary": summary,
    })


@app.route("/api/sample_image", methods=["POST"])
def run_sample_image():
    """Runs instant high-precision detection on pre-packaged sample road images."""
    data = request.get_json(silent=True) or {}
    sample_key = data.get("sample_id", "sample1")
    custom_conf = data.get("confidence")
    if custom_conf is not None:
        try:
            custom_conf = float(custom_conf)
        except (ValueError, TypeError):
            custom_conf = 0.12
    else:
        custom_conf = 0.12

    samples_map = {
        "sample1": "static/samples/images/sample1_severe_multi.jpg",
        "sample2": "static/samples/images/sample2_dual_crater.jpg",
        "sample3": "static/samples/images/sample3_rural_single.jpg",
    }
    sample_rel = samples_map.get(sample_key, samples_map["sample1"])
    sample_path = os.path.abspath(sample_rel)
    if not os.path.exists(sample_path):
        return jsonify({"success": False, "error": f"Sample image file not found: {sample_rel}"}), 404

    frame = cv2.imread(sample_path)
    if frame is None:
        return jsonify({"success": False, "error": "Failed to read sample image"}), 500

    annotated_frame, summary = pipeline.process_frame(
        frame,
        source_id=f"sample_{sample_key}",
        custom_frame_idx=1,
        draw_annotations=True,
        force_confirm=True,
        is_static_image=True,
        custom_confidence=custom_conf,
    )

    unique_id = uuid.uuid4().hex[:8]
    safe_name = f"annotated_sample_{sample_key}_{unique_id}.jpg"
    out_path = os.path.join(app.config["OUTPUT_FOLDER"], safe_name)
    cv2.imwrite(out_path, annotated_frame)

    _, ann_buffer = cv2.imencode(".jpg", annotated_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    ann_b64 = "data:image/jpeg;base64," + base64.b64encode(ann_buffer).decode("utf-8")

    _, orig_buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    orig_b64 = "data:image/jpeg;base64," + base64.b64encode(orig_buffer).decode("utf-8")

    return jsonify({
        "success": True,
        "sample_id": sample_key,
        "annotated_image": ann_b64,
        "original_image": orig_b64,
        "download_url": f"/api/download_file/{safe_name}",
        "summary": summary,
    })


@app.route("/api/save_snapshot", methods=["POST"])
def save_snapshot():
    """Saves a captured live camera frame as a downloadable image artifact."""
    data = request.get_json(silent=True) or {}
    img_b64 = data.get("image", "")
    if "," in img_b64:
        img_b64 = img_b64.split(",", 1)[1]
    if not img_b64:
        return jsonify({"success": False, "error": "Missing image payload"}), 400

    try:
        img_bytes = base64.b64decode(img_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            return jsonify({"success": False, "error": "Invalid frame data"}), 400

        unique_id = uuid.uuid4().hex[:8]
        safe_name = f"snapshot_{unique_id}.jpg"
        out_path = os.path.join(app.config["OUTPUT_FOLDER"], safe_name)
        cv2.imwrite(out_path, frame)
        return jsonify({
            "success": True,
            "download_url": f"/api/download_file/{safe_name}",
            "filename": safe_name,
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/audio/beep", methods=["GET"])
def get_beep_audio():
    """Returns the mixkit hall alert alarm sound (mixkit-sound-alert-in-hall-1006.wav)."""
    candidates = [
        os.path.abspath("Alarm/mixkit-sound-alert-in-hall-1006.wav"),
        os.path.abspath("static/audio/alarm.wav"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return send_file(c, mimetype="audio/wav")

    # Fallback synthesized alarm if WAV file is missing
    risk = request.args.get("risk", "HIGH").upper()
    sample_rate = 22050
    pulses = [(960.0, 0.085, 0.035), (1200.0, 0.085, 0.035), (1440.0, 0.12, 0.02)]
    total_len = sum(int((dur + gap) * sample_rate) for _, dur, gap in pulses)
    audio = np.zeros(total_len, dtype=np.float32)
    curr_idx = 0
    for freq, dur, gap in pulses:
        num_samples = int(dur * sample_rate)
        t = np.linspace(0, dur, num_samples, endpoint=False)
        wave = 0.55 * np.sin(2 * math.pi * freq * t) + 0.25 * np.sin(2 * math.pi * (freq * 2) * t) + 0.15 * np.sign(np.sin(2 * math.pi * freq * t))
        audio[curr_idx:curr_idx + num_samples] = wave
        curr_idx += num_samples + int(gap * sample_rate)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    pcm_bytes = pcm.tobytes()
    header = struct.pack(
        '<4sI4s4sIHHIIHH4sI',
        b'RIFF', 36 + len(pcm_bytes), b'WAVE',
        b'fmt ', 16, 1, 1, sample_rate,
        sample_rate * 2, 2, 16,
        b'data', len(pcm_bytes)
    )
    return Response(header + pcm_bytes, mimetype="audio/wav")


def _get_ffmpeg_exe() -> Optional[str]:
    """Finds the best available ffmpeg binary (system PATH, C:\\ffmpeg, or imageio_ffmpeg)."""
    import shutil
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    if os.path.exists(r"C:\ffmpeg\bin\ffmpeg.exe"):
        return r"C:\ffmpeg\bin\ffmpeg.exe"
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    return None


def _load_alarm_audio_clip(sample_rate: int = 44100, burst_duration: float = 2.5):
    """
    Loads mixkit-sound-alert-in-hall-1006.wav for video detection alerts.
    Returns (burst_wave: np.ndarray, sample_rate: int).
    """
    candidates = [
        os.path.abspath("Alarm/mixkit-sound-alert-in-hall-1006.wav"),
        os.path.abspath("static/audio/alarm.wav"),
    ]
    target_path = next((c for c in candidates if os.path.exists(c)), None)

    if target_path:
        try:
            import wave
            with wave.open(target_path, "rb") as w:
                orig_rate = w.getframerate()
                ch = w.getnchannels()
                frames = w.readframes(w.getnframes())
            raw = np.frombuffer(frames, dtype=np.int16)
            if ch == 2:
                mono = raw.reshape(-1, 2).mean(axis=1) / 32768.0
            else:
                mono = raw / 32768.0

            clip_len = min(len(mono), int(burst_duration * orig_rate))
            clip = mono[:clip_len].copy()
            fade_len = int(orig_rate * 0.05)
            if len(clip) > fade_len:
                clip[-fade_len:] *= np.linspace(1.0, 0.0, fade_len)
            return clip.astype(np.float32), orig_rate
        except Exception:
            pass

    # Fallback multi-pulse alarm if file is missing
    pulses = [(960.0, 0.085, 0.035), (1200.0, 0.085, 0.035), (1440.0, 0.12, 0.02)]
    burst_len = sum(int((dur + gap) * sample_rate) for _, dur, gap in pulses)
    burst_wave = np.zeros(burst_len, dtype=np.float32)
    c_idx = 0
    for freq, dur, gap in pulses:
        n_samples = int(dur * sample_rate)
        t = np.linspace(0, dur, n_samples, endpoint=False)
        w = 0.55 * np.sin(2 * math.pi * freq * t) + 0.25 * np.sin(2 * math.pi * (freq * 2) * t) + 0.15 * np.sign(np.sin(2 * math.pi * freq * t))
        fade_in = min(int(sample_rate * 0.005), n_samples // 4)
        fade_out = min(int(sample_rate * 0.010), n_samples // 4)
        env = np.ones(n_samples, dtype=np.float32)
        if fade_in > 0:
            env[:fade_in] = np.linspace(0.2, 1.0, fade_in)
        if fade_out > 0:
            env[-fade_out:] = np.linspace(1.0, 0.0, fade_out)
        burst_wave[c_idx:c_idx + n_samples] = w * env
        c_idx += n_samples + int(gap * sample_rate)
    return burst_wave, sample_rate


def _generate_beep_wav(beep_timestamps: list, total_duration: float, sample_rate: int = 44100) -> bytes:
    """
    Generates a WAV file with mixkit-sound-alert-in-hall-1006 alarm sound bursts
    placed at each high-risk detection timestamp.
    """
    burst_wave, sample_rate = _load_alarm_audio_clip(sample_rate=sample_rate, burst_duration=2.5)

    total_samples = int(total_duration * sample_rate) + sample_rate
    audio = np.zeros(total_samples, dtype=np.float32)

    for ts in beep_timestamps:
        start_sample = int(ts * sample_rate)
        end_sample = min(start_sample + len(burst_wave), total_samples)
        length = end_sample - start_sample
        if length > 0:
            audio[start_sample:end_sample] += burst_wave[:length]

    # Clamp and convert to 16-bit PCM
    audio = np.clip(audio, -1.0, 1.0)
    pcm = (audio * 32767).astype(np.int16)
    pcm_bytes = pcm.tobytes()

    # Build WAV header
    num_channels = 1
    bits_per_sample = 16
    byte_rate = sample_rate * num_channels * bits_per_sample // 8
    block_align = num_channels * bits_per_sample // 8
    data_size = len(pcm_bytes)
    header = struct.pack(
        '<4sI4s4sIHHIIHH4sI',
        b'RIFF', 36 + data_size, b'WAVE',
        b'fmt ', 16, 1, num_channels, sample_rate,
        byte_rate, block_align, bits_per_sample,
        b'data', data_size
    )
    return header + pcm_bytes


def _finalize_video(temp_video_path: str, high_risk_timestamps: list, total_duration: float, output_path: str) -> bool:
    """
    Encodes the annotated video to universal web-compatible H.264 (yuv420p) with faststart,
    and muxes synchronized WAV alarm audio bursts if hazard alerts fired.
    Ensures HTML5 <video> elements in Chrome/Edge/Safari/Firefox play smoothly.
    """
    ffmpeg_exe = _get_ffmpeg_exe()
    if not ffmpeg_exe:
        # Fallback if ffmpeg is unavailable: rename temp to output
        if os.path.exists(temp_video_path):
            os.replace(temp_video_path, output_path)
        return False

    wav_tmp = None
    try:
        if high_risk_timestamps:
            wav_bytes = _generate_beep_wav(high_risk_timestamps, total_duration)
            wav_tmp = output_path + "_alarm_temp.wav"
            with open(wav_tmp, "wb") as f:
                f.write(wav_bytes)

            cmd = [
                ffmpeg_exe, "-y",
                "-i", temp_video_path,
                "-i", wav_tmp,
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "22",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "128k",
                "-shortest",
                "-movflags", "+faststart",
                output_path,
            ]
        else:
            cmd = [
                ffmpeg_exe, "-y",
                "-i", temp_video_path,
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "22",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                output_path,
            ]

        res = subprocess.run(cmd, capture_output=True, timeout=300)
        success = (res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0)
        
        # Clean up temp files
        if os.path.exists(temp_video_path):
            try:
                os.remove(temp_video_path)
            except Exception:
                pass
        if wav_tmp and os.path.exists(wav_tmp):
            try:
                os.remove(wav_tmp)
            except Exception:
                pass

        if not success:
            # If ffmpeg failed, fallback to raw opencv output
            if os.path.exists(temp_video_path):
                os.replace(temp_video_path, output_path)
            return False

        return True
    except Exception:
        if os.path.exists(temp_video_path):
            os.replace(temp_video_path, output_path)
        if wav_tmp and os.path.exists(wav_tmp):
            try:
                os.remove(wav_tmp)
            except Exception:
                pass
        return False


def process_video_background(task_id: str, input_path: str, output_path: str):
    """Processes uploaded or sample video file frame-by-frame in background thread.
    Embeds beep audio at HIGH-risk detection timestamps and transcodes to web H.264 video.
    """
    pipeline_instance = PotholePipeline()
    pipeline_instance.reset_stream()

    start_wall_time = time.time()
    try:
        with VideoSource(input_path) as src:
            total_frames = max(1, src.total_frames)
            fps = src.fps or 25.0
            w, h = src.width, src.height
            total_duration = total_frames / fps

            temp_video_path = output_path.replace(".mp4", "_raw_temp.mp4")
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(temp_video_path, fourcc, fps, (w, h))

            processed = 0
            all_alerts = []
            highest_risk = "CLEAR"
            high_risk_timestamps = []
            seen_tracks = set()
            hazard_timeline = []
            risk_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}

            for f_idx, frame in src.iter_frames():
                annotated, summary = pipeline_instance.process_frame(
                    frame, source_id=task_id, custom_frame_idx=f_idx, draw_annotations=True
                )
                writer.write(annotated)
                processed += 1

                frame_time_sec = f_idx / fps
                frame_status = summary.get("status_category", "CLEAR")

                # Accumulate alerts
                for al in summary.get("alerts", []):
                    all_alerts.append(al)
                    if al.get("risk_level") == "HIGH":
                        high_risk_timestamps.append(frame_time_sec)

                # Track highest risk
                if frame_status in ("HIGH", "MEDIUM", "LOW"):
                    if frame_status == "HIGH":
                        highest_risk = "HIGH"
                    elif frame_status == "MEDIUM" and highest_risk != "HIGH":
                        highest_risk = "MEDIUM"
                    elif frame_status == "LOW" and highest_risk not in ("HIGH", "MEDIUM"):
                        highest_risk = "LOW"
                    risk_counts[frame_status] = risk_counts.get(frame_status, 0) + 1

                # Collect timeline entries for newly confirmed potholes
                for det in summary.get("detections", []):
                    tid = det.get("track_id")
                    if tid is not None and tid not in seen_tracks and det.get("is_confirmed", False):
                        seen_tracks.add(tid)
                        mins = int(frame_time_sec // 60)
                        secs = frame_time_sec % 60
                        hazard_timeline.append({
                            "time_sec": round(frame_time_sec, 1),
                            "time_str": f"{mins:02d}:{secs:04.1f}",
                            "track_id": tid,
                            "risk_level": det.get("risk_level", "LOW"),
                            "pothole_size": det.get("pothole_size", "S"),
                            "size_label": det.get("size_label", "Small"),
                            "confidence_pct": det.get("confidence_pct", 50.0),
                            "proximity": det.get("proximity", "MID"),
                            "estimated_distance_m": det.get("estimated_distance_m", 5.0),
                        })

                # Compute live performance telemetry
                elapsed = max(0.01, time.time() - start_wall_time)
                proc_fps = round(processed / elapsed, 1)
                rem_frames = total_frames - processed
                eta_sec = max(0, int(rem_frames / max(1.0, proc_fps)))

                # Update task progress and live preview every 2 frames
                if processed % 2 == 0 or processed == total_frames:
                    _, buffer = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                    preview_b64 = "data:image/jpeg;base64," + base64.b64encode(buffer).decode("utf-8")

                    with video_tasks_lock:
                        video_tasks[task_id].update({
                            "processed_frames": processed,
                            "total_frames": total_frames,
                            "progress_percent": int(round((processed / total_frames) * 100)),
                            "alerts_count": len(all_alerts),
                            "highest_risk": highest_risk,
                            "current_status": frame_status,
                            "processing_fps": proc_fps,
                            "eta_seconds": eta_sec,
                            "unique_potholes": len(seen_tracks),
                            "timeline": hazard_timeline[:50],
                            "latest_frame_b64": preview_b64,
                            "latest_summary": summary,
                        })

            writer.release()

        # Finalize and transcode with H.264 & AAC audio
        mux_success = _finalize_video(temp_video_path, high_risk_timestamps, total_duration, output_path)

        total_elapsed = round(time.time() - start_wall_time, 1)
        with video_tasks_lock:
            video_tasks[task_id].update({
                "status": "COMPLETED",
                "progress_percent": 100,
                "download_url": f"/api/download_file/{os.path.basename(output_path)}",
                "beep_audio_embedded": mux_success and len(high_risk_timestamps) > 0,
                "unique_potholes": len(seen_tracks),
                "highest_risk": highest_risk,
                "timeline": hazard_timeline,
                "duration_seconds": round(total_duration, 1),
                "processing_time_seconds": total_elapsed,
                "risk_breakdown": risk_counts,
            })

    except Exception as e:
        with video_tasks_lock:
            video_tasks[task_id]["status"] = "ERROR"
            video_tasks[task_id]["error_message"] = str(e)


@app.route("/api/sample_video", methods=["POST"])
def run_sample_video():
    """Triggers background processing on the pre-packaged rural dashcam sample video."""
    sample_path = os.path.abspath("static/samples/video/sample_rural_dashcam.mp4")
    if not os.path.exists(sample_path):
        return jsonify({"success": False, "error": "Sample video not found."}), 404

    task_id = "sample_" + uuid.uuid4().hex[:8]
    safe_name = f"in_{task_id}_sample_dashcam.mp4"
    input_path = os.path.join(app.config["UPLOAD_FOLDER"], safe_name)

    import shutil
    shutil.copyfile(sample_path, input_path)

    out_name = f"annotated_{task_id}.mp4"
    output_path = os.path.join(app.config["OUTPUT_FOLDER"], out_name)

    with video_tasks_lock:
        video_tasks[task_id] = {
            "task_id": task_id,
            "filename": "sample_rural_dashcam.mp4",
            "status": "PROCESSING",
            "progress_percent": 0,
            "processed_frames": 0,
            "total_frames": 0,
            "alerts_count": 0,
            "highest_risk": "CHECKING",
        }

    thread = threading.Thread(target=process_video_background, args=(task_id, input_path, output_path), daemon=True)
    thread.start()

    return jsonify({
        "success": True,
        "task_id": task_id,
        "filename": "sample_rural_dashcam.mp4",
        "message": "Sample dashcam video processing initiated."
    })



@app.route("/api/detect_video", methods=["POST"])
def detect_video():
    """Uploads and triggers background video processing."""
    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file or file.filename == "":
        return jsonify({"success": False, "error": "No file selected"}), 400

    if not is_allowed_file(file.filename, ALLOWED_VIDEO_EXTS):
        return jsonify({"success": False, "error": f"Unsupported format. Allowed: {ALLOWED_VIDEO_EXTS}"}), 400

    task_id = uuid.uuid4().hex[:10]
    safe_name = f"in_{task_id}_{secure_filename(file.filename)}"
    input_path = os.path.join(app.config["UPLOAD_FOLDER"], safe_name)
    file.save(input_path)

    out_name = f"annotated_{task_id}.mp4"
    output_path = os.path.join(app.config["OUTPUT_FOLDER"], out_name)

    with video_tasks_lock:
        video_tasks[task_id] = {
            "task_id": task_id,
            "filename": file.filename,
            "status": "PROCESSING",
            "progress_percent": 0,
            "processed_frames": 0,
            "total_frames": 0,
            "alerts_count": 0,
            "highest_risk": "CHECKING",
        }

    # Start worker thread
    thread = threading.Thread(target=process_video_background, args=(task_id, input_path, output_path), daemon=True)
    thread.start()

    return jsonify({"success": True, "task_id": task_id, "message": "Video processing initiated."})


@app.route("/api/video_status/<task_id>", methods=["GET"])
def get_video_status(task_id: str):
    """Polls progress of a video processing job."""
    with video_tasks_lock:
        task = video_tasks.get(task_id)

    if not task:
        return jsonify({"success": False, "error": "Task ID not found"}), 404

    return jsonify({"success": True, "task": task})


@app.route("/api/download_file/<filename>", methods=["GET"])
def download_file(filename: str):
    """Safely serves processed images or videos for download."""
    safe = secure_filename(filename)
    path = os.path.join(app.config["OUTPUT_FOLDER"], safe)
    if not os.path.exists(path):
        return jsonify({"success": False, "error": "File not found"}), 404

    return send_file(path, as_attachment=True)


@app.route("/api/events", methods=["GET"])
def get_events():
    """Returns recent structured event logs."""
    limit = request.args.get("limit", 50, type=int)
    events = pipeline.logger.get_recent_events(limit=limit)
    return jsonify({"success": True, "count": len(events), "events": events})


@app.route("/api/events/export", methods=["GET"])
def export_events():
    """Exports structured events as CSV or JSON."""
    fmt = request.args.get("format", "csv").lower()
    if fmt == "json":
        data = pipeline.logger.export_json()
        return Response(
            data,
            mimetype="application/json",
            headers={"Content-Disposition": "attachment;filename=pothole_events.json"},
        )
    else:
        data = pipeline.logger.export_csv()
        return Response(
            data,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment;filename=pothole_events.csv"},
        )


@app.route("/api/events/clear", methods=["POST"])
def clear_events():
    pipeline.logger.clear()
    return jsonify({"success": True, "message": "Event log cleared."})


@app.route("/api/config", methods=["GET", "POST"])
def manage_config():
    """Reads or updates system configuration."""
    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        pipeline.update_live_config(payload)
        return jsonify({"success": True, "message": "Configuration updated."})

    # GET
    return jsonify({
        "success": True,
        "config": {
            "confidence_threshold": pipeline.detector.confidence_threshold,
            "adaptive_enabled": pipeline.detector.adaptive_enabled,
            "performance_mode": pipeline.detector.performance_mode,
            "image_size": pipeline.detector.image_size,
            "audio_enabled": pipeline.alert_manager.audio_enabled,
            "cooldown_seconds": pipeline.alert_manager.cooldown_seconds,
            "roi_enabled": pipeline.roi.enabled,
            "roi_polygon": pipeline.roi.normalized_polygon,
            "confirmation_hits": pipeline.confirmation_mgr.confirmation_hits,
            "confirmation_window": pipeline.confirmation_mgr.confirmation_window,
        },
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "127.0.0.1")
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    print(f"Starting Pothole Monitor Flask Server on http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
