# Deep & Steep GPS Track Analyzer

A FastAPI-based service for analyzing skydiving GPS tracks exported in the Deep & Steep "Understanding GPS Track Data" schema.

## Features

- Parse and validate Deep & Steep CSV format GPS tracks
- Detect jump phases (taxi, climb, exit, freefall, deployment, canopy, landing)
- Calculate key metrics (altitudes, speeds, distances, glide ratios)
- Generate quality assessments and anomaly detection
- Support for both metric and imperial units
- Data smoothing and filtering capabilities
- REST API for easy integration

## Project Structure

```
deepandsteep/
├── app/
│   ├── api/           # API models and schemas
│   ├── core/          # Core processing logic
│   └── main.py        # FastAPI application
├── tests/             # Test suite
├── docker/            # Docker configurations
├── tracks/            # Output GeoJSON and maps
├── output/            # Temporary processing files
└── insightGpsTrackSample.csv  # Sample data
```

## Development Setup

### Local Development

1. Create and activate virtual environment:
```bash
python3 -m venv venv
source venv/bin/activate  # On macOS/Linux
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Run the service:
```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

4. Access the API documentation:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### Docker Development

1. Build the Docker image:
```bash
docker build -t deepandsteep-analyzer .
```

2. Run with Docker Compose:
```bash
docker-compose up -d
```

3. View logs:
```bash
docker-compose logs -f gps-analyzer
```

## Testing with Docker

### Using a Clean Docker Container

1. **Build and run a test container:**
```bash
# Build the image
docker build -t deepandsteep-test .

# Run container with sample data
docker run -d \
  --name test-analyzer \
  -p 8001:8000 \
  -v $(pwd)/insightGpsTrackSample.csv:/app/test.csv:ro \
  deepandsteep-test
```

2. **Test the API from outside:**
```bash
# Check health
curl http://localhost:8001/health

# Analyze sample file with imperial units
curl -X POST http://localhost:8001/analyze \
  -F "file=@insightGpsTrackSample.csv" \
  -F "units=imperial" \
  -F "smoothing_seconds=1.0"
```

### Using docker exec for Testing Inside Container

1. **Start the container:**
```bash
docker-compose up -d
```

2. **Execute tests inside the container:**
```bash
# Enter the container shell
docker exec -it deepandsteep-analyzer /bin/bash

# Inside container: Run Python tests
python -c "
from app.core.parser import TrackParser
from app.core.analyzer import TrackAnalyzer
from app.api.models import AnalysisConfig, Units

# Create config
config = AnalysisConfig(units=Units.IMPERIAL)

# Initialize analyzer
analyzer = TrackAnalyzer(config)

# Analyze sample file
result = analyzer.analyze('insightGpsTrackSample.csv')

# Print summary
for line in result.summary:
    print(line)
"

# Or run API tests
python -c "
import requests

# Test health endpoint
resp = requests.get('http://localhost:8000/health')
print('Health:', resp.json())

# Test analysis endpoint
with open('insightGpsTrackSample.csv', 'rb') as f:
    files = {'file': f}
    data = {'units': 'imperial', 'smoothing_seconds': 1.0}
    resp = requests.post('http://localhost:8000/analyze', files=files, data=data)
    
if resp.status_code == 200:
    result = resp.json()
    print('Analysis successful!')
    print('Summary:')
    for line in result['summary']:
        print(' -', line)
else:
    print('Error:', resp.text)
"
```

3. **Run pytest tests (when available):**
```bash
docker exec -it deepandsteep-analyzer pytest tests/ -v
```

## API Usage Examples

### Basic Analysis Request
```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@path/to/track.csv" \
  -F "units=metric"
```

### Advanced Configuration
```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@path/to/track.csv" \
  -F "units=imperial" \
  -F "smoothing_seconds=2.0" \
  -F "max_hAcc_m=15" \
  -F "max_vAcc_m=25"
```

### Python Client Example
```python
import requests

url = "http://localhost:8000/analyze"

with open("track.csv", "rb") as f:
    files = {"file": f}
    data = {
        "units": "imperial",
        "smoothing_seconds": 1.0,
        "max_hAcc_m": 20,
        "max_vAcc_m": 30
    }
    
    response = requests.post(url, files=files, data=data)
    
if response.status_code == 200:
    result = response.json()
    print("Analysis Results:")
    for summary_line in result["summary"]:
        print(f"  • {summary_line}")
else:
    print(f"Error: {response.text}")
```

## Configuration Options

- **units**: "metric" or "imperial" (default: metric)
- **smoothing_seconds**: Window for data smoothing (0.1-5.0, default: 1.0)
- **max_hAcc_m**: Maximum horizontal accuracy filter (default: 20m)
- **max_vAcc_m**: Maximum vertical accuracy filter (default: 30m)
- **min_fix_quality**: Allowed GPS fix values (default: [3] for 3D fix only)

## Output Format

The API returns a JSON response with:

- **summary**: Human-readable bullet points of key results
- **metrics**: Structured numeric metrics (altitudes, speeds, distances)
- **events**: Detected jump events with timestamps and locations
- **quality**: Data quality metrics and anomaly flags
- **config_used**: Configuration parameters used for analysis

## Phase Detection Logic

1. **Taxi/Aircraft**: Low speed (<5kt) and altitude (<100ft) at start
2. **Climb**: Sustained positive vertical speed (>3 ft/s) for >10s
3. **Exit**: First negative vz <-30 ft/s at altitude >5000 ft AGL
4. **Freefall**: |vz| >= 120 ft/s for at least 3s
5. **Deployment**: 50% drop in vz within 2s during freefall
6. **Canopy**: Moderate vz between 5-40 ft/s
7. **Landing**: Low altitude, speed <2 m/s, |vz| <1 m/s

## Troubleshooting

### Container Won't Start
```bash
# Check logs
docker-compose logs gps-analyzer

# Rebuild if needed
docker-compose build --no-cache
docker-compose up -d
```

### Analysis Fails
- Ensure CSV follows Deep & Steep schema
- Check for required columns: time, lat, lon, hMSL, velN, velE, velD
- Verify timestamps are in ISO8601 format
- Check accuracy values aren't filtered out

### Performance Issues
- Adjust smoothing_seconds parameter
- Increase accuracy thresholds if too much data is filtered
- Check container resource limits

## Development Notes

- The service uses pandas for efficient data processing
- Phase detection uses a state machine approach
- Smoothing is applied using Savitzky-Golay filters
- All thresholds are configurable and can be relaxed if needed
- The service is designed for reproducibility - same input produces same output