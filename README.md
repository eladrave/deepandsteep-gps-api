# Deep & Steep GPS Track Analyzer

A reproducible analyzer for skydiving GPS tracks exported in the Deep & Steep "Understanding GPS Track Data" schema. This FastAPI-based service parses CSV files, validates and cleans data, computes key jump metrics, segments phases, and produces both numeric results and map visualizations.

## Quick Start

### Using Docker (Recommended)

```bash
# Clone the repository
git clone <repository-url>
cd deepandsteep

# Build and run with Docker Compose
docker-compose up -d

# Test with sample file
curl -X POST http://localhost:8000/analyze \
  -F "file=@insightGpsTrackSample.csv" \
  -F "units=imperial"
```

### Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run the service
python -m uvicorn app.main:app --reload

# Access API docs
open http://localhost:8000/docs
```

## Key Features

- **Phase Detection**: Automatically identifies taxi, climb, exit, freefall, deployment, canopy, and landing phases
- **Metrics Calculation**: Computes altitudes, speeds, distances, and glide ratios
- **Quality Control**: Validates data accuracy and detects anomalies
- **Unit Support**: Outputs in both metric and imperial units
- **Conservative Analysis**: Favors quality-controlled outputs over speculative guesses

## API Endpoints

- `POST /analyze` - Analyze a GPS track CSV file
- `GET /health` - Health check endpoint
- `GET /docs` - Interactive API documentation

## Input Format

CSV files must follow the Deep & Steep schema with columns:
- `time`: UTC timestamp (ISO8601 format)
- `lat`, `lon`: Decimal degrees
- `hMSL`: Height above mean sea level (meters)
- `velN`, `velE`, `velD`: Velocities (m/s)
- `hAcc`, `vAcc`: Accuracy estimates (meters)
- `gpsFix`, `numSV`: GPS fix type and satellite count

## Output

JSON response containing:
- Summary of key jump metrics
- Detailed phase events with timestamps
- Quality metrics and anomaly flags
- Configuration used for analysis

## Testing

See [WARP.md](WARP.md) for detailed testing instructions including Docker exec commands.

## License

MIT