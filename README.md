# Deep & Steep GPS Track Analyzer API

🪂 A FastAPI service for analyzing skydiving GPS tracks from Deep & Steep "Understanding GPS Track Data" CSV exports. The service provides comprehensive jump analysis including phase detection, metrics calculation, and interactive 3D map visualizations.

![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-green.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

## 🌟 Features

- **📊 Complete Jump Analysis**: Automatic detection of all jump phases (taxi, climb, exit, freefall, deployment, canopy, landing)
- **🗺️ Interactive 3D Maps**: Generate beautiful altitude-colored track visualizations
- **📈 Comprehensive Metrics**: Calculate speeds, distances, altitudes, glide ratios
- **✅ Data Quality Control**: Accuracy validation and anomaly detection
- **🌍 Unit Flexibility**: Support for both metric and imperial units
- **📁 GeoJSON Export**: Industry-standard format for GIS integration

## 🚀 Quick Start

### Using Docker (Recommended)

```bash
# Clone the repository
git clone https://github.com/eladrave/deepandsteep-gps-api.git
cd deepandsteep-gps-api

# Run with Docker Compose
docker-compose up -d

# Service will be available at http://localhost:8000
```

### Local Installation

```bash
# Clone the repository
git clone https://github.com/eladrave/deepandsteep-gps-api.git
cd deepandsteep-gps-api

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the service
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 📖 API Documentation

### Interactive API Docs

Once running, access the interactive API documentation at:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Main Endpoint: Analyze GPS Track

**POST** `/analyze`

Analyze a GPS track file and generate comprehensive jump metrics and visualizations.

#### Request

**Content-Type**: `multipart/form-data`

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `file` | file | Yes | - | CSV file in Deep & Steep format |
| `units` | string | No | metric | Output units: "metric" or "imperial" |
| `smoothing_seconds` | float | No | 1.0 | Smoothing window (0.1-5.0 seconds) |
| `max_hAcc_m` | float | No | 20.0 | Max horizontal accuracy filter (meters) |
| `max_vAcc_m` | float | No | 30.0 | Max vertical accuracy filter (meters) |

#### Example Request

```bash
# Basic analysis with imperial units
curl -X POST http://localhost:8000/analyze \
  -F "file=@your_track.csv" \
  -F "units=imperial"

# Advanced with custom accuracy thresholds
curl -X POST http://localhost:8000/analyze \
  -F "file=@your_track.csv" \
  -F "units=metric" \
  -F "smoothing_seconds=2.0" \
  -F "max_hAcc_m=15" \
  -F "max_vAcc_m=25"
```

#### Python Example

```python
import requests
import json

url = "http://localhost:8000/analyze"

with open("track.csv", "rb") as f:
    files = {"file": f}
    data = {
        "units": "imperial",
        "smoothing_seconds": 1.0
    }
    
    response = requests.post(url, files=files, data=data)
    
if response.status_code == 200:
    result = response.json()
    
    # Display summary
    print("Jump Analysis Summary:")
    for line in result["summary"]:
        print(f"  • {line}")
    
    # Access metrics
    metrics = result["metrics"]
    print(f"\nMax Altitude: {metrics.get('max_altitude_ft_MSL', 0):.0f} ft")
    
    # Save map file path
    print(f"\nInteractive map saved to: {result['map_html_path']}")
    print(f"GeoJSON data saved to: {result['geojson_path']}")
```

#### Response Format

```json
{
  "summary": [
    "Exit at 13:24:51Z, 12,550 ft MSL (12,000 ft AGL).",
    "Deployment at 13:25:42Z, 4,150 ft MSL (3,600 ft AGL).",
    "Freefall 51.0 s, avg vertical 158 ft/s, max 182 ft/s.",
    "Canopy 4 min 12 s, avg vertical 12 ft/s, median glide 2.6:1."
  ],
  "metrics": {
    "max_altitude_ft_MSL": 12560,
    "max_altitude_ft_AGL": 12010,
    "total_duration_s": 312,
    "total_distance_miles": 3.5,
    "freefall": {
      "duration_s": 51.0,
      "avg_vspeed_ft_s": 158,
      "max_vspeed_ft_s": 182,
      "horiz_distance_miles": 1.2
    },
    "canopy": {
      "duration_s": 252,
      "avg_vspeed_ft_s": 12,
      "median_glide": 2.6,
      "horiz_distance_miles": 2.1
    }
  },
  "events": {
    "exit": {
      "time_utc": "2025-03-18T13:24:51Z",
      "alt_ft_MSL": 12550,
      "alt_ft_AGL": 12000,
      "lat": 26.0234,
      "lon": -80.3123
    },
    "deployment": {
      "time_utc": "2025-03-18T13:25:42Z",
      "alt_ft_MSL": 4150,
      "alt_ft_AGL": 3600,
      "lat": 26.0198,
      "lon": -80.3098
    },
    "landing": {
      "time_utc": "2025-03-18T13:29:54Z",
      "alt_ft_MSL": 550,
      "alt_ft_AGL": 0,
      "lat": 26.0156,
      "lon": -80.3067
    }
  },
  "quality": {
    "median_hAcc_m": 3.2,
    "median_vAcc_m": 5.4,
    "pct_3d_fix": 0.92,
    "median_numSV": 8,
    "anomalies": ["2.8s gap prior to exit"]
  },
  "geojson_path": "tracks/jump_2025-03-18.geojson",
  "map_html_path": "tracks/jump_2025-03-18.html",
  "config_used": {
    "units": "imperial",
    "smoothing_seconds": 1.0,
    "max_hAcc_m": 20.0,
    "max_vAcc_m": 30.0
  },
  "processing_time_s": 0.234
}
```

### Health Check Endpoint

**GET** `/health`

Check if the service is running.

```bash
curl http://localhost:8000/health
# Response: {"status": "healthy"}
```

## 📊 Input Data Format

### CSV Schema Requirements

The service expects CSV files following the Deep & Steep "Understanding GPS Track Data" format:

| Column | Type | Units | Description | Required |
|--------|------|-------|-------------|----------|
| `time` | datetime | UTC | ISO8601 timestamp | Yes |
| `lat` | float | degrees | Latitude (decimal) | Yes |
| `lon` | float | degrees | Longitude (decimal) | Yes |
| `hMSL` | float | meters | Height above mean sea level | Yes |
| `velN` | float | m/s | Velocity North | Yes |
| `velE` | float | m/s | Velocity East | Yes |
| `velD` | float | m/s | Velocity Down (positive) | Yes |
| `hAcc` | float | meters | Horizontal accuracy | Yes |
| `vAcc` | float | meters | Vertical accuracy | Yes |
| `gpsFix` | int | - | GPS fix type (0/2/3) | Yes |
| `numSV` | int | - | Number of satellites | Yes |
| `sAcc` | float | m/s | Speed accuracy | Optional |
| `heading` | float | degrees | Compass heading | Optional |
| `headAcc` | float | degrees | Heading accuracy | Optional |

### Example CSV Structure

```csv
time,lat,lon,hMSL,velN,velE,velD,hAcc,vAcc,sAcc,gpsFix,numSV,heading,headAcc
,(deg),(deg),(m),(m/s),(m/s),(m/s),(m),(m),(m/s),,,(deg),(deg)
2025-03-18T13:24:00.00Z,26.0234,-80.3123,3800.5,2.1,1.5,-0.3,3.2,5.1,0.4,3,9,165,2
2025-03-18T13:24:01.00Z,26.0235,-80.3124,3801.2,2.3,1.6,-0.8,3.1,5.0,0.4,3,9,166,2
...
```

## 🗺️ Map Visualizations

The service generates two types of map outputs:

### 1. Interactive HTML Map
- **File**: `tracks/<filename>.html`
- **Features**:
  - Altitude-based color gradient (blue→green→yellow→red)
  - Interactive popups with flight data
  - Event markers for detected phases
  - Multiple base map layers
  - Distance measurement tool
  - Fullscreen mode

### 2. GeoJSON Data File
- **File**: `tracks/<filename>.geojson`
- **Contains**:
  - Complete 3D track coordinates
  - Per-point properties (time, altitude, speeds)
  - Event markers
- **Compatible with**: QGIS, ArcGIS, Google Earth, Mapbox, Leaflet

## 🎯 Phase Detection

The service automatically detects the following jump phases:

| Phase | Detection Criteria |
|-------|-------------------|
| **Taxi/Aircraft** | Ground speed < 5kt, altitude < 100ft AGL |
| **Climb** | Vertical speed > 3 ft/s for > 10s |
| **Exit** | First negative vz < -30 ft/s at altitude > 5000ft AGL |
| **Freefall** | Vertical speed magnitude ≥ 120 ft/s for ≥ 3s |
| **Deployment** | 50% drop in vertical speed within 2s during freefall |
| **Canopy** | Moderate vertical speed between 5-40 ft/s |
| **Pattern** | Altitude gates: Downwind (700-1000ft), Base (500-700ft), Final (0-500ft) |
| **Landing** | Ground speed < 2 m/s, altitude approaching 0 AGL |

## 🐳 Docker Deployment

### Using Docker Compose

```yaml
# docker-compose.yml is included in the repo
docker-compose up -d

# View logs
docker-compose logs -f gps-analyzer

# Stop the service
docker-compose down
```

### Building Custom Image

```bash
# Build image
docker build -t deepandsteep-analyzer .

# Run container
docker run -d \
  --name gps-analyzer \
  -p 8000:8000 \
  -v $(pwd)/tracks:/app/tracks \
  deepandsteep-analyzer
```

## 🧪 Testing

A sample GPS track file (`insightGpsTrackSample.csv`) is included for testing.

```bash
# Test with sample file
curl -X POST http://localhost:8000/analyze \
  -F "file=@insightGpsTrackSample.csv" \
  -F "units=imperial"

# Open the generated map
open tracks/temp_insightGpsTrackSample.html
```

## 📋 Requirements

- Python 3.11+
- See `requirements.txt` for full dependency list

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

MIT License - see LICENSE file for details.

## 🔗 Links

- [API Documentation](http://localhost:8000/docs) (when running)
- [Deep & Steep](https://www.deepandsteep.com/)
- [Sample Data](insightGpsTrackSample.csv)

## 📧 Support

For issues and questions, please use the [GitHub Issues](https://github.com/eladrave/deepandsteep-gps-api/issues) page.
