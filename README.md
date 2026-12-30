# Real-Time Pothole Detection and Path-Aware Hazard Warning Using YOLO26n

## Project Overview

Road potholes are a major cause of vehicle damage and road accidents. This project presents a deep learning-based system for real-time pothole detection and trajectory-aware hazard warning using YOLO26n.

The system detects potholes from video input, tracks detected potholes, evaluates potential hazards and provides visual and audio alerts to improve driver awareness and road safety.

## Objectives

- Detect potholes using the YOLO26n deep learning model.
- Track detected potholes using IoU-based tracking.
- Analyse potential hazards in the driving corridor.
- Generate visual and audio warnings.
- Reduce repeated alerts through tracking and cooldown mechanisms.
- Improve driver awareness and road safety.

## Technologies Used

- **Programming Language:** Python
- **Deep Learning:** YOLO26n
- **Computer Vision:** OpenCV
- **Numerical Processing:** NumPy
- **Web Framework:** Flask
- **Tracking:** IoU-based Object Tracking
- **Development Environment:** VS Code

## System Architecture

The proposed system follows this workflow:

1. Video Input
2. YOLO26n Pothole Detection
3. IoU-Based Tracking
4. Driving Corridor Analysis
5. Hazard Assessment
6. Visual and Audio Alerts

## Key Features

- Real-time pothole detection.
- Deep learning-based object detection.
- Pothole tracking and trajectory analysis.
- Hazard warning based on visual assessment.
- Audio alerts for driver awareness.
- Alert cooldown to reduce repeated notifications.

## Performance Results

| Metric | Result |
|---|---:|
| Precision | 0.542 |
| Recall | 0.306 |
| mAP@0.50 | 0.330 |
| Inference Speed | 37.7 FPS |
| Processing Time | 26.56 ms/frame |
| Model Size | 5.5 MB |

## Project Structure

The repository contains the following main components:

- `app.py` – Application entry point
- `configs/` – Configuration files
- `data/` – Dataset-related files
- `evaluation/` – Evaluation components
- `models/` – Model-related files
- `outputs/` – Generated outputs
- `scripts/` – Utility scripts
- `src/` – Source implementation
- `static/` – Static resources
- `templates/` – Application templates
- `tests/` – Testing files
- `training/` – Training components
- `requirements.txt` – Python dependencies

## Installation and Execution

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
```

### 2. Navigate to the project directory

```bash
cd Real-Time-Pothole-Detection-and-Path-Aware-Hazard-Warning-Using-YOLO26n
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the application

```bash
python app.py
```

Open the local URL displayed in the terminal to access the application.

## Applications

- Driver assistance systems
- Smart road safety monitoring
- Highway safety systems
- Intelligent transportation systems
- Autonomous driving research

## Conclusion

This project demonstrates a vision-based approach to pothole detection and trajectory-aware hazard warning using YOLO26n. By combining deep learning, object tracking and audio-visual alerts, the system aims to support safer and smarter transportation.

**Detect • Track • Warn • Drive Safe**
