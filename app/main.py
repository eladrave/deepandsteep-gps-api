"""
FastAPI application for GPS track analysis.
"""
import os
import logging
from pathlib import Path
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn

from app.api.models import AnalysisConfig, AnalysisResult, ErrorResponse, Units
from app.core.analyzer import TrackAnalyzer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Ensure output directories exist
Path("tracks").mkdir(exist_ok=True)
Path("output").mkdir(exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifecycle."""
    logger.info("Starting GPS Track Analyzer Service")
    yield
    logger.info("Shutting down GPS Track Analyzer Service")


# Create FastAPI app
app = FastAPI(
    title="Deep & Steep GPS Track Analyzer",
    description="Analyze skydiving GPS tracks from Deep & Steep CSV format",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files directory to serve generated maps and GeoJSON
if Path("tracks").exists():
    app.mount("/tracks", StaticFiles(directory="tracks"), name="tracks")


@app.get("/")
async def root():
    """Root endpoint with service info."""
    return {
        "service": "Deep & Steep GPS Track Analyzer",
        "version": "1.0.0",
        "status": "running"
    }


@app.post("/analyze", response_model=AnalysisResult)
async def analyze_track(
    file: UploadFile = File(..., description="GPS track CSV file"),
    units: Optional[Units] = Form(Units.METRIC),
    smoothing_seconds: Optional[float] = Form(1.0),
    max_hAcc_m: Optional[float] = Form(20.0),
    max_vAcc_m: Optional[float] = Form(30.0)
):
    """
    Analyze a GPS track from CSV file.
    
    Args:
        file: CSV file in Deep & Steep format
        units: Output units (metric or imperial)
        smoothing_seconds: Smoothing window duration
        max_hAcc_m: Maximum horizontal accuracy threshold
        max_vAcc_m: Maximum vertical accuracy threshold
        
    Returns:
        Complete analysis results
    """
    # Validate file extension
    if not file.filename.endswith('.csv'):
        raise HTTPException(
            status_code=400,
            detail="File must be a CSV"
        )
        
    # Save uploaded file temporarily
    temp_path = Path("output") / f"temp_{file.filename}"
    
    try:
        # Save file
        contents = await file.read()
        with open(temp_path, 'wb') as f:
            f.write(contents)
            
        # Create config
        config = AnalysisConfig(
            units=units,
            smoothing_seconds=smoothing_seconds,
            max_hAcc_m=max_hAcc_m,
            max_vAcc_m=max_vAcc_m
        )
        
        # Run analysis
        analyzer = TrackAnalyzer(config)
        result = analyzer.analyze(str(temp_path))
        
        return result
        
    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Analysis error: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Analysis failed: {str(e)}"
        )
    finally:
        # Clean up temp file
        if temp_path.exists():
            temp_path.unlink()


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    # Run the application
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )