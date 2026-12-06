import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

import ollama
from bson import ObjectId
from bson.errors import InvalidId
from email_validator import EmailNotValidError, validate_email

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, model_validator
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError

from database import get_database
from email_service import (
    send_email_verification,
    send_report_receipt,
    send_report_status_update,
)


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
        "https://hydro-saver-kxwu.vercel.app/"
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
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_accuracy_meters: float | None = Field(default=None, ge=0, le=500_000)

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")
        if self.latitude is None and self.location_accuracy_meters is not None:
            raise ValueError("Location accuracy requires coordinates.")
        return self


class ReportCreate(ReportDetails):
    reporter_email: EmailStr
    email_verification_token: str = Field(min_length=32, max_length=128)


class EmailVerificationRequest(BaseModel):
    email: EmailStr


class EmailVerificationConfirm(EmailVerificationRequest):
    code: str = Field(pattern=r"^\d{6}$")


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


admin_bearer = HTTPBearer(auto_error=False)
EMAIL_CODE_TTL = timedelta(minutes=10)
EMAIL_CODE_COOLDOWN = timedelta(seconds=60)
EMAIL_CODE_MAX_ATTEMPTS = 5
DAILY_REPORT_LIMIT = 5
_verification_expiry_index_ready = False


def _email_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _encode_token(payload: dict, secret: str) -> str:
    encoded_payload = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).rstrip(b"=")
    signature = hmac.new(secret.encode("utf-8"), encoded_payload, hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=")
    return f"{encoded_payload.decode('ascii')}.{encoded_signature.decode('ascii')}"


def _decode_admin_token(token: str, secret: str) -> dict | None:
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        expected_signature = hmac.new(
            secret.encode("utf-8"),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        actual_signature = base64.urlsafe_b64decode(
            encoded_signature + "=" * (-len(encoded_signature) % 4)
        )
        if not hmac.compare_digest(actual_signature, expected_signature):
            return None

        payload = json.loads(
            base64.urlsafe_b64decode(
                encoded_payload + "=" * (-len(encoded_payload) % 4)
            )
        )
        if (
            not isinstance(payload, dict)
            or payload.get("role") != "admin"
            or not isinstance(payload.get("sub"), str)
            or not isinstance(payload.get("exp"), int)
            or payload["exp"] <= int(datetime.now(timezone.utc).timestamp())
        ):
            return None
        return payload
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(admin_bearer),
) -> str:
    secret = os.getenv("ADMIN_TOKEN_SECRET")
    if not secret or len(secret) < 32:
        raise HTTPException(
            status_code=503,
            detail="Admin access is not configured on this server.",
        )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Admin sign-in is required.")

    payload = _decode_admin_token(credentials.credentials, secret)
    if payload is None:
        raise HTTPException(status_code=401, detail="Admin session is invalid or expired.")
    return payload["sub"]


@app.post("/api/email-verifications")
def request_email_verification(request: EmailVerificationRequest):
    global _verification_expiry_index_ready
    email = str(request.email).strip().lower()
    try:
        validate_email(email, check_deliverability=True)
    except EmailNotValidError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None

    now = datetime.now(timezone.utc)
    try:
        verifications = get_database()["email_verifications"]
        if not _verification_expiry_index_ready:
            verifications.create_index("expires_at", expireAfterSeconds=0)
            _verification_expiry_index_ready = True
        existing = verifications.find_one({"email": email})
        if existing and existing.get("sent_at") and now - existing["sent_at"] < EMAIL_CODE_COOLDOWN:
            raise HTTPException(
                status_code=429,
                detail="A verification code was just sent. Please wait before requesting another.",
            )

        code = f"{secrets.randbelow(1_000_000):06d}"
        verifications.update_one(
            {"email": email},
            {
                "$set": {
                    "email": email,
                    "code_hash": _email_hash(code),
                    "sent_at": now,
                    "expires_at": now + EMAIL_CODE_TTL,
                    "attempts": 0,
                },
                "$unset": {"token_hash": "", "verified_until": ""},
            },
            upsert=True,
        )
        if not send_email_verification(email, code):
            verifications.delete_one({"email": email})
            raise HTTPException(
                status_code=503,
                detail="Could not send a verification email. Please try again later.",
            )
    except HTTPException:
        raise
    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"Email verification is unavailable ({type(error).__name__}).",
        ) from None

    return {"message": "A verification code was sent to your email address."}


@app.post("/api/email-verifications/confirm")
def confirm_email_verification(request: EmailVerificationConfirm):
    email = str(request.email).strip().lower()
    now = datetime.now(timezone.utc)
    try:
        verifications = get_database()["email_verifications"]
        record = verifications.find_one({"email": email})
        if record is None:
            raise HTTPException(status_code=400, detail="Request a new verification code.")
        if not record.get("code_hash"):
            raise HTTPException(status_code=400, detail="Request a new verification code.")
        if record.get("expires_at") is None or record["expires_at"] <= now:
            verifications.delete_one({"email": email})
            raise HTTPException(status_code=400, detail="The verification code has expired.")
        if record.get("attempts", 0) >= EMAIL_CODE_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=429,
                detail="Too many incorrect codes. Request a new verification code.",
            )
        if not hmac.compare_digest(
            record.get("code_hash", ""),
            _email_hash(request.code),
        ):
            verifications.update_one({"email": email}, {"$inc": {"attempts": 1}})
            raise HTTPException(status_code=400, detail="The verification code is incorrect.")

        token = secrets.token_urlsafe(32)
        verifications.update_one(
            {"email": email},
            {
                "$set": {
                    "token_hash": _email_hash(token),
                    "verified_until": now + EMAIL_CODE_TTL,
                },
                "$unset": {"code_hash": ""},
            },
        )
    except HTTPException:
        raise
    except (PyMongoError, RuntimeError) as error:
        raise HTTPException(
            status_code=503,
            detail=f"Email verification is unavailable ({type(error).__name__}).",
        ) from None

    return {"verification_token": token}


