from datetime import datetime, timezone

import ollama
from bson import ObjectId
from bson.errors import InvalidId

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError

from database import get_database
from email_service import send_report_receipt


app = FastAPI(
    title="Hydroniq API",
    description="AI-powered water problem reporting platform",
    version="1.0.0"
)



# Frontend connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://hydroniq-theta.vercel.app",
        "https://hydroniq-a3wdxtqkf-agriwise.vercel.app"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# Request model
class ReportDetails(BaseModel):
    issue_type: str = Field(min_length=1, max_length=100)
    area: str = Field(min_length=1, max_length=150)
    description: str = Field(min_length=1)
    reporter_name: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)


class ReportCreate(ReportDetails):
    reporter_email: EmailStr


# Root endpoint
@app.get("/")
def root():
    return {
        "message": "Welcome to Hydroniq API",
        "status": "running"
    }


# Backend health check
@app.get("/api/health")
def health_check():
    try:
        get_database().command("ping")
    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"Database connection failed ({type(error).__name__})."
        ) from None

    return {
        "status": "healthy",
        "service": "Hydroniq API",
        "database": "connected",
    }


# Submit a new water problem report
@app.post("/api/reports")
def create_report(report: ReportCreate):
    try:
        result = get_database()["reports"].insert_one(
            {
                "issue_type": report.issue_type.strip(),
                "area": report.area.strip(),
                "description": report.description.strip(),
                "reporter_name": (
                    report.reporter_name.strip() if report.reporter_name else None
                ),
                "reporter_email": str(report.reporter_email),
                "state": report.state.strip() if report.state else None,
                "district": report.district.strip() if report.district else None,
                "status": "Pending",
                "created_at": datetime.now(timezone.utc),
            }
        )
        report_id = str(result.inserted_id)
        email_sent = send_report_receipt(
            recipient=str(report.reporter_email),
            report_id=report_id,
            issue_type=report.issue_type.strip(),
            area=report.area.strip(),
            description=report.description.strip(),
            state=report.state.strip() if report.state else None,
            district=report.district.strip() if report.district else None,
        )

        return {
            "message": "Water report submitted successfully",
            "report_id": report_id,
            "status": "Pending",
            "email_sent": email_sent,
        }

    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "Could not submit report: database operation failed "
                f"({type(error).__name__})."
            )
        ) from None


# AI-powered report analysis
@app.post("/api/ai/analyze")
def analyze_report(report: ReportDetails):
    prompt = f"""
You are an AI assistant for Hydroniq, a water problem reporting platform.

Analyze the following citizen report.

Issue type: {report.issue_type}
Area: {report.area}
State: {report.state or "Not provided"}
District: {report.district or "Not provided"}
Description: {report.description}

Please provide:
1. Suggested issue category.
2. A short summary of the reported problem.
3. Important missing information, if any.
4. A practical next step for a human reviewer.

Do not claim that the problem has been independently verified.
Do not invent facts or claim that a repair has been completed.
Clearly state that your analysis is only a suggestion and requires
human review before any official action.
"""

    try:
        response = ollama.chat(
            model="gemma3:4b",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        return {
            "analysis": response["message"]["content"],
            "model": "gemma3:4b",
            "requires_human_review": True
        }

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "AI analysis is currently unavailable. "
                f"Please check Ollama and the Gemma model. Details: {str(error)}"
            )
        )


# Dashboard statistics
@app.get("/api/dashboard/stats")
def dashboard_stats():
    try:
        reports = get_database()["reports"]
        result = next(
            reports.aggregate(
                [
                    {
                        "$group": {
                            "_id": None,
                            "total": {"$sum": 1},
                            "pending": {
                                "$sum": {
                                    "$cond": [
                                        {"$eq": ["$status", "Pending"]},
                                        1,
                                        0,
                                    ]
                                }
                            },
                            "resolved": {
                                "$sum": {
                                    "$cond": [
                                        {"$eq": ["$status", "Resolved"]},
                                        1,
                                        0,
                                    ]
                                }
                            },
                            "demo_reports": {
                                "$sum": {
                                    "$cond": [
                                        {"$eq": ["$is_demo", True]},
                                        1,
                                        0,
                                    ]
                                }
                            },
                        }
                    }
                ]
            ),
            {"total": 0, "pending": 0, "resolved": 0, "demo_reports": 0},
        )

        return {
            "total": result["total"],
            "pending": result["pending"],
            "resolved": result["resolved"],
            "demo_reports": result["demo_reports"],
        }

    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "Could not fetch dashboard statistics: database operation failed "
                f"({type(error).__name__})."
            )
        ) from None


# Analytics: count reports by issue type
@app.get("/api/analytics/issues")
def issue_analytics():
    try:
        return list(
            get_database()["reports"].aggregate(
                [
                    {
                        "$group": {
                            "_id": "$issue_type",
                            "count": {"$sum": 1},
                        }
                    },
                    {"$sort": {"count": -1}},
                    {
                        "$project": {
                            "_id": 0,
                            "issue_type": "$_id",
                            "count": 1,
                        }
                    },
                ]
            )
        )

    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "Could not fetch issue analytics: database operation failed "
                f"({type(error).__name__})."
            )
        ) from None


# Get all reports, including state and district
@app.get("/api/reports")
def get_reports():
    try:
        reports = list(
            get_database()["reports"].find().sort("created_at", -1)
        )
        for report in reports:
            report.pop("reporter_email", None)
            report["id"] = str(report.pop("_id"))
            if report.get("created_at"):
                report["created_at"] = report["created_at"].isoformat()
        return reports

    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "Could not fetch reports: database operation failed "
                f"({type(error).__name__})."
            )
        ) from None


# Update report status
@app.patch("/api/reports/{report_id}/status")
def update_report_status(report_id: str, status: str):
    allowed_statuses = ["Pending", "In Progress", "Resolved"]

    if status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="Invalid status. Use Pending, In Progress, or Resolved."
        )

    try:
        object_id = ObjectId(report_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid report ID.") from None

    try:
        updated_report = get_database()["reports"].find_one_and_update(
            {"_id": object_id},
            {"$set": {"status": status}},
            return_document=ReturnDocument.AFTER,
        )
        if updated_report is None:
            raise HTTPException(status_code=404, detail="Report not found")

        return {
            "message": "Report status updated successfully",
            "report_id": report_id,
            "status": updated_report["status"],
        }

    except HTTPException:
        raise

    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "Could not update report status: database operation failed "
                f"({type(error).__name__})."
            )
        ) from None