@app.post("/api/admin/login")
def admin_login(credentials: AdminLogin):
    configured_username = os.getenv("ADMIN_USERNAME")
    configured_password = os.getenv("ADMIN_PASSWORD")
    token_secret = os.getenv("ADMIN_TOKEN_SECRET")
    if (
        not configured_username
        or not configured_password
        or not token_secret
        or len(token_secret) < 32
    ):
        raise HTTPException(
            status_code=503,
            detail="Admin access is not configured on this server.",
        )

    username_matches = hmac.compare_digest(
        credentials.username.encode("utf-8"),
        configured_username.encode("utf-8"),
    )
    password_matches = hmac.compare_digest(
        credentials.password.encode("utf-8"),
        configured_password.encode("utf-8"),
    )
    if not username_matches or not password_matches:
        raise HTTPException(status_code=401, detail="Invalid admin username or password.")

    expires_at = int((datetime.now(timezone.utc) + timedelta(hours=8)).timestamp())
    token = _encode_token(
        {"sub": configured_username, "role": "admin", "exp": expires_at},
        token_secret,
    )
    return {"access_token": token, "token_type": "bearer"}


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
        database = get_database()
        email = str(report.reporter_email).strip().lower()
        now = datetime.now(timezone.utc)
        verification = database["email_verifications"].find_one_and_delete(
            {
                "email": email,
                "token_hash": _email_hash(report.email_verification_token),
                "verified_until": {"$gt": now},
            }
        )
        if verification is None:
            raise HTTPException(
                status_code=403,
                detail="Verify your email address before submitting a report.",
            )

        reports = database["reports"]
        recent_report_count = reports.count_documents(
            {
                "reporter_email": email,
                "created_at": {"$gte": now - timedelta(days=1)},
            }
        )
        if recent_report_count >= DAILY_REPORT_LIMIT:
            raise HTTPException(
                status_code=429,
                detail="The daily report limit for this email has been reached.",
            )

        result = reports.insert_one(
            {
                "issue_type": report.issue_type.strip(),
                "area": report.area.strip(),
                "description": report.description.strip(),
                "reporter_name": (
                    report.reporter_name.strip() if report.reporter_name else None
                ),
                "reporter_email": email,
                "state": report.state.strip() if report.state else None,
                "district": report.district.strip() if report.district else None,
                "latitude": report.latitude,
                "longitude": report.longitude,
                "location_accuracy_meters": report.location_accuracy_meters,
                "status": "Pending",
                "created_at": now,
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
            created_at=now,
            reporter_name=report.reporter_name.strip() if report.reporter_name else None,
            latitude=report.latitude,
            longitude=report.longitude,
            location_accuracy_meters=report.location_accuracy_meters,
        )

        return {
            "message": "Water report submitted successfully",
            "report_id": report_id,
            "status": "Pending",
            "email_sent": email_sent,
            "created_at": now.isoformat(),
            "latitude": report.latitude,
            "longitude": report.longitude,
            "location_accuracy_meters": report.location_accuracy_meters,
        }

    except HTTPException:
        raise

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
            if report.get("status_updated_at"):
                report["status_updated_at"] = report["status_updated_at"].isoformat()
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
@app.patch(
    "/api/reports/{report_id}/status",
    dependencies=[Depends(require_admin)],
)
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
        reports = get_database()["reports"]
        current_report = reports.find_one({"_id": object_id})
        if current_report is None:
            raise HTTPException(status_code=404, detail="Report not found")
        if current_report.get("status", "Pending") == status:
            return {
                "message": "Report status is unchanged.",
                "report_id": report_id,
                "status": status,
                "email_sent": False,
            }

        updated_at = datetime.now(timezone.utc)
        updated_report = reports.find_one_and_update(
            {"_id": object_id},
            {"$set": {"status": status, "status_updated_at": updated_at}},
            return_document=ReturnDocument.AFTER,
        )
        if updated_report is None:
            raise HTTPException(status_code=404, detail="Report not found")

        email_sent = False
        if updated_report.get("reporter_email") and not updated_report.get("is_demo"):
            email_sent = send_report_status_update(
                recipient=updated_report["reporter_email"],
                report_id=report_id,
                status=status,
                issue_type=updated_report.get("issue_type", "Water problem"),
                area=updated_report.get("area", ""),
                state=updated_report.get("state"),
                district=updated_report.get("district"),
                created_at=updated_report.get("created_at"),
                updated_at=updated_at,
                latitude=updated_report.get("latitude"),
                longitude=updated_report.get("longitude"),
                location_accuracy_meters=updated_report.get("location_accuracy_meters"),
            )

        return {
            "message": "Report status updated successfully",
            "report_id": report_id,
            "status": updated_report["status"],
            "status_updated_at": updated_at.isoformat(),
            "email_sent": email_sent,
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
